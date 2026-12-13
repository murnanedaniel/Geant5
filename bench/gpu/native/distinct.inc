// One pass is four disjoint banks on each of the four devices.
// There is no modulo remapping of the Philox key or input reuse.
void runPipe(fs::path root,fs::path input,fs::path atoms) {
  std::unique_ptr<Pipe> cards[4];
  for (int rank=0;rank<4;++rank) {
    check(cudaSetDevice(rank));
    std::vector<Particle> samples[4];
    int most=0;
    for (int j=0;j<4;++j) {
      samples[j]=bank(input,4*rank+j);
      if (samples[j].size()>samples[most].size()) most=j;
    }
    auto& card=cards[rank];
    card=std::make_unique<Pipe>(root,atoms,samples[most],rank);
    for (int j=0;j<4;++j) {
      card->stage(j,samples[j]);
      card->verify(j);
    }
    card->prepare();
    card->verifyBuffers();
  }
  std::ofstream csv("banks.csv"),times("groups.csv");
  csv<<"cards,hits,rep,overlap,bank,part,rank,latency_ms,charged,photons,ends,returns,records,cells,upload,compute,sort,copy\n";
  times<<"cards,hits,rep,overlap,ms_per_event\n";
  for (int score:{1,0}) for (int overlap:{0,1}) {
    if (!score && !overlap) continue;
    for (int rep=-1;rep<5;++rep) {
      auto begin=Clock::now();
      for (int j=0;j<4;++j) {
        for (auto& card:cards) card->issue(j,j,score,overlap);
        for (auto& card:cards) card->scoreBank(j);
        for (auto& card:cards) card->copyBank(j,score);
      }
      for (auto& card:cards) card->drainCopies();
      double elapsed=ms(begin);
      for (auto& card:cards) card->record(csv,4,score,rep,overlap);
      times<<std::setprecision(12)<<4<<','<<score<<','<<rep<<','<<overlap<<','<<elapsed/128<<std::endl;
      std::cout<<"pass "<<score<<" "<<rep<<" "<<overlap<<" "<<elapsed/128<<std::endl;
    }
  }
  csv.close(); times.close();
  require(bool(csv) && bool(times),"timing output");
  for (auto& card:cards) { card->select(); card.reset(); }
}
