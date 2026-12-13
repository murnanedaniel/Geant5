// Included by lease.inc. The two CUDA graphs each own their scratch
// space. Only the compact packets, heads and births survive a launch.
#if !defined(G5_BIG_STREAM) || !defined(G5_EMPTY) || defined(G5_AUDIT)
#error "Async service requires the two-slot compact range service ABI"
#endif

// All Geant4 workers in the process share this pinned allocation. A
// worker retains its slice until the next flush, even after requeueing
// its GPU buffers. Never wait for a slice held by another event.
struct AsyncArena {
  static constexpr std::size_t block=2u<<20;
  static constexpr int blocks=4096;
  unsigned char* base=nullptr;
  std::array<bool,blocks> occupied{};
  std::mutex lock;
  void open() { check(cudaMallocHost(&base,blocks*block)); }
  unsigned char* take(int n) {
    std::lock_guard<std::mutex> guard(lock);
    int span=0;
    for (int i=0;i<blocks;++i) {
      span=occupied[i] ? 0 : span+1;
      if (span==n) {
        int start=i+1-n;
        std::fill_n(occupied.begin()+start,n,true);
        return base+start*block;
      }
    }
    return nullptr;
  }
  void giveBack(unsigned char* ptr,int n) {
    std::lock_guard<std::mutex> guard(lock);
    std::fill_n(occupied.begin()+(ptr-base)/block,n,false);
  }
};

struct AsyncRecords {
  AsyncArena* arena=nullptr;
  int blocks=0;
  unsigned char* data=nullptr;
  std::unique_ptr<unsigned char[]> pageable;
  AsyncRecords()=default;
  AsyncRecords(const AsyncRecords&)=delete;
  AsyncRecords& operator=(const AsyncRecords&)=delete;
  ~AsyncRecords() { release(); }
  void release() {
    if (arena) arena->giveBack(data,blocks);
    arena=nullptr;
    data=nullptr;
    pageable.reset();
  }
  void acquire(AsyncArena& pool,std::size_t bytes) {
    blocks=int((bytes+pool.block-1)/pool.block);
    data=pool.take(blocks);
    if (data) arena=&pool;
    else {
      pageable.reset(new unsigned char[bytes]);
      data=pageable.get();
    }
  }
  void verify(const Response& r) const {
#ifdef G5_DELTA
    require((r.journal && r.steps==nullptr && r.words>0 &&
             r.journal==reinterpret_cast<const delta::Word*>(data)) ||
            (!r.journal && !r.words && r.steps==reinterpret_cast<const Packet*>(data)),
            "wrong journal owner");
    auto* births=data+(r.journal ? r.words*sizeof(delta::Word) : r.count*sizeof(Packet));
#else
    auto* births=data+r.count*sizeof(Packet);
#endif
    auto* heads=births+r.created*sizeof(Birth);
    require(data && (arena || pageable.get()==data) &&
#ifndef G5_DELTA
            r.steps==reinterpret_cast<const Packet*>(data) &&
#endif
            r.births==reinterpret_cast<const Birth*>(births) &&
            r.heads==reinterpret_cast<const int*>(heads) &&
            heads+r.tracks*sizeof(int)==data+r.received,"lost async response ownership");
  }
  template<class T> T* array(std::size_t offset,int count) {
    static_assert(std::is_trivial_v<T> && alignof(T)<=alignof(std::max_align_t));
    require(offset%alignof(T)==0,"misaligned response");
    return ::new (data+offset) T[count];
  }
};

struct AsyncHeader {
  Trace trace;
  Reduction counts;
#ifdef G5_DUAL
  Reduction portions[2];
#endif
  Counters stats;
};
// A queued bulk download on another stream can delay even tiny count
// reads. Publish the header from a single block over mapped host memory.
// The worker reads it only after synchronizing the following event.
__global__ void publishAsyncHeader(const Trace* trace,const Reduction* counts,
                                   const Counters* stats,AsyncHeader* header) {
  if (threadIdx.x==0) {
    header->trace=*trace;
    header->counts=*counts;
#ifdef G5_DUAL
    header->portions[0]=counts[1];
    header->portions[1]=counts[2];
#endif
  }
  auto* dest=reinterpret_cast<unsigned char*>(&header->stats);
  auto* src=reinterpret_cast<const unsigned char*>(stats);
  for (int i=threadIdx.x;i<sizeof(Counters);i+=blockDim.x) dest[i]=src[i];
}

struct AsyncBank {
#ifdef G5_DELTA
  int journal=0;
#endif
  Packet* steps{};
  Birth* births{};
  int* heads{};
  cudaStream_t stream{};
  cudaEvent_t copied{};
  void open(Service* original) {
#ifdef G5_DELTA
    if (auto* value=std::getenv("G5_JOURNAL")) {
      require(std::string(value)=="0" || std::string(value)=="1" || std::string(value)=="2","journal mode");
      journal=*value-'0';
    }
#endif
    steps=original ? original->selected : allocate<Packet>(maxRecords);
    births=original ? original->trace.birth : allocate<Birth>(maxEnds);
    heads=original ? original->trace.heads : allocate<int>(slots+maxEnds);
    check(cudaStreamCreateWithFlags(&stream,cudaStreamNonBlocking));
    check(cudaEventCreateWithFlags(&copied,cudaEventBlockingSync|cudaEventDisableTiming));
  }
  void download(AsyncArena& arena,AsyncRecords& owner,const AsyncHeader& h,Response& r) {
    const int saved=h.counts.saved, children=h.trace.children, tracks=h.trace.roots+children;
#ifdef G5_DELTA
    int words=journal ? delta::indexWords(saved)+h.counts.words : 0;
    require(!journal || (saved>0 && words>delta::indexWords(saved) && words<=delta::capacity),
            "journal capacity");
    const auto packetBytes=journal ? words*sizeof(delta::Word) : saved*sizeof(Packet);
#else
    const auto packetBytes=saved*sizeof(Packet);
#endif
    const auto birthBytes=children*sizeof(Birth);
    const auto headBytes=tracks*sizeof(int);
    const auto bytes=packetBytes+birthBytes+headBytes;
    owner.acquire(arena,bytes);
#ifdef G5_DELTA
    auto* data=journal ? owner.array<delta::Word>(0,words) : nullptr;
    auto* p=journal ? nullptr : owner.array<Packet>(0,saved);
#else
    auto* p=owner.array<Packet>(0,saved);
#endif
    auto* b=owner.array<Birth>(packetBytes,children);
    auto* index=owner.array<int>(packetBytes+birthBytes,tracks);
    check(cudaMemcpyAsync(index,heads,headBytes,cudaMemcpyDeviceToHost,stream));
    if (children) check(cudaMemcpyAsync(b,births,birthBytes,cudaMemcpyDeviceToHost,stream));
#ifdef G5_DELTA
    if (saved) check(cudaMemcpyAsync(owner.data,steps,packetBytes,cudaMemcpyDeviceToHost,stream));
#else
    if (saved) check(cudaMemcpyAsync(p,steps,packetBytes,cudaMemcpyDeviceToHost,stream));
#endif
    check(cudaEventRecord(copied,stream));
    check(cudaEventSynchronize(copied));
    double local;
    std::memcpy(&local,&h.stats.maxError,sizeof local);
    r={p,b,saved,children,tracks,h.stats.iteration,h.stats.hit,h.stats.peak,
       h.trace.roots*sizeof(Particle),bytes,0.,0.,local};
#ifdef G5_DELTA
    r.journal=data;
    r.words=words;
#endif
    r.compact=h.counts;
    r.heads=index;
    r.roots=h.trace.roots;
  }
};

struct AsyncLane {
  Service* worker{};
  Particle* incoming{};
  AsyncHeader* header{};
  AsyncHeader* mapped{};
  cudaEvent_t start{},end{},ready{};
  void open(Service& runner) {
    worker=&runner;
    check(cudaMallocHost(&incoming,slots*sizeof(Particle)));
    check(cudaHostAlloc(reinterpret_cast<void**>(&header),sizeof(AsyncHeader),cudaHostAllocMapped));
    check(cudaHostGetDevicePointer(reinterpret_cast<void**>(&mapped),header,0));
    check(cudaEventCreate(&start));
    check(cudaEventCreate(&end));
    check(cudaEventCreateWithFlags(&ready,cudaEventBlockingSync|cudaEventDisableTiming));
  }
  float compute(const Particle* p,int n,AsyncBank& bank,AsyncHeader& result,
                const Particle* q,int m) {
    auto& w=*worker;
    auto& h=*header;
    auto stream=w.stream;
#ifdef G5_DUAL
    require(n>0 && m>=0 && m<=slots-n && (!m || (q && q->id.event!=p->id.event)),
            "invalid joined input");
#endif
    std::memcpy(incoming,p,n*sizeof(Particle));
    if (m) std::memcpy(incoming+n,q,m*sizeof(Particle));
    n+=m;
    h.trace=w.trace;
    h.trace.heads=bank.heads;
    h.trace.birth=bank.births;
    w.selected=bank.steps;
    w.launch(incoming,n,h.trace,start,end);
#ifdef G5_DELTA
    if (bank.journal) {
      require(bank.steps!=w.trace.step,"aliased journal storage");
      auto* data=reinterpret_cast<delta::Word*>(w.trace.step);
      delta::pack<<<768,128,0,stream>>>(bank.steps,data,w.reduction,w.d.c);
      delta::verify<<<768,128,0,stream>>>(bank.steps,data,w.reduction,w.d.c);
      check(cudaEventRecord(end,stream));
    }
#endif
    publishAsyncHeader<<<1,256,0,stream>>>(w.d.trace,w.reduction,w.d.c,mapped);
    check(cudaGetLastError());
    check(cudaEventRecord(ready,stream));
    check(cudaEventSynchronize(ready));
    Service::validate(h.stats,h.trace,n);
    require(h.trace.roots==n && h.trace.step==w.trace.step && h.trace.heads==bank.heads &&
            h.trace.birth==bank.births,"wrong graph output owner");
#ifdef G5_DUAL
    const auto& a=h.portions[0];
    const auto& b=h.portions[1];
    require(h.trace.firstEvent==p->id.event && h.trace.lastEvent==(m ? q : p)->id.event &&
            a.saved>=n-m && (m ? b.saved>=m : b.saved==0 && b.omitted==0) &&
            a.saved+b.saved==h.counts.saved,"shared callback partition");
    h.counts.omitted=a.omitted+b.omitted;
#endif
    require(h.trace.children>=0 && h.trace.children<=maxEnds &&
            h.counts.saved>=0 && h.counts.saved<=h.trace.steps &&
            h.counts.omitted==h.trace.steps-h.counts.saved,"callback partition");
    float kernel;
    check(cudaEventElapsedTime(&kernel,start,end));
    result=h;
#ifdef G5_DELTA
    // The raw history is now dead. The bank leaves with its encoded
    // replacement. The next launch uploads the lane's new trace address.
    if (bank.journal) std::swap(w.trace.step,bank.steps);
#endif
    return kernel;
  }
};

#ifdef G5_MULTI_SERVICE
constexpr int serviceCapacity=4;
constexpr unsigned long long serviceLimit=64000000000ull;
int activeGraphs() {
  auto* s=std::getenv("G5_ACTIVE_GRAPHS");
  require(s && s[0]>='2' && s[0]<='4' && !s[1],"missing graph count");
  return s[0]-'0';
}
#else
constexpr int serviceCapacity=2;
constexpr unsigned long long serviceLimit=32000000000ull;
constexpr int activeGraphs() { return 2; }
#endif

struct AsyncService {
  bool enabled=false,log=false,failed=false;
  AsyncArena arena;
  std::array<AsyncLane,serviceCapacity> lanes;
  std::array<AsyncBank,2*serviceCapacity> banks;
  std::vector<AsyncLane*> idle;
  std::vector<AsyncBank*> free;
  std::mutex lock;
  std::condition_variable available;
#ifdef G5_COURIER
#include "courier.inc"
#endif
  void open(std::array<Service,serviceCapacity>& workers) {
    require(!enabled,"async initialization failed on another worker");
    auto* mode=std::getenv("G5_ASYNC_SERVICE");
    enabled=mode && std::string(mode)=="1";
#ifdef G5_DELTA
    require(enabled || !std::getenv("G5_JOURNAL") || std::string(std::getenv("G5_JOURNAL"))=="0",
            "journal requires async service");
#endif
    if (!enabled) {
      std::printf("G5_ASYNC_SERVICE enabled=0\n");
      return;
    }
    log=std::getenv("G5_ASYNC_LOG")!=nullptr;
    const std::size_t width=activeGraphs();
    arena.open();
    for (std::size_t i=0;i<width;++i) {
      lanes[i].open(workers[i]);
      idle.push_back(&lanes[i]);
    }
    // Keep the original hard limit on aggregate device memory.
    constexpr std::size_t extra=maxRecords*sizeof(Packet)+maxEnds*sizeof(Birth)+(slots+maxEnds)*sizeof(int);
    std::size_t remaining,total;
    check(cudaMemGetInfo(&remaining,&total));
    for (std::size_t i=0;i<2*width;++i) {
      if (i>=width && total-remaining+extra>=serviceLimit) break;
      banks[i].open(i<width ? &workers[i] : nullptr);
      free.push_back(&banks[i]);
      check(cudaMemGetInfo(&remaining,&total));
    }
    require(free.size()>width && total-remaining<serviceLimit,"async device memory");
#ifdef G5_MULTI_SERVICE
    require(free.size()==2*width && total>78000000000ull,"multi-graph card capacity");
    std::printf("G5_ACTIVE_GRAPHS width=%zu banks=%zu bytes=%zu\n",width,free.size(),total-remaining);
#endif
    std::printf("G5_ASYNC_SERVICE enabled=1 banks=%zu device_bytes=%zu pinned_responses=%zu\n",
                free.size(),total-remaining,arena.blocks*arena.block);
#ifdef G5_COURIER
    startHandlers();
#endif
  }
  void wake() {
#ifdef G5_DUAL
    // Only the oldest pending request can take a free lane and bank.
    // A single notification could wake a reader awaiting its partner.
    available.notify_all();
#else
    available.notify_one();
#endif
  }
#ifndef G5_DUAL
  void run(const Particle* p,int n,Response& r,AsyncRecords& owner) {
    auto arrival=Clock::now();
    require(n>0 && n<=slots,"batch size");
    owner.release();
#ifdef G5_COURIER
    if (dispatch) return submit(p,n,r,owner,arrival);
#endif
    AsyncLane* lane;
    AsyncBank* bank;
    {
      std::unique_lock<std::mutex> guard(lock);
      available.wait(guard,[this]{ return failed || (!idle.empty() && !free.empty()); });
      require(!failed,"previous async service failure");
      lane=idle.back();
      idle.pop_back();
      bank=free.back();
      free.pop_back();
    }
    AsyncHeader result;
    execute(p,n,nullptr,0,r,owner,lane,bank,arrival,result);
  }
#endif
  // The caller holds exclusive leases on both resources. Snapshot all
  // completion metadata before allowing another graph to reuse the lane.
  void execute(const Particle* p,int n,const Particle* q,int m,Response& r,
               AsyncRecords& owner,AsyncLane* lane,AsyncBank* bank,
               Clock::time_point arrival,AsyncHeader& result) {
    double queued=ms(arrival);
    try {
      float kernel=lane->compute(p,n,*bank,result,q,m);

#ifdef G5_DELTA
      if (bank->journal==2) {
        bank->download(arena,owner,result,r);
        owner.verify(r);
        delta::audit(lane->worker->trace.step,r,bank->stream);
      }
#endif
      // The ready event covers the graph and all metadata reads. No
      // subsequent operation touches scratch, input or the live trace.
      {
        std::lock_guard<std::mutex> guard(lock);
        idle.push_back(lane);
        lane=nullptr;
      }
      wake();
      // Caller-owned roots outlive this check, even for a queued peer.
      Service::energyClosure(p,n,result.stats,q,m);
      auto copy=Clock::now();
#ifdef G5_DELTA
      if (bank->journal!=2) {
        bank->download(arena,owner,result,r);
        owner.verify(r);
      }
      if (bank->journal) std::printf("G5_JOURNAL mode=%d event=%llu packets=%d raw=%zu encoded=%zu received=%llu verified=%d\n",
           bank->journal,(unsigned long long)p->id.event,r.count,r.count*sizeof(Packet),
           r.words*sizeof(delta::Word),(unsigned long long)r.received,r.count);
#else
      bank->download(arena,owner,result,r);
      owner.verify(r);
#endif
      {
        std::lock_guard<std::mutex> guard(lock);
        free.push_back(bank);
      }
      wake();
      r.kernel=kernel;
      r.wall=ms(arrival);
      if (log) std::printf("G5_ASYNC event=%llu roots=%d packets=%d pinned=%d queue_ms=%.4f kernel_ms=%.4f copy_ms=%.4f wall_ms=%.4f\n",
          (unsigned long long)p->id.event,n+m,r.count,int(owner.arena!=nullptr),queued,r.kernel,ms(copy),r.wall);
    } catch (...) {
      // Quarantine any partial DMA before the worker can free its slice.
      // Never put a failed buffer or graph back in circulation.
      {
        std::lock_guard<std::mutex> guard(lock);
        failed=true;
      }
      available.notify_all();
      if (lane) cudaStreamSynchronize(lane->worker->stream);
      cudaStreamSynchronize(bank->stream);
      throw;
    }
  }
};
