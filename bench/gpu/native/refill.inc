// Across consecutive passes, do not drain the copy stream or reuse any
// prepared root data. Stage one group ahead, only into a free input slot.
// Each output slot is verified on the exact parity it uses at runtime.
void runExtended(Cards& cards,const FreshBank& bank,const FreshPlan& control) {
  static_assert(blocksPerCard>=4 && blocksPerCard%2==0);
  std::ofstream csv("stream.csv"),rates("rates.csv");
  csv<<"rank,hits,passes,rep,index,slot,latency_ms,ends,returns,births,records,cells,hash,upload,compute,sort,copy\n";
  rates<<"passes,rep,group_ms,wall_ms,ms_per_event\n"<<std::setprecision(13);
  for (int passes:{1,4}) for (int rep=-1;rep<5;++rep) {
    std::array<std::ostringstream,4> logs;
    std::array<std::future<void>,4> tasks;
    std::vector<std::promise<FreshPlan>> ready(passes);
    std::vector<std::shared_future<FreshPlan>> plans;
    for (auto& p:ready) plans.emplace_back(p.get_future().share());
    double grouping=0;
    const auto start=Clock::now();
    auto group=std::async(std::launch::async,[&]{
      for (int i=0;i<passes;++i) {
        try {
          auto a=Clock::now();
          FreshPlan plan=bank.group();
          require(plan.lists==control.lists && plan.lengths==control.lengths &&
                  plan.energy==control.energy,"changed stream grouping");
          grouping+=ms(a);
          ready[i].set_value(std::move(plan));
        } catch (...) {
          for (int j=i;j<passes;++j) ready[j].set_exception(std::current_exception());
          throw;
        }
      }
    });
    for (int i=0;i<4;++i) tasks[i]=std::async(std::launch::async,[&,i]{
      auto& gpu=*cards[i];
      gpu.select();
      auto fill=[&](int n) {
        const auto& plan=plans.at(n/blocksPerCard).get();
        bank.stage(gpu,4*(n%blocksPerCard)+i,plan);
      };
      int total=blocksPerCard*passes;
      std::future<void> pending=std::async(std::launch::async,fill,0);
      for (int n=0;n<total;++n) {
        const int j=n%2,part=n%blocksPerCard;
        pending.get();
        gpu.issue(j,part,1,true);
        // The input at n+1 was last used blocksPerCard iterations ago.
        // Its stream finished at score(), before this producer starts.
        if (n+1<total) pending=std::async(std::launch::async,fill,n+1);
        if (n) {
          check(cudaStreamWaitEvent(gpu.dma,gpu.transfers[j]->time.e[1],0));
          columnar::consume(gpu,(n-1)%blocksPerCard,rep,logs[i]);
        }
        columnar::score(gpu,j);
      }
      columnar::consume(gpu,blocksPerCard-1,rep,logs[i]);
    });
    for (auto& task:tasks) task.get();
    group.get();
    double elapsed=ms(start);
    rates<<passes<<','<<rep<<','<<grouping<<','<<elapsed<<','<<elapsed/(passes*nEvents)<<std::endl;
    for (auto& log:logs) csv<<log.str();
    std::cout<<"refill "<<passes<<" trial "<<rep<<" ms "<<elapsed/(passes*nEvents)<<std::endl;
  }
  csv.close(); rates.close();
  require(bool(csv) && bool(rates),"streamed output");
}
