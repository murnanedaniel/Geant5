// Each H2D request reads directly from the original raw event. The offset
// of every event in the destination is derived again on each repetition.
namespace directbank {
void submit(Pipe& gpu,const FreshBank& bank,const FreshPlan& plan,int part,cudaEvent_t prior) {
  require(gpu.prefetched==-1 && gpu.incoming && gpu.gathered,"overlapping input leases");
  if (prior) check(cudaStreamWaitEvent(gpu.incoming,prior,0));
  const int k=4*part+gpu.rank;
  const auto size=gpu.raw[part]->size;
  require(size==gpu.groupsOfEight[part]->size && size==size_t(plan.lengths.at(k)) &&
          size<=gpu.input.size,"raw group size");
  size_t used=0;
  for (int e:plan.lists.at(k)) {
    const auto first=bank.header.at(e+1),last=bank.header.at(e+2);
    require(0<=first && first<last && size_t(last)<=bank.rows.size() &&
            used+size_t(last-first)<=size,"invalid source interval");
    check(cudaMemcpyAsync(gpu.staging+used,bank.rows.data()+first,
                          size_t(last-first)*sizeof(Bank),cudaMemcpyHostToDevice,gpu.incoming));
    used+=last-first;
  }
  require(used==size,"incomplete raw group");
  check(cudaEventRecord(gpu.gathered,gpu.incoming));
  gpu.prefetched=part;
}

// The reference staging slots were filled by the independent host pack.
// Round trip direct DMA before permitting any timing. Run the original
// full root field comparison again on this path for every destination.
void verify(Pipe& gpu,const FreshBank& bank,const FreshPlan& control) {
  gpu.select();
  check(cudaStreamCreateWithFlags(&gpu.incoming,cudaStreamNonBlocking));
  check(cudaEventCreateWithFlags(&gpu.gathered,cudaEventDisableTiming));
  Pinned<Bank> checkBank(gpu.input.size);
  Pinned<Particle> checkRoot(gpu.input.size);
  for (int part=0;part<blocksPerCard;++part) {
    const auto* original=gpu.prepareInput(part);
    submit(gpu,bank,control,part,nullptr);
    gpu.decodePrefetch(part);
    checkBank.pull(gpu.staging,gpu.n,gpu.stream);
    checkRoot.pull(gpu.start,gpu.n,gpu.stream);
    check(cudaStreamSynchronize(gpu.stream));
    require(!std::memcmp(checkBank.ptr,gpu.raw[part]->ptr,size_t(gpu.n)*sizeof(Bank)),
            "changed direct input");
    for (int i=0;i<gpu.n;++i) {
      Outcome a{},b{};
      a.next=original[i]; b.next=checkRoot.ptr[i];
      require(cost::same(a,b),"changed direct decoded root");
    }
    std::printf("gather_verified rank=%d part=%d roots=%d\n",gpu.rank,part,gpu.n);
  }
}

void run(Pipe& gpu,const FreshBank& bank,const FreshPlan& trial,bool direct,
         int rep,std::ostream& records,std::ostream& progress,
         std::shared_future<double> suffix) {
  gpu.select();
#ifdef G5_HEAD_BANK
  require(!gpu.auditTail,"tail preflight missing");
#endif
  gpu.splitTail=direct;
  auto fill=[&](int part) { bank.stage(gpu,4*part+gpu.rank,trial); };
  std::future<void> pending;
  if (direct) submit(gpu,bank,trial,0,nullptr);
  else pending=std::async(std::launch::async,fill,0);
  for (int part=0;part<blocksPerCard;++part) {
    const int j=part%2;
    const bool tail=direct && part==blocksPerCard-1;
    if (!direct) pending.get();
    // Launch the previous DMA first when issue() also sends completed
    // prefixes. Its event is still exclusively owned by the previous
    // slot until consume() checks that group's receipt.
    if (tail) columnar::transfer(gpu,1-j);
    gpu.issue(j,part,1,true);
    // The group-zero graph runs during the suffix scan. Never inspect
    // a field of another group until the suffix comparison has passed.
    if (!part && suffix.valid()) suffix.get();
    if (part+1<blocksPerCard) {
      if (direct) submit(gpu,bank,trial,part+1,gpu.transfers[j]->time.e[1]);
      else pending=std::async(std::launch::async,fill,part+1);
    }
    if (part) {
      if (!tail) check(cudaStreamWaitEvent(gpu.dma,gpu.transfers[j]->time.e[1],0));
      records<<direct<<',';
      columnar::consume(gpu,part-1,rep,records,tail);
    }
    columnar::score(gpu,j);
  }
  const int last=(blocksPerCard-1)%2;
  const auto prefix=gpu.copied[last];
  const auto& c=gpu.transfers[last]->n;
  require((direct && prefix.snapshots>0 && prefix.births>0 && prefix.ends>0) ||
          (!direct && !prefix.snapshots && !prefix.births && !prefix.ends),"tail delivery inactive");
  records<<direct<<',';
  columnar::consume(gpu,blocksPerCard-1,rep,records);
  require(gpu.prefetched==-1 && gpu.copied[last].births==c.children && gpu.copied[last].ends==c.end,
          "unfinished input or output");
  progress<<direct<<','<<rep<<','<<gpu.rank<<','<<prefix.snapshots<<','<<prefix.births<<','
          <<c.children<<','<<prefix.ends<<','<<c.end<<'\n';
}
} // namespace directbank

void runExtended(Cards& cards,const FreshBank& bank,const FreshPlan& control) {
  static_assert(blocksPerCard==Pipe::partitions && blocksPerCard>2);
  // Page locking is an allocation property. No event selection, input
  // copies or permutation of records is done by registration.
  auto* original=const_cast<Bank*>(bank.rows.data());
  check(cudaHostRegister(original,bank.rows.size()*sizeof(Bank),cudaHostRegisterPortable));
  std::array<std::future<void>,4> tasks;
  for (int i=0;i<4;++i) tasks[i]=std::async(std::launch::async,[&,i]{
    directbank::verify(*cards[i],bank,control);
  });
  for (auto& job:tasks) job.get();

  std::ofstream csv("stream.csv"),rates("rates.csv"),early("prefix.csv");
  csv<<"schedule,rank,hits,passes,rep,index,slot,latency_ms,ends,returns,births,records,cells,hash,upload,compute,sort,copy\n";
  rates<<"schedule,rep,group_ms,wall_ms,ms_per_event\n"<<std::setprecision(13);
  early<<"schedule,rep,rank,snapshots,early_births,births,early_ends,ends\n";
  for (int rep=-1;rep<5;++rep) for (int turn=0;turn<2;++turn) {
    const bool direct=turn^int(rep>=0 && (rep&1));
    std::array<std::ostringstream,4> logs,progress;
    const auto start=Clock::now();
    FreshPlan trial;
    auto same=[&]{
      require(control.lists==trial.lists && control.lengths==trial.lengths &&
              control.energy==trial.energy && control.load==trial.load,"changed grouping");
    };
    std::shared_future<double> suffix;
    std::array<std::future<void>,4> runs;
#ifdef G5_HEAD_BANK
    if (direct) {
      constexpr int split=FreshBank::headCount;
      bank.section(trial,0,split,0,4);
      for (int k=0;k<4;++k)
        require(control.lists[k]==trial.lists[k] && control.lengths[k]==trial.lengths[k],
                "changed head group");
      require(std::equal(control.energy.begin(),control.energy.begin()+split,trial.energy.begin()),
              "changed head energy");
      suffix=std::async(std::launch::async,[&]{
        bank.section(trial,FreshBank::headCount,nEvents,4,blockCount);
        same();
        return ms(start);
      }).share();
    } else
#endif
    {
      trial=bank.group();
      same();
    }
    double grouping=ms(start);
    for (int i=0;i<4;++i) runs[i]=std::async(std::launch::async,[&,i]{
      directbank::run(*cards[i],bank,trial,direct,rep,logs[i],progress[i],suffix);
    });
    for (auto& job:runs) job.get();
    if (suffix.valid()) grouping=suffix.get();
    const double elapsed=ms(start);
    rates<<direct<<','<<rep<<','<<grouping<<','<<elapsed<<','<<elapsed/nEvents<<std::endl;
    for (auto& log:logs) csv<<log.str();
    for (auto& line:progress) early<<line.str();
    std::cout<<"direct "<<direct<<" trial "<<rep<<" ms "<<elapsed/nEvents<<std::endl;
  }
  csv.close(); rates.close(); early.close();
  require(bool(csv) && bool(rates) && bool(early),"direct files");
  for (auto& card:cards) {
    card->select();
    check(cudaStreamDestroy(card->incoming));
    check(cudaEventDestroy(card->gathered));
  }
  check(cudaHostUnregister(original));
}
