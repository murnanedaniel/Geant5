// One worker per GPU. The CPU calls only once per incoming bank.
#define G5_GRAPH
#include "loop.cu"
#ifdef G5_EMPTY
#include "compact.cuh"
#ifdef G5_BRANCH_TAGS
#include "mark_branches.cuh"
#endif
#endif
#ifdef G5_DELTA
#include "delta.cuh"
#endif
namespace odd {
namespace {
struct Service {
  Device d{};
  Trace trace{};
#ifdef G5_DUAL
  Reduction portions[3]{};
#endif
#ifdef G5_AUDIT
  std::vector<int> population;
  std::uint64_t memory{};
#endif
  Particle* input=nullptr;
  cudaStream_t stream{};
  cudaGraphExec_t exec{};
#ifdef G5_READBACK
  std::vector<Contribution> scored;
#endif
  std::vector<Packet> steps;
  std::vector<Birth> births;
#ifdef G5_INDEX
  std::vector<int> heads;
#ifdef G5_EMPTY
  Packet* selected;
#ifdef G5_BRANCH_TAGS
  bool markBranches=false;
#endif
  Reduction* reduction;
#endif
#endif
#ifdef G5_SLEEPING
  cudaEvent_t copied{};
#endif
  void finishTransfer() {
#ifdef G5_SLEEPING
    // A lease has exclusive use of this stream through both transfers.
    // The host can block on the event while unrelated workers proceed.
    if (copied) {
      check(cudaEventRecord(copied,stream));
      check(cudaEventSynchronize(copied));
      return;
    }
#endif
    check(cudaStreamSynchronize(stream));
  }
  void open(const char* root,const char* activation) {
    if (input) return;
    check(cudaSetDevice(0));
    cudaDeviceProp gpu{};
    check(cudaGetDeviceProperties(&gpu,0));
    require(std::string(gpu.name).find("A100")!=std::string::npos,"device");
    d=allocateDevice(root,activation);
#ifdef G5_STREAM
    d.mode=8;
    d.search=d.leaf=1;
    d.depth=1;
    d.tail=4;
    d.threshold=32768;
    d.append=d.resume=d.planes=true;
    d.boundaries=allocate<Crossing>(slots);
    d.paused=allocate<Stop>(32768);
    d.partial=allocate<Energy>(tallySize);
    d.db.optical=3;
#ifdef G5_LIVE_SCHEDULE
#include "live_schedule.inc"
#endif
#else
    if (std::getenv("G5_GRAPH_FOUR")) d.mode=2;
#endif
#ifdef G5_AUDIT
    trace.queue=allocate<int>(maxWaves);
    trace.allCallbacks=std::getenv("G5_ALL_CALLBACKS")!=nullptr;
#endif
#ifdef G5_PASSIVE
    trace.packedPairs=std::getenv("G5_PACK_PAIRS") ? std::stoi(std::getenv("G5_PACK_PAIRS")) : 0;
    require(trace.packedPairs>=0 && trace.packedPairs<=2,"pair compression mode");
    std::printf("G5_PASSIVE_MODE enabled=%d\n",trace.packedPairs);
#endif
    trace.step=allocate<Packet>(maxRecords);
    trace.birth=allocate<Birth>(maxEnds);
#ifdef G5_INDEX
    trace.heads=allocate<int>(slots+maxEnds);
#ifdef G5_EMPTY
    selected=allocate<Packet>(maxRecords);
#ifdef G5_BRANCH_TAGS
    markBranches=std::getenv("G5_MARK_BRANCHES")!=nullptr;
    std::printf("G5_BRANCH_TAGS active=%d bytes=%zu\n",int(markBranches),sizeof(Packet));
#endif
#ifdef G5_DUAL
    reduction=allocate<Reduction>(3);
#else
    reduction=allocate<Reduction>(1);
#endif
#endif
#endif
    input=allocate<Particle>(slots);
    d.trace=allocate<Trace>(1);
    check(cudaStreamCreateWithFlags(&stream,cudaStreamNonBlocking));
#ifdef G5_SLEEPING
    if (std::getenv("G5_WAIT_EVENT"))
      check(cudaEventCreateWithFlags(&copied,cudaEventBlockingSync|cudaEventDisableTiming));
    std::printf("G5_SLEEPING enabled=%d\n",int(bool(copied)));
#endif
    exec=graph(d,stream);
    std::size_t free,total;
    check(cudaMemGetInfo(&free,&total));
    std::printf("G5_NATIVE_DEVICE pci=%d bytes=%lu\n",gpu.pciBusID,(unsigned long)(total-free));
#ifdef G5_MULTI_SERVICE
    require(total>78000000000ull && total-free<64000000000ull,"large card device memory");
#else
    require(total-free<32000000000ull,"device memory");
#endif
#ifdef G5_AUDIT
    memory=total-free;
#endif
  }
  void launch(const Particle* incoming,int n,Trace& records,cudaEvent_t a,cudaEvent_t b) {
    records.steps=records.children=0;
#ifdef G5_DUAL
    records.firstEvent=unsigned(incoming[0].id.event);
#ifdef G5_ASYNC_SERVICE
    records.lastEvent=unsigned(incoming[n-1].id.event);
#endif
#endif
#ifdef G5_INDEX
    records.roots=n;
    check(cudaMemsetAsync(records.heads,0xff,n*sizeof(int),stream));
#endif
    check(cudaMemsetAsync(d.c,0,sizeof(Counters),stream));
    check(cudaMemcpyAsync(d.trace,&records,sizeof(records),cudaMemcpyHostToDevice,stream));
    check(cudaMemcpyAsync(input,incoming,n*sizeof(Particle),cudaMemcpyHostToDevice,stream));
    check(cudaEventRecord(a,stream));
    seed<<<(n+127)/128,128,0,stream>>>(d,input,n);
#ifdef G5_STREAM
    check(cudaMemsetAsync(d.partial,0,tallySize*sizeof(Energy),stream));
#endif
    check(cudaGraphLaunch(exec,stream));
#ifdef G5_STREAM
    reduceEnergy<<<tallySize/128,128,0,stream>>>(d);
#endif
#ifdef G5_EMPTY
#ifdef G5_DUAL
    check(cudaMemsetAsync(reduction,0,sizeof portions,stream));
#else
    check(cudaMemsetAsync(reduction,0,sizeof(Reduction),stream));
#endif
    compact<<<768,128,0,stream>>>(d,selected,reduction);
#ifdef G5_BRANCH_TAGS
    if (markBranches) {
      branch::link<<<768,128,0,stream>>>(d,selected,reduction);
      branch::propagate<<<768,128,0,stream>>>(d,selected,reduction);
      check(cudaGetLastError());
    }
#endif
#endif
    check(cudaEventRecord(b,stream));
  }
  static void validate(const Counters& stats,const Trace& trace,int n) {
    if (stats.failed) throw std::runtime_error("device audit "+std::to_string(stats.failed));
    require(stats.end+stats.back-stats.vacancies==n+stats.children,"incomplete graph");
    require(trace.steps>0 && trace.steps<=maxRecords && trace.children==stats.children,"incomplete trace");
  }
  static double energyClosure(const Particle* incoming,int n,const Counters& stats,
                              const Particle* partner=nullptr,int m=0) {
    double incident=0.;
    for (int i=0;i<n;++i) incident+=incoming[i].kineticMeV+rest(incoming[i].id.pdg);
    for (int i=0;i<m;++i) incident+=partner[i].kineticMeV+rest(partner[i].id.pdg);
    double residual=incident+stats.borrowed-stats.returnedMass-stats.deposit-stats.removed-stats.lateEnergy-stats.backEnergy;
    require(fabs(residual)<1.e-8*fmax(1.,incident),"energy closure");
    return residual;
  }
  void run(const Particle* incoming,int n,Response& reply) {
    require(n>0 && n<=slots,"batch size");
    auto begin=Clock::now();
    cudaEvent_t a,b;
    check(cudaEventCreate(&a)); check(cudaEventCreate(&b));
    launch(incoming,n,trace,a,b);
#ifdef G5_EMPTY
    Reduction counts;
#ifdef G5_DUAL
    check(cudaMemcpyAsync(portions,reduction,sizeof portions,cudaMemcpyDeviceToHost,stream));
#else
    check(cudaMemcpyAsync(&counts,reduction,sizeof(counts),cudaMemcpyDeviceToHost,stream));
#endif
#endif
    Counters stats;
    check(cudaMemcpyAsync(&stats,d.c,sizeof(stats),cudaMemcpyDeviceToHost,stream));
    check(cudaMemcpyAsync(&trace,d.trace,sizeof(trace),cudaMemcpyDeviceToHost,stream));
    finishTransfer();
    validate(stats,trace,n);
#ifdef G5_INDEX
    heads.resize(n+trace.children);
    check(cudaMemcpyAsync(heads.data(),trace.heads,heads.size()*sizeof(int),cudaMemcpyDeviceToHost,stream));
#endif
#ifdef G5_AUDIT
    population.resize(stats.iteration);
    check(cudaMemcpyAsync(population.data(),trace.queue,stats.iteration*sizeof(int),cudaMemcpyDeviceToHost,stream));
    double residual=energyClosure(incoming,n,stats);
#endif
#ifdef G5_READBACK
    scored.resize(stats.hit);
    if (stats.hit)
      check(cudaMemcpyAsync(scored.data(),d.hits,stats.hit*sizeof(Contribution),cudaMemcpyDeviceToHost,stream));
#endif
    const Packet* packed=trace.step;
#ifdef G5_EMPTY
#ifdef G5_DUAL
    counts=portions[0];
    counts.omitted=portions[1].omitted+portions[2].omitted;
    require(counts.saved==portions[1].saved+portions[2].saved,"shared callback partition");
#endif
    require(counts.saved+counts.omitted==trace.steps,"callback partition");
    packed=selected;
    trace.steps=counts.saved;
#endif
    steps.resize(trace.steps);
    births.resize(trace.children);
    check(cudaMemcpyAsync(steps.data(),packed,steps.size()*sizeof(Packet),cudaMemcpyDeviceToHost,stream));
    if (trace.children)
      check(cudaMemcpyAsync(births.data(),trace.birth,births.size()*sizeof(Birth),cudaMemcpyDeviceToHost,stream));
    finishTransfer();
    float kernel;
    check(cudaEventElapsedTime(&kernel,a,b));
    check(cudaEventDestroy(a)); check(cudaEventDestroy(b));
    double local;
    std::memcpy(&local,&stats.maxError,sizeof local);
    reply={steps.data(),births.data(),trace.steps,trace.children,n+trace.children,stats.iteration,
           stats.hit,stats.peak,n*sizeof(Particle),steps.size()*sizeof(Packet)+births.size()*sizeof(Birth),
           kernel,ms(begin),local};
#ifdef G5_INDEX
#ifdef G5_EMPTY
    reply.compact=counts;
#endif
    reply.heads=heads.data();
    reply.roots=n;
#ifdef G5_AUDIT
    reply.population=population.data();
    reply.memory=memory;
#ifdef G5_READBACK
    reply.scored=scored.data();
    reply.received+=scored.size()*sizeof(Contribution);
#endif
    reply.dropped=stats.dropped;
    reply.removed=stats.removed;
    reply.borrowed=stats.borrowed;
    reply.restToMatter=stats.returnedMass;
    reply.residual=residual;
    reply.received+=population.size()*sizeof(int);
#endif
    reply.received+=heads.size()*sizeof(int);
#endif
  }
};
#ifdef G5_LEASE
#include "lease.inc"
#else
thread_local Service service;
#endif
thread_local std::string message;
int initService(const char* base,const char* active) {
#ifdef G5_LEASE
  try {pool.open(base,active); return 0;}
#else
  try {service.open(base,active); return 0;}
#endif
  catch(const std::exception& e) {message=e.what(); return 1;}
}
int transport(const Particle* p,int n,Response* r) {
#ifdef G5_LEASE
  try {client.run(p,n,*r); return 0;}
#else
  try {service.run(p,n,*r); return 0;}
#endif
  catch(const std::exception& e) {message=e.what(); return 1;}
}
const char* why() {return message.c_str();}
}
}
extern "C" __attribute__((visibility("default"))) const odd::Native* g5_graph_api() {
  static const odd::Native api{odd::initService,odd::transport,odd::why};
  return &api;
}
