// Finish grouping one section before publishing it to all four cards.
// Only the untimed independent checks can see an expanded input.
void runExtended(Cards& cards,const FreshBank& bank,const FreshPlan& control) {
  static_assert(Pipe::partitions==blocksPerCard && blocksPerCard==50);
  constexpr int sections=5, per=blocksPerCard/sections;
  static_assert(sections*1024==nEvents && 4*per*sections==blockCount);
  std::ofstream csv("stream.csv"),rates("rates.csv");
  csv<<"rank,hits,passes,rep,index,slot,latency_ms,ends,returns,births,records,cells,hash,upload,compute,sort,copy\n";
  rates<<"passes,rep,group_ms,wall_ms,ms_per_event\n"<<std::setprecision(13);
  for (int rep=-1;rep<5;++rep) {
    std::array<std::ostringstream,4> logs;
    std::array<std::future<void>,4> jobs;
    std::array<std::promise<void>,sections> done;
    std::array<std::shared_future<void>,sections> ready;
    for (int i=0;i<sections;++i) ready[i]=done[i].get_future().share();
    const auto start=Clock::now();
    FreshPlan trial;
    auto grouping=std::async(std::launch::async,[&]{
      for (int h=0;h<sections;++h) {
        try {
          int e=h*1024,k=4*h*per;
          bank.section(trial,e,e+1024,k,k+4*per);
          require(std::equal(trial.lists.begin()+k,trial.lists.begin()+k+4*per,control.lists.begin()+k) &&
                  std::equal(trial.lengths.begin()+k,trial.lengths.begin()+k+4*per,control.lengths.begin()+k) &&
                  std::equal(trial.energy.begin()+e,trial.energy.begin()+e+1024,control.energy.begin()+e),
                  "fresh section changed");
          done[h].set_value();
        } catch (...) {
          for (int rest=h;rest<sections;++rest) done[rest].set_exception(std::current_exception());
          throw;
        }
      }
      return ms(start);
    });
    for (int rank=0;rank<4;++rank) jobs[rank]=std::async(std::launch::async,[&,rank]{
      auto& gpu=*cards[rank];
      gpu.select();
      auto fill=[&](int part) {
        ready.at(part/per).get();
        bank.stage(gpu,4*part+rank,trial);
      };
      auto next=std::async(std::launch::async,fill,0);
      for (int part=0;part<blocksPerCard;++part) {
        const int j=part%2;
        next.get();
        gpu.issue(j,part,1,true);
        if (part+1<blocksPerCard) next=std::async(std::launch::async,fill,part+1);
        if (part) {
          check(cudaStreamWaitEvent(gpu.dma,gpu.transfers[j]->time.e[1],0));
          columnar::consume(gpu,part-1,rep,logs[rank]);
        }
        columnar::score(gpu,j);
      }
      columnar::consume(gpu,blocksPerCard-1,rep,logs[rank]);
    });
    for (auto& job:jobs) job.get();
    const double groupMs=grouping.get(),elapsed=ms(start);
    rates<<1<<','<<rep<<','<<groupMs<<','<<elapsed<<','<<elapsed/nEvents<<std::endl;
    for (auto& log:logs) csv<<log.str();
    std::cout<<"unique trial="<<rep<<" ms="<<elapsed/nEvents<<std::endl;
  }
  csv.close(); rates.close();
  require(bool(csv) && bool(rates),"missing production-length clock");
  rusage usage{};
  require(!getrusage(RUSAGE_SELF,&usage),"missing memory telemetry");
  std::printf("distinct_complete events=%d groups=%d pinned=%llu peak_kib=%ld\n",
              nEvents,blockCount,peakPinnedBytes.load(),usage.ru_maxrss);
}
