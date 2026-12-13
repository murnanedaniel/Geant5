// Retain the stock graph in Runner::exec[0]. Only the output graph of
// each slot is replaced. Prepare the full keyed answer independently
// before verifying each group on the exact slot used by timed passes.
void configure(Pipe& gpu,int program) {
  gpu.select();
#ifdef G5_LAUNCH_SEARCH
  require(program>0 && program<1024 && gpu.d.wire.birth,"unknown graph program");
#else
  require(program>=1 && program<=3 && gpu.d.wire.birth,"unknown compact schedule");
#endif
  for (int j=0;j<2;++j) {
    auto& b=gpu.buffer[j];
    auto thin=gpu.d;
    thin.ends=nullptr;
    thin.born=nullptr;
    thin.back=b.back;
    thin.wire=b.wire;
#if defined(G5_LAUNCH_SEARCH) || defined(G5_REGISTER_STUDY)
    // Use the original physics and depth policy in all programs.
#elif defined(G5_COHORT)
    thin.cohort=unsigned(program);
#else
    if (program>=2) thin.tail=8;
    if (program==3) thin.threshold=131072;
#endif
    std::fprintf(stderr,"preparing rank=%d program=%d slot=%d\n",gpu.rank,program,j);
    check(cudaDeviceSynchronize());
#if defined(G5_LAUNCH_SEARCH) || defined(G5_REGISTER_STUDY)
    auto next=graph(thin,gpu.stream,program);
#else
    auto next=graph(thin,gpu.stream);
#endif
    auto previous=b.exec[1];
    b.exec[1]=next;
    if (previous!=gpu.exec[2]) check(cudaGraphExecDestroy(previous));
  }
}
void verifyProgram(Pipe& gpu,int program) {
  gpu.select();
  for (int part=0;part<blocksPerCard;++part) {
    std::fprintf(stderr,"reference rank=%d program=%d part=%d\n",gpu.rank,program,part);
    const int j=part%2;
    auto& b=gpu.buffer[j];
    auto& other=gpu.buffer[1-j];
    gpu.out.rows=gpu.buffer[0].hits;
    gpu.out.table=gpu.buffer[0].cells;
    gpu.launch(part,0);
    gpu.deliver();
    gpu.finish();
    auto ref=gpu.baseline;
    ref.ref=*gpu.stats.ptr;
    // The full launch above writes to buffer zero. Preserve it before
    // slot zero runs, or compare directly to slot zero when testing one.
    if (!j) ref.test(true,gpu.d,ref.ref,gpu.out);
    ref.born=other.born;
    ref.ends=other.ends;
    ref.backs=other.back;
    ref.hits=other.hits;
    require(b.born!=ref.born && b.ends!=ref.ends && b.back!=ref.backs && b.hits!=ref.hits,"slot alias");
    std::fprintf(stderr,"compact rank=%d program=%d part=%d\n",gpu.rank,program,part);
    gpu.issue(j,part,1,true);
    gpu.scoreBank(j);
    gpu.copyBank(j,1);
    gpu.drainCopies();
    gpu.checkWire(j,true);
    auto& x=*gpu.transfers[j];
    check(cudaMemcpy(b.born,x.born->ptr,x.n.children*sizeof(Origin),cudaMemcpyHostToDevice));
    check(cudaMemcpy(b.ends,x.ends.ptr,x.n.end*sizeof(End),cudaMemcpyHostToDevice));
    auto restored=gpu.d;
    restored.born=b.born;
    restored.ends=b.ends;
    restored.back=b.back;
    ref.test(false,restored,x.n,gpu.out);
    std::printf("compact_verified rank=%d group=%d schedule=%d waves=%d\n",
                gpu.rank,part,program,x.n.iteration);
  }
}

void evaluate(Cards& cards,const FreshBank& source,const FreshPlan& plan) {
  std::array<std::future<void>,4> tasks;
  std::ofstream csv("stream.csv"),rates("rates.csv");
  csv<<"schedule,rank,hits,passes,rep,index,slot,latency_ms,ends,returns,births,records,cells,hash,upload,compute,sort,copy\n";
  rates<<"schedule,rep,group_ms,staging_ms,wall_ms,ms_per_event\n"<<std::setprecision(13);
#ifdef G5_LAUNCH_SEARCH
  std::vector<int> programs{0};
  const char* list=std::getenv("G5_LAUNCHES");
  require(list,"missing launch list");
  std::istringstream input(list);
  std::string value;
  std::set<int> unique;
  while (std::getline(input,value,',')) {
    const int number=std::stoi(value);
    require(number>0 && number<1024 && unique.insert(number).second,"program range or duplicate");
    programs.push_back(number);
  }
  require(programs.size()>=3 && programs.size()<=10,"launch population size");
#else
  std::vector<int> programs{0,1,2,3};
#endif
  for (int program:programs) {
    if (program) {
      // No CUDA capture overlaps any other configuration or submission.
      for (auto& card:cards) configure(*card,program);
      for (int i=0;i<4;++i)
        tasks[i]=std::async(std::launch::async,verifyProgram,std::ref(*cards[i]),program);
      for (auto& job:tasks) job.get();
    }
    for (int rep=-1;rep<5;++rep) {
      std::array<std::ostringstream,4> logs;
      std::array<std::future<void>,blockCount> fill;
      auto begin=Clock::now();
      const auto trial=source.group();
      require(plan.lists==trial.lists && plan.lengths==trial.lengths && plan.energy==trial.energy,"changed grouping");
      double grouping=ms(begin);
      std::array<double,blockCount> staged{};
      for (int k=0;k<blockCount;++k) fill[k]=std::async(std::launch::async,[&,k]{
        source.stage(*cards[k%4],k,trial);
        staged[k]=ms(begin);
      });
      if (!program) for (auto& job:fill) job.get();
      for (int i=0;i<4;++i) tasks[i]=std::async(std::launch::async,[&,i]{
        auto& gpu=*cards[i];
        gpu.select();
        for (int part=0;part<blocksPerCard;++part) {
          int j=part%2;
          if (program) fill[part*4+i].get();
          gpu.issue(j,part,1,true);
          if (part) {
            check(cudaStreamWaitEvent(gpu.dma,gpu.transfers[j]->time.e[1],0));
            gpu.transfer(1-j);
            logs[i]<<program<<',';
            consumeSlot(gpu,1-j,1,part-1,1,rep,logs[i]);
          }
          gpu.scoreBank(j);
          gpu.snapshot(j,1);
        }
        auto last=(blocksPerCard-1)%2;
        gpu.transfer(last);
        logs[i]<<program<<',';
        consumeSlot(gpu,last,1,blocksPerCard-1,1,rep,logs[i]);
      });
      for (auto& job:tasks) job.get();
      double wall=ms(begin);
      rates<<program<<','<<rep<<','<<grouping<<','<<*std::max_element(staged.begin(),staged.end())
           <<','<<wall<<','<<wall/nEvents<<std::endl;
      std::cout<<"delivery schedule "<<program<<" rep "<<rep<<" ms "<<wall/nEvents<<std::endl;
      for (auto& log:logs) csv<<log.str();
    }
  }
  csv.close(); rates.close();
  require(bool(csv) && bool(rates),"delivery files");
}
