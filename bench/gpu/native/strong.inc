// Rank zero can address all eight groups. The other cards hold only
// their two groups. No host reallocation or regrouping inside the clock.
void runPipe(fs::path root,fs::path input,fs::path atoms) {
  auto events=arrangeInputs(input,true);
  Cards cards;
  for (int i=0;i<4;++i) {
    check(cudaSetDevice(i));
    int base=i*2,n=i ? 2 : 8;
    int most=base;
    for (int j=0;j<n;++j)
      if (events[base+j].size()>events[most].size()) most=base+j;
    auto& card=cards[i];
    card=std::make_unique<Pipe>(root,atoms,events[most],i);
    for (int j=0;j<n;++j) {
      card->stage(j,events[base+j]);
      card->verify(j);
      require(card->hash[j]==cards[0]->hash[base+j],"different partition on second card");
    }
    card->prepare();
    card->verifyBuffers();
    for (int j=0;j<n;++j) if (j!=i%2) {
      int slot=j%2;
      card->issue(slot,j,1,true);
      card->scoreBank(slot);
      card->copyBank(slot,1);
      card->drainCopies();
      require(card->d.wire.birth!=nullptr,"expected lossless encoding");
      card->checkWire(slot);
      card->verifyLineage(*card->transfers[slot]);
    }
  }
  std::ofstream summary("widths.csv");
  summary<<"cards,hits,passes,rep,wall_ms,ms_per_event\n";
  constexpr int passes=5;
  for (int score:{1,0}) for (int rep=-1;rep<5;++rep) for (int width:{1,4}) {
    std::array<std::future<void>,4> workers;
    std::array<std::ostringstream,4> logs;
    auto start=Clock::now();
    for (int k=0;k<width;++k)
      workers[k]=std::async(std::launch::async,independent,std::ref(*cards[k]),passes,score,rep,
                            std::ref(logs[k]),8/width);
    for (int k=0;k<width;++k) workers[k].get();
    double elapsed=ms(start);
    std::ofstream csv("stream-"+std::to_string(width)+".csv",std::ios::app);
    for (int k=0;k<width;++k) csv<<logs[k].str();
    csv.close();
    require(bool(csv),"scaling records");
    summary<<width<<','<<score<<','<<passes<<','<<rep<<','<<std::setprecision(13)<<elapsed
           <<','<<elapsed/(128*passes)<<std::endl;
    std::cout<<"scale "<<width<<" "<<score<<" "<<rep<<" "<<elapsed/(128*passes)<<std::endl;
  }
  summary.close();
  require(bool(summary),"scaling results");
  for (auto& card:cards) {card->select(); card.reset();}
}
