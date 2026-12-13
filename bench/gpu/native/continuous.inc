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
  if (score) require(gpu.hash[j]==h,"different delivered hits");
  long rows=0;
  for (int i=0;i<c.cell;++i) {
    const auto& span=x.cells.ptr[i];
    require(span.first+span.count<=c.hit &&
            sumCell(x.hits.ptr,span.first,span.first+span.count).energyGeV==span.energyGeV,"cell sum mismatch");
    rows+=span.count;
  }
  require(rows==c.hit,"missing cell");
  if (rep<0 && streamIndex<2 && score) {
#ifdef G5_WIRE
    if (gpu.d.wire.birth) gpu.checkWire(j);
#endif
    gpu.verifyLineage(x);
  }
  auto latency=x.time.between(0,4);
  require(latency>0 && latency<10000.,"latency");
  f<<gpu.rank<<','<<score<<','<<repeats<<','<<rep<<','<<streamIndex<<','<<j
   <<','<<latency<<','<<c.end<<','<<c.back<<','<<c.children<<','<<c.hit<<','<<c.cell<<','<<h;
  for (int k=0;k<4;++k) f<<','<<x.time.between(k,k+1);
  f<<'\n';
}
void independent(Pipe& gpu,int count,int score,int rep,std::ostream& f) {
  static_assert(depth==2);
  gpu.select();
  for (int t=0;t<2*count;++t) {
    int j=t%2;
    if (t>=2) consumeSlot(gpu,j,score,t-2,count,rep,f);
    gpu.issue(j,j,score,true);
    if (t) {
      check(cudaStreamWaitEvent(gpu.dma,gpu.transfers[j]->time.e[1],0));
      gpu.transfer(1-j);
    }
    gpu.scoreBank(j);
    gpu.snapshot(j,score);
  }
  gpu.transfer(1);
  consumeSlot(gpu,0,score,2*count-2,count,rep,f);
  consumeSlot(gpu,1,score,2*count-1,count,rep,f);
}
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
    int most=base+(events[base+1].size()>events[base].size());
    card=std::make_unique<Pipe>(root,atoms,events[most],i);
    for (int j=0;j<2;++j) {
      card->stage(j,events[base+j]);
#ifdef G5_RAW
      card->setRaw(j,raw[base+j]);
#endif
      card->verify(j);
    }
    card->prepare();
    card->verifyBuffers();
  }
  std::ofstream csv("stream.csv"),summary("rates.csv");
  csv<<"rank,hits,passes,rep,index,part,latency_ms,ends,returns,births,records,cells,hash,upload,compute,sort,copy\n";
  summary<<"hits,passes,rep,wall_ms,ms_per_event\n";
  for (int score:{1,0}) for (int passes:{1,5}) {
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
