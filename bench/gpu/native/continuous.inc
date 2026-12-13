// No inter-card barriers inside the timed interval. A slot returns to
// transport only after its full download, hit digest and sum checks.
void consumeSlot(Pipe& gpu,int j,int score,int streamIndex,int repeats,int rep,std::ostream& f) {
  auto& x=*gpu.transfers[j];
  check(cudaEventSynchronize(x.time.e[4]));
  const auto& c=x.n;
  U64 h=0;
  for (int i=0;i<c.hit;++i) {
    const auto& row=x.hits.ptr[i];
    unsigned bits;
    std::memcpy(&bits,&row.depositGeV,sizeof(bits));
    h=(h^row.cell^row.particle.track^row.step^bits)*1099511628211ull;
  }
  if (score) require(gpu.hash[x.part]==h,"different delivered hits");
  long rows=0;
  for (int i=0;i<c.cell;++i) {
    const auto& span=x.cells.ptr[i];
    require(span.first+span.count<=c.hit &&
            sumCell(x.hits.ptr,span.first,span.first+span.count).energyGeV==span.energyGeV,"cell sum mismatch");
    rows+=span.count;
  }
  require(rows==c.hit,"missing cell");
  auto latency=x.time.between(0,4);
  if (!(latency>0 && latency<10000.))
    std::fprintf(stderr,"latency rank=%d rep=%d slot=%d ms=%g\n",gpu.rank,rep,j,latency);
  require(latency>0 && latency<10000.,"latency");
  f<<gpu.rank<<','<<score<<','<<repeats<<','<<rep<<','<<streamIndex<<','<<j
   <<','<<latency<<','<<c.end<<','<<c.back<<','<<c.children<<','<<c.hit<<','<<c.cell<<','<<h;
  for (int k=0;k<4;++k) f<<','<<x.time.between(k,k+1);
  f<<'\n';
}
void independent(Pipe& gpu,int count,int score,int rep,std::ostream& f
#ifdef G5_STRONG
                 ,int parts
#endif
                 ) {
  static_assert(depth==2);
  gpu.select();
#ifdef G5_STRONG
  const int total=parts*count;
#elif defined(G5_RESIDENT)
  const int total=count;
#else
  const int total=2*count;
#endif
#ifdef G5_CONSUMER
  bool early=std::getenv("G5_READ_EARLY")!=nullptr;
#else
  constexpr bool early=false;
#endif
  for (int t=0;t<total;++t) {
    int j=t%2;
    if (!early && t>=2) consumeSlot(gpu,j,score,t-2,count,rep,f);
#ifdef G5_STRONG
    gpu.issue(j,t%parts,score,true);
#else
    gpu.issue(j,j,score,true);
#endif
    if (t) {
      check(cudaStreamWaitEvent(gpu.dma,gpu.transfers[j]->time.e[1],0));
      gpu.transfer(1-j);
      // The other graph is running. Finish the preceding download
      // and its checks here, before that slot can be submitted again.
      if (early) consumeSlot(gpu,1-j,score,t-1,count,rep,f);
    }
    gpu.scoreBank(j);
    gpu.snapshot(j,score);
  }
  gpu.transfer((total-1)&1);
  int first=early ? total-1 : std::max(0,total-2);
  for (int t=first;t<total;++t) consumeSlot(gpu,t&1,score,t,count,rep,f);
}
#ifdef G5_STRONG
#ifdef G5_FRESH_BANK
#include "fresh_delivery.inc"
#else
#include "strong.inc"
#endif
#else
void runPipe(fs::path root,fs::path input,fs::path atoms) {
#ifdef G5_RAW
  auto raw=sourceRecords(input);
#endif
  auto events=arrangeInputs(input,true);
  Cards cards;
  for (int i=0;i<4;++i) {
    check(cudaSetDevice(i));
    int base=2*i;
    auto& card=cards[i];
#ifdef G5_RESIDENT
    events[base].insert(events[base].end(),events[base+1].begin(),events[base+1].end());
#ifdef G5_COMBINED
    raw[base].insert(raw[base].end(),raw[base+1].begin(),raw[base+1].end());
#endif
    require(events[base].size()<=slots,"initial population exceeds capacity");
#endif
    int most=base+(events[base+1].size()>events[base].size());
    card=std::make_unique<Pipe>(root,atoms,events[most],i);
    for (int j=0;j<2;++j) {
#ifdef G5_RESIDENT
      card->stage(j,events[base]);
#ifdef G5_COMBINED
      card->setRaw(j,raw[base]);
#endif
      if (j) {
        card->ref[1]=card->ref[0];
        card->hash[1]=card->hash[0];
        continue;
      }
#else
      card->stage(j,events[base+j]);
#endif
#if defined(G5_RAW) && !defined(G5_COMBINED)
      card->setRaw(j,raw[base+j]);
#endif
      card->verify(j);
    }
    card->prepare();
    card->verifyBuffers();
#ifdef G5_WIRE_ONLY
    if (std::getenv("G5_LEAN_RECORDS")) card->encodedOnly();
#endif
#ifndef G5_RESIDENT
    // verifyBuffers covered rank%2 on both output slots. Also check
    // the other bank before any wall timing or pipeline submissions.
    int other=1-i%2;
    card->issue(other,other,1,true);
    card->scoreBank(other);
    card->copyBank(other,1);
    card->drainCopies();
#ifdef G5_WIRE
    if (card->d.wire.birth) card->checkWire(other);
#endif
    card->verifyLineage(*card->transfers[other]);
#endif
  }
  std::ofstream csv("stream.csv"),summary("rates.csv");
  csv<<"rank,hits,passes,rep,index,part,latency_ms,ends,returns,births,records,cells,hash,upload,compute,sort,copy\n";
  summary<<"hits,passes,rep,wall_ms,ms_per_event\n";
#ifdef G5_BUNDLE
  for (int score:{1,0}) for (int passes:{1,5,20}) {
    if (!score && passes==20) continue;
#else
  for (int score:{1,0}) for (int passes:{1,5}) {
#endif
    if (!score && passes==1) continue;
    for (int rep=-1;rep<5;++rep) {
      std::array<std::future<void>,4> workers;
      std::array<std::ostringstream,4> logs;
      auto start=Clock::now();
      for (int k=0;k<4;++k) {
        workers[k]=std::async(std::launch::async,independent,std::ref(*cards[k]),passes,score,rep,std::ref(logs[k]));
      }
      for (auto& task:workers) task.get();
      double elapsed=ms(start);
      for (auto& log:logs) csv<<log.str();
      summary<<std::setprecision(13)<<score<<','<<passes<<','<<rep<<','<<elapsed<<','<<elapsed/(128*passes)<<std::endl;
      std::cout<<"rate "<<score<<" "<<passes<<" "<<rep<<" "<<elapsed/(128*passes)<<std::endl;
    }
  }
  csv.close(); summary.close();
  require(bool(csv) && bool(summary),"stream files");
  for (auto& card:cards) { card->select(); card.reset(); }
}
#endif
