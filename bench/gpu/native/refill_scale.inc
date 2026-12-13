namespace refillscale {
// No in-flight users of either set. Only exchange the host leases and
// their checks. Everything in the CUDA context stays with its card.
void exchange(Pipe& card,Pipe& source) {
  if (&card==&source) return;
  for (int j=0;j<blocksPerCard;++j) {
    std::swap(card.groupsOfEight[j],source.groupsOfEight[j]);
    std::swap(card.raw[j],source.raw[j]);
    std::swap(card.incident[j],source.incident[j]);
    std::swap(card.hash[j],source.hash[j]);
    std::swap(card.ref[j],source.ref[j]);
  }
}

void run(Pipe& gpu,Pipe& original,const FreshBank& bank,const FreshPlan& plan,
         int width,int hits,int rep,std::ostream& out) {
  gpu.select();
  exchange(gpu,original);
  auto fill=[&](int k){bank.stage(gpu,4*k+original.rank,plan);};
  auto next=std::async(std::launch::async,fill,0);
  auto consume=[&](int part) {
    const int j=part%2;
    auto& x=*gpu.transfers[j];
    require(x.part==part,"incorrect scaling partition");
    U64 hash=0;
    if (hits) {
      columnar::transfer(gpu,j);
      hash=columnar::receive(gpu,j);
    } else {
      gpu.transfer(j);
      gpu.drainCopies();
      require(!x.n.hit && !x.n.cell,"hit suppression");
    }
    const auto& c=x.n;
    auto latency=x.time.between(0,4);
    require(latency>0 && latency<10000.,"scaling latency");
    out<<width<<','<<hits<<','<<rep<<','<<gpu.rank<<','<<original.rank<<','<<part<<','
       <<c.end<<','<<c.back<<','<<c.children<<','<<c.hit<<','<<c.cell<<','<<hash<<','
       <<c.charged<<','<<c.photon<<','<<c.planes<<','<<c.iteration<<','<<c.peak<<','<<latency;
    for (int i=0;i<4;++i) out<<','<<x.time.between(i,i+1);
    out<<'\n';
  };
  for (int part=0;part<blocksPerCard;++part) {
    int j=part%2;
    next.get();
    gpu.issue(j,part,hits,true);
    if (part+1<blocksPerCard) next=std::async(std::launch::async,fill,part+1);
    if (part) {
      check(cudaStreamWaitEvent(gpu.dma,gpu.transfers[j]->time.e[1],0));
      consume(part-1);
    }
    if (hits) columnar::score(gpu,j);
    else {
      gpu.scoreBank(j);
      gpu.snapshot(j,0);
    }
  }
  consume(blocksPerCard-1);
  exchange(gpu,original);
}
}

void runExtended(Cards& cards,const FreshBank& bank,const FreshPlan& control) {
  static_assert(nEvents==1024 && blocksPerCard==10);
  std::ofstream csv("scaling.csv"),rates("rates.csv");
  csv<<"width,hits,rep,device,rank,part,ends,returns,births,records,cells,hash,charged,photons,planes,waves,peak,latency,upload,compute,sort,copy\n";
  rates<<"width,hits,rep,wall_ms,ms_per_event\n"<<std::setprecision(14);
  // Cards 0 through width-1 process all four equal numbers of groups.
  // Each stripe drains before swapping to the next stripe.
  for (int rep=-1;rep<5;++rep) for (int turn=0;turn<2;++turn) {
    int hits=turn^(rep>=0 && rep%2);
    for (int step=0;step<3;++step) {
      const int width=1<<((rep+step+1)%3);
      std::array<std::ostringstream,4> log;
      const auto start=Clock::now();
      const auto plan=bank.group();
      require(control.lists==plan.lists && control.lengths==plan.lengths && control.energy==plan.energy,
              "scaling assignments changed");
      for (int first=0;first<4;first+=width) {
        std::array<std::future<void>,4> jobs;
        for (int i=0;i<width;++i) jobs[i]=std::async(std::launch::async,[&,i,first]{
          refillscale::run(*cards[i],*cards[first+i],bank,plan,width,hits,rep,log[first+i]);
        });
        for (int i=0;i<width;++i) jobs[i].get();
      }
      auto wall=ms(start);
      require(wall>0,"scaling clock");
      rates<<width<<','<<hits<<','<<rep<<','<<wall<<','<<wall/nEvents<<std::endl;
      for (auto& data:log) csv<<data.str();
      std::cout<<"active "<<width<<" hits "<<hits<<" rep "<<rep<<" ms "<<wall/nEvents<<std::endl;
    }
  }
  csv.close(); rates.close();
  require(bool(csv) && bool(rates),"missing width trials");
  rusage usage{};
  require(!getrusage(RUSAGE_SELF,&usage),"host scaling memory");
  std::printf("scaling_memory pinned=%llu peak_kib=%ld\n",peakPinnedBytes.load(),usage.ru_maxrss);
}
