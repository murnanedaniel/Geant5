// The clock begins with the raw bank in host memory. Do all reads of the
// particles used for grouping, the assignment, and the copies to the
// pinned staging slots inside the clock. File I/O and allocation are out.
#ifdef G5_FILE_STREAM
constexpr int nEvents=5120,blocksPerCard=50,blockCount=4*blocksPerCard;
#elif defined(G5_WIDE_GROUPS)
constexpr int nEvents=1024, blocksPerCard=8, blockCount=4*blocksPerCard;
static_assert(blocksPerCard==Pipe::partitions);
#elif defined(G5_EXTENDED)
constexpr int nEvents=1024, blocksPerCard=10, blockCount=4*blocksPerCard;
#else
constexpr int nEvents=512, blocksPerCard=5, blockCount=4*blocksPerCard;
#endif
struct FreshPlan {
  std::array<std::vector<int>,blockCount> lists;
  std::array<int,blockCount> lengths{};
  std::array<double,blockCount> load{};
  std::array<double,nEvents> energy{};
};
struct FreshBank {
  std::vector<std::int64_t> header;
  std::vector<Bank> rows;
  explicit FreshBank(fs::path file) {
    std::ifstream in(file,std::ios::binary);
    header=take<std::int64_t>(in,nEvents+2);
    std::int64_t expected=21490865;
#ifdef G5_EXTENDED
    require(std::getenv("G5_EXPECT_ROOTS"),"missing checked input size");
    expected=std::stoll(std::getenv("G5_EXPECT_ROOTS"));
#ifdef G5_FILE_STREAM
    require(header[1025]==43517772 && expected>header[1025],"production prefix");
#endif
    require(header[513]==21490865 && expected>header[513],"changed prefix");
#endif
    require(header.front()==nEvents && header[1]==0 && header.back()==expected &&
            std::is_sorted(header.begin()+1,header.end()),"fresh event bank");
    rows=take<Bank>(in,header.back());
    require(in.peek()==EOF,"fresh trailing records");
  }
  FreshPlan group() const {
    FreshPlan plan;
#ifdef G5_FILE_STREAM
    for (int h=0;h<5;++h) section(plan,h*1024,(h+1)*1024,h*40,(h+1)*40);
#elif defined(G5_HEAD_BANK)
    section(plan,0,headCount,0,4);
    section(plan,headCount,nEvents,4,blockCount);
#else
    section(plan,0,nEvents,0,blockCount);
#endif
    return plan;
  }
#ifdef G5_HEAD_BANK
  static constexpr int headCount=96;
#endif
  void section(FreshPlan& plan,int first,int end,int lo,int hi) const {
    require(first>=0 && first<end && end<=nEvents && lo>=0 && lo<hi && hi<=blockCount,
            "invalid grouping interval");
    constexpr int lanes=blockCount>40 ? 40 : blockCount;
    std::array<std::future<void>,lanes> workers;
    for (int k=0;k<lanes;++k) workers[k]=std::async(std::launch::async,[&,k]{
      for (int e=first+k;e<end;e+=lanes) {
        double energy=0.;
        for (auto i=header[e+1];i<header[e+2];++i) {
          const auto& x=rows[i];
          require(x.event==e && x.energy>0,"wrong input key");
          energy+=x.energy+rest(x.pdg);
        }
        require(energy>0. && std::isfinite(energy),"invalid event energy");
        plan.energy[e]=energy;
      }
    });
    for (auto& job:workers) job.get();
    std::array<int,nEvents> order;
    std::iota(order.begin(),order.end(),0);
    std::stable_sort(order.begin()+first,order.begin()+end,[&](int a,int b){return plan.energy[a]>plan.energy[b];});
#ifdef G5_LONG_FIT
    // Shift 60% of a mean group from each last slot to the rest of
    // the bank to reduce the exposed transfer. Do not split an event.
    if (hi==blockCount) {
      const double reserve=0.60*std::accumulate(plan.energy.begin()+first,plan.energy.begin()+end,0.)/(hi-lo);
      for (int k=blockCount-4;k<blockCount;++k) plan.load[k]=reserve;
    }
#elif defined(G5_FRESH_TUNE)
    // Reserve part of the final wave to shorten the nonoverlapped drain.
    // This only changes input grouping. No particle is dropped or split.
    const double reserve=std::accumulate(plan.energy.begin(),plan.energy.end(),0.)/(4.*blockCount);
    for (int k=blockCount-4;k<blockCount;++k) plan.load[k]=reserve;
#endif
    for (int i=first;i<end;++i) {
      int e=order[i];
      int k=std::min_element(plan.load.begin()+lo,plan.load.begin()+hi)-plan.load.begin();
      plan.load[k]+=plan.energy[e];
      plan.lengths[k]+=header[e+2]-header[e+1];
      plan.lists[k].push_back(e);
    }
    for (int k=lo;k<hi;++k) std::sort(plan.lists[k].begin(),plan.lists[k].end());
  }
  // Independently expand the immutable input for the baseline kernel.
  std::vector<Particle> expand(const std::vector<int>& list) const {
    std::vector<Particle> out;
    for (int e:list) for (auto i=header[e+1];i<header[e+2];++i) {
      const auto& b=rows[i];
      require(b.event==e && b.track>0 && b.weight==1. && (b.pdg==22 || std::abs(b.pdg)==11),"root fields");
      Particle p{};
      p.id={unsigned(e),unsigned(b.track),unsigned(b.parent),unsigned(b.track),b.pdg,b.type*1000+b.subtype};
      p.position=b.pos;
      double mag=std::sqrt(double(b.x)*b.x+double(b.y)*b.y+double(b.z)*b.z);
      require(std::abs(mag-1)<1.e-6 && std::isfinite(b.time+dot(b.pos,b.pos)),"root state");
      p.direction={b.x/mag,b.y/mag,b.z/mag};
      p.kineticMeV=b.energy; p.weight=b.weight; p.timeNs=b.time;
      p.placement=askHost; p.boundary=(b.flag&3)==1;
      p.rangeFactor=.04; p.firstScatter=true;
      for (auto& y:p.cache) y={farAway,0.,-1};
      for (auto& y:p.depth) y=-1.;
      out.push_back(p);
    }
    return out;
  }
  void stage(Pipe& gpu,int k,const FreshPlan& plan) const {
    auto& dest=*gpu.raw[k/4];
    std::size_t used=0;
    for (int e:plan.lists[k]) {
      auto size=header[e+2]-header[e+1];
      require(used+size<=dest.size,"staging capacity");
      std::memcpy(dest.ptr+used,rows.data()+header[e+1],size*sizeof(Bank));
      used+=size;
    }
    require(used==dest.size,"staging length");
  }
};

#ifdef G5_LOSS_INDEX
#include "loss_index.inc"
#endif
#ifdef G5_FRESH_COLUMNS
#include "columnar.inc"
#elif defined(G5_COOPERATIVE)
#include "resident_queue.inc"
#elif defined(G5_FRESH_TUNE)
#include "tune_delivery.inc"
#endif
#ifdef G5_REFILL_SCALE
#include "refill_scale.inc"
#elif defined(G5_FILE_STREAM)
#include "file_stream.inc"
#elif defined(G5_MERGE_IO)
#include "fastmerge.inc"
#elif defined(G5_REFILL_BANK)
#include "refill.inc"
#elif defined(G5_EXTENDED)
#include "extended.inc"
#endif
void runPipe(fs::path root,fs::path input,fs::path atoms) {
#ifdef G5_FRESH_TUNE
  std::signal(SIGSEGV,traceFailure);
#endif
#ifdef G5_ACTIVITY_TIMELINE
  timeline::open();
#endif
#ifdef G5_FILE_STREAM
  const auto preflightBegin=Clock::now();
#endif
  FreshBank source(input);
  const auto plan=source.group();
  std::ofstream assignment("assignment.csv");
  assignment<<"event,rank,part,incident_mev,roots\n"<<std::setprecision(17);
  std::array<int,nEvents> found{};
  for (int k=0;k<blockCount;++k) {
    require(plan.lengths[k]>0 && plan.lengths[k]<=slots,"initial slots");
    for (int e:plan.lists[k]) {
      ++found.at(e);
      assignment<<e<<','<<k%4<<','<<k/4<<','<<plan.energy[e]<<','<<source.header[e+2]-source.header[e+1]<<'\n';
    }
  }
  for (int n:found) require(n==1,"missing or repeated input");
  assignment.close();
  require(bool(assignment),"writing assignments");
  Cards cards;
  std::array<std::future<void>,4> tasks;
  for (int rank=0;rank<4;++rank) {
    check(cudaSetDevice(rank));
#ifdef G5_REFILL_SCALE
    int most=std::max_element(plan.lengths.begin(),plan.lengths.end())-plan.lengths.begin();
#else
    int most=rank;
    for (int k=rank;k<blockCount;k+=4) if (plan.lengths[k]>plan.lengths[most]) most=k;
#endif
    auto largest=source.expand(plan.lists[most]);
    cards[rank]=std::make_unique<Pipe>(root,atoms,largest,rank);
  }
  for (int rank=0;rank<4;++rank) tasks[rank]=std::async(std::launch::async,[&,rank]{
    auto& gpu=*cards[rank];
    gpu.select();
    for (int k=rank;k<blockCount;k+=4) {
      int part=k/4;
      gpu.stage(part,source.expand(plan.lists[k]));
      gpu.raw[part]=std::make_unique<Pinned<Bank>>(plan.lengths[k]);
      source.stage(gpu,k,plan);
      gpu.verify(part);
    }
  });
  for (auto& task:tasks) task.get();
  // Global CUDA stream capture must not overlap allocations, checks
  // or library calls in a different worker. Keep graph creation outside
  // the checks. All verified banks still run in parallel during timing.
  for (auto& card:cards) card->prepare();
  for (int rank=0;rank<4;++rank) tasks[rank]=std::async(std::launch::async,[&,rank]{
    auto& gpu=*cards[rank];
    gpu.select();
    for (int part=0;part<blocksPerCard;++part) {
#ifdef G5_FILE_STREAM
      gpu.stage(part,source.expand(plan.lists[4*part+rank]));
#endif
      gpu.verifyBuffers(part);
    }
  });
  for (auto& task:tasks) task.get();
#ifdef G5_FRESH_COLUMNS
  for (auto& card:cards) columnar::install(*card);
  for (int i=0;i<4;++i)
#ifdef G5_FILE_STREAM
    tasks[i]=std::async(std::launch::async,columnar::prepare,std::ref(*cards[i]),std::cref(source),std::cref(plan));
#else
    tasks[i]=std::async(std::launch::async,columnar::prepare,std::ref(*cards[i]));
#endif
  for (auto& task:tasks) task.get();
#endif
  for (int rank=0;rank<4;++rank)
    std::printf("fresh_verified rank=%d groups=%d\n",rank,blocksPerCard);
#ifdef G5_EXTENDED
#ifdef G5_FILE_STREAM
  std::printf("preflight_ms=%.6f\n",ms(preflightBegin));
#endif
  runExtended(cards,source,plan);
#ifdef G5_WIDE_GROUPS
  struct rusage usage{};
  require(!getrusage(RUSAGE_SELF,&usage),"missing peak RSS");
  std::printf("wide_groups parts=%d pinned=%llu peak_kib=%ld\n",blocksPerCard,peakPinnedBytes.load(),usage.ru_maxrss);
#endif
#elif defined(G5_FRESH_TUNE) && !defined(G5_FRESH_COLUMNS)
  evaluate(cards,source,plan);
#else
#ifdef G5_COOPERATIVE
  const char* option=std::getenv("G5_RESIDENT_QUEUE");
  require(option,"missing resident mode");
  int mode=resident::parseMode(option);
  if (mode) {
    for (int i=0;i<4;++i)
      tasks[i]=std::async(std::launch::async,resident::prepare,std::ref(*cards[i]),mode);
    for (auto& task:tasks) task.get();
  }
#endif
  std::ofstream csv("stream.csv"),rates("rates.csv");
  csv<<"rank,hits,passes,rep,index,slot,latency_ms,ends,returns,births,records,cells,hash,upload,compute,sort,copy\n";
  rates<<"passes,rep,prepare_ms,wall_ms,ms_per_event\n"<<std::setprecision(13);
  for (int repeat:{1,4}) for (int rep=-1;rep<5;++rep) {
#ifdef G5_ACTIVITY_TIMELINE
    if (repeat!=1 || rep>0) continue;
    if (rep==0) timeline::start();
#endif
    double prep=0;
    std::array<std::ostringstream,4> logs;
    auto begin=Clock::now();
    for (int pass=0;pass<repeat;++pass) {
      auto packing=Clock::now();
      const auto trial=source.group();
      require(plan.lists==trial.lists && plan.lengths==trial.lengths && plan.energy==trial.energy,"changed grouping");
      std::array<std::future<void>,blockCount> fill;
      for (int k=0;k<blockCount;++k) fill[k]=std::async(std::launch::async,[&,k]{
        source.stage(*cards[k%4],k,trial);
      });
      for (auto& f:fill) f.get();
      prep+=ms(packing);
      for (int i=0;i<4;++i)
#ifdef G5_FRESH_COLUMNS
        tasks[i]=std::async(std::launch::async,columnar::run,std::ref(*cards[i]),rep,std::ref(logs[i]));
#else
        tasks[i]=std::async(std::launch::async,independent,std::ref(*cards[i]),1,1,rep,std::ref(logs[i]),blocksPerCard);
#endif
      for (auto& task:tasks) task.get();
    }
    double wall=ms(begin);
#ifdef G5_ACTIVITY_TIMELINE
    if (rep==0) timeline::finish();
#endif
    rates<<repeat<<','<<rep<<','<<prep<<','<<wall<<','<<wall/(nEvents*repeat)<<std::endl;
    std::cout<<"delivery fresh "<<repeat<<" rep "<<rep<<" ms "<<wall/(nEvents*repeat)<<std::endl;
    for (auto& log:logs) csv<<log.str();
  }
  csv.close(); rates.close();
  require(bool(csv) && bool(rates),"stream files");
#endif
  for (auto& card:cards) { card->select(); card.reset(); }
}
