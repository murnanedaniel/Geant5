// Only host staging and admission differ. The two schedules share the
// checked device graphs, flight tables, actual transfer and receipt code.
void runExtended(Cards& cards,const FreshBank& bank,const FreshPlan& control) {
  std::ofstream csv("stream.csv"),rates("rates.csv");
  csv<<"schedule,rank,hits,passes,rep,index,slot,latency_ms,ends,returns,births,records,cells,hash,upload,compute,sort,copy\n";
  rates<<"schedule,rep,group_ms,staging_ms,wall_ms,ms_per_event\n"<<std::setprecision(13);
  for (int rep=-1;rep<5;++rep) for (int turn=0;turn<2;++turn) {
    const int overlap=turn^int(rep>=0 && (rep&1));
    std::array<std::ostringstream,4> logs;
    std::array<std::future<void>,blockCount> fills;
    std::array<std::future<void>,4> processing;
    std::array<double,blockCount> staged{};
    const auto start=Clock::now();
    const auto trial=bank.group();
    require(control.lists==trial.lists && control.lengths==trial.lengths && control.energy==trial.energy,"changed grouping");
    const double grouping=ms(start);
    for (int k=0;k<blockCount;++k) fills[k]=std::async(std::launch::async,[&,k]{
      bank.stage(*cards[k%4],k,trial);
      staged[k]=ms(start);
    });
    if (!overlap) for (auto& f:fills) f.get();
    for (int i=0;i<4;++i) processing[i]=std::async(std::launch::async,[&,i]{
      auto& gpu=*cards[i];
      gpu.select();
      for (int part=0;part<blocksPerCard;++part) {
        if (overlap) fills[4*part+i].get();
        const int j=part%2;
        gpu.issue(j,part,1,true);
        if (part) {
          check(cudaStreamWaitEvent(gpu.dma,gpu.transfers[j]->time.e[1],0));
          logs[i]<<overlap<<',';
          columnar::consume(gpu,part-1,rep,logs[i]);
        }
        columnar::score(gpu,j);
      }
      logs[i]<<overlap<<',';
      columnar::consume(gpu,blocksPerCard-1,rep,logs[i]);
    });
    for (auto& job:processing) job.get();
    const double wall=ms(start);
    rates<<overlap<<','<<rep<<','<<grouping<<','<<*std::max_element(staged.begin(),staged.end())
         <<','<<wall<<','<<wall/nEvents<<std::endl;
    for (auto& log:logs) csv<<log.str();
    std::cout<<"extended "<<overlap<<" trial "<<rep<<" ms "<<wall/nEvents<<std::endl;
  }
  csv.close(); rates.close();
  require(bool(csv) && bool(rates),"extended files");
}
