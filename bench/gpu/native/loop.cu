#include "output.cuh"
#ifdef G5_SWEEP
#include "equivalent.cuh"
#endif
#include <chrono>
#include <iomanip>
#include <cstring>
#include <unordered_set>

namespace odd {
using Clock=std::chrono::steady_clock;
double ms(Clock::time_point a) { return std::chrono::duration<double,std::milli>(Clock::now()-a).count(); }

Device allocateDevice(fs::path root,fs::path activation) {
  Device d{};
  d.db=init(root);
#ifdef G5_EDGE
  d.pending=allocate<Particle>(32768);
#endif
  std::ifstream file(root/"geo-63090933/geometry.bin",std::ios::binary);
  Header h=take<Header>(file,1)[0];
  auto nodes=take<Node>(file,h.nodes);
  std::map<int,std::string> materials;
  std::ifstream name(root/"geo-63090933/geometry.bin.materials");
  std::string label;
  int id,present,fluo,active;
  while (name>>id>>label) materials[id]=label;
  std::map<int,int> switches;
  std::ifstream atoms(activation);
  while (atoms>>id>>label>>present>>fluo>>active) {
    require(materials.at(id)==label,"atomic material mapping");
    switches[id]=present && fluo && active;
    std::cout<<"element_response "<<id<<" "<<label<<" "<<switches[id]<<std::endl;
  }
  require(switches.size()==materials.size(),"activation missing");
  std::vector<int> enabled;
  for (auto& n:nodes) enabled.push_back(switches.at(n.couple));
#ifdef G5_SORT
  std::set<int> slotsUsed;
  for (const auto& row:materials) {
    int mc=row.first;
    int k=mc<2 ? mc : mc-9;
    require(k>=0 && k<8 && slotsUsed.insert(k).second,"grouping index collision");
  }
  for (const auto& row:nodes) require(materials.count(row.couple),"unmapped placement");
  for (auto& index:d.placement) index=allocate<int2>(slots);
  d.begin=allocate<int>(groups);
  d.ordered=allocate<int>(slots);
#endif
  d.active=upload(enabled);
  d.c=allocate<Counters>(1);
  d.flights={allocate<Stop>(slots),allocate<int>((bins+1)*slots),allocate<int>(bins+1),slots};
  for (auto& q:d.q) q={allocate<Start>(slots),allocate<Particle>(slots),allocate<int2>(slots)};
  d.perm=allocate<int>(slots); d.start=allocate<int>(groups);
  d.hits=allocate<Contribution>(maxHits);
  d.ends=allocate<End>(maxEnds);
#ifdef G5_LINEAGE
  d.born=allocate<Origin>(maxEnds);
#endif
  d.back=allocate<ReturnState>(maxReturns);
  return d;
}

std::vector<Particle> bank(fs::path source,int rank) {
  std::ifstream file(source,std::ios::binary);
#ifdef G5_DISTINCT
  auto header=take<std::int64_t>(file,130);
  require(header[0]==128 && header[1]==0 && header.back()==5181324,"larger bank size");
  require(rank>=0 && rank<16 && std::is_sorted(header.begin()+1,header.end()),"bank order");
  int first=8*rank,last=first+8;
#else
  auto header=take<std::int64_t>(file,18);
  require(header[0]==16 && header[1]==0 && header.back()==576530,"bank size");
#ifdef G5_WIDE
  int first=0, last=16;
#else
  int first=4*rank, last=first+4;
#endif
#endif
  int begin=header[1+first],end=header[1+last];
  file.seekg(header.size()*8+sizeof(Bank)*begin);
  auto raw=take<Bank>(file,end-begin);
  std::vector<Particle> staged;
  for (auto& b:raw) {
    require(b.event>=first && b.event<last && b.energy>0,"event or energy");
    Particle p{};
    p.id={unsigned(b.event),unsigned(b.track),unsigned(b.parent),unsigned(b.track),b.pdg,b.type*1000+b.subtype};
    p.position=b.pos;
    double r=std::sqrt(double(b.x)*b.x+double(b.y)*b.y+double(b.z)*b.z);
    require(std::abs(r-1)<1.e-6 && isfinite(b.time+dot(b.pos,b.pos)),"invalid bank");
    p.direction={b.x/r,b.y/r,b.z/r};
    p.timeNs=b.time; p.kineticMeV=b.energy; p.weight=b.weight;
    p.placement=askHost; p.boundary=(b.flag&3)==1;
    p.rangeFactor=0.04;
    p.firstScatter=true;
    for (auto& t:p.depth) t=-1;
    for (auto& c:p.cache) c={farAway,0.,-1};
    staged.push_back(p);
  }
#ifdef G5_LARGE
  auto count=staged.size();
  staged.reserve(4*count);
  for (unsigned replica=1;replica<4;++replica) for (std::size_t i=0;i<count;++i) {
    auto p=staged[i];
    p.id.event+=16*replica;
    staged.push_back(p);
  }
#endif
  return staged;
}
#if defined(G5_WIDE_GROUPS) || defined(G5_FILE_STREAM) || defined(G5_REFILL_SCALE)
std::atomic<U64> pinnedBytes{0},peakPinnedBytes{0};
#endif
template<class T> struct Pinned {
  T* ptr;
  std::size_t size;
  explicit Pinned(std::size_t n):size(n) {
#if defined(G5_WIDE_GROUPS) || defined(G5_FILE_STREAM) || defined(G5_REFILL_SCALE)
    auto current=pinnedBytes.fetch_add(n*sizeof(T))+n*sizeof(T);
    require(current<=180000000000ull,"pinned storage limit");
    auto peak=peakPinnedBytes.load();
    while (peak<current && !peakPinnedBytes.compare_exchange_weak(peak,current)) {}
#endif
    check(cudaMallocHost(&ptr,n*sizeof(T)));
  }
  ~Pinned() {
    cudaFreeHost(ptr);
#if defined(G5_WIDE_GROUPS) || defined(G5_FILE_STREAM) || defined(G5_REFILL_SCALE)
    pinnedBytes.fetch_sub(size*sizeof(T));
#endif
  }
  void pull(const T* src,int count,cudaStream_t stream) {
    require(count>=0 && count<=size,"capacity");
    if (count) check(cudaMemcpyAsync(ptr,src,count*sizeof(T),cudaMemcpyDeviceToHost,stream));
  }
};
struct ClockSet {
  cudaEvent_t e[5];
  ClockSet() { for (auto& v:e) check(cudaEventCreate(&v)); }
  void mark(int k,cudaStream_t s) { check(cudaEventRecord(e[k],s)); }
  float between(int a,int b) {
    float result;
    check(cudaEventElapsedTime(&result,e[a],e[b]));
    return result;
  }
};

#ifndef G5_GRAPH
void run(fs::path root,fs::path input,fs::path activation,int rank) {
  auto states=bank(input,rank);
  int n=states.size();
  auto d=allocateDevice(root,activation);
  Output output;
  output.init();
  auto* start=allocate<Particle>(n);
  cudaStream_t stream;
  check(cudaStreamCreateWithFlags(&stream,cudaStreamNonBlocking));
#ifdef G5_SWEEP
  Baseline control;
  control.init();
#if defined(G5_LARGE) || defined(G5_REUSE)
  constexpr int modes=4;
#elif defined(G5_STAGE)
  constexpr int modes=4;
  auto* crossing=allocate<Crossing>(slots);
#elif defined(G5_SORT)
  constexpr int modes=5;
#elif defined(G5_BUFFER)
  constexpr int modes=6;
#elif defined(G5_REGROUP)
  constexpr int modes=5;
#elif defined(G5_WIDE) || defined(G5_EDGE)
  constexpr int modes=4;
#else
  constexpr int modes=3;
#endif
#else
  constexpr int modes=1;
#endif
  Pinned<Particle> incoming(n);
  std::copy(states.begin(),states.end(),incoming.ptr);
  Pinned<Counters> count(1);
  Pinned<Contribution> scored(maxHits);
  Pinned<Cell> cell(maxHits);
  Pinned<End> ended(maxEnds);
  Pinned<ReturnState> transfers(maxReturns);
  std::size_t available,total;
  check(cudaMemGetInfo(&available,&total));
  std::cout<<"rank "<<rank<<" raw_inputs "<<n<<" device_bytes "<<total-available<<std::endl;
  require(total-available<32000000000ull,"memory limit");
  ClockSet clock;
  double source=0;
  for (auto& p:states) source+=p.kineticMeV+rest(p.id.pdg);
  std::cout<<std::setprecision(13);
#ifdef G5_RESUME
  d.paused=allocate<Stop>(32768);
  auto* partial=allocate<Energy>(tallySize);
#endif
  for (int pass=0;pass<modes;++pass) {
#ifdef G5_RESUME
  d.mode=8;
#ifdef G5_BUFFER
  d.depth=1;
  d.resume=true;
  d.partial=partial;
  d.leaf=2;
  d.split=false;
#ifdef G5_LARGE
  d.threshold=(pass&1) ? 524288 : 131072;
  d.block=pass<2 ? 128 : 32;
  d.tail=4;
#elif defined(G5_REUSE)
  d.db.optical=pass;
  d.threshold=131072;
  d.tail=4;
#elif defined(G5_STAGE)
#ifdef G5_APPEND
  d.planes=true;
  d.boundaries=crossing;
  d.append=pass>0;
  d.threshold=pass<2 ? 131072 : pass==2 ? 262144 : 524288;
#else
  d.planes=pass&1;
  d.boundaries=pass>=2 ? crossing : nullptr;
  d.threshold=131072;
#endif
  d.tail=4;
#elif defined(G5_SORT)
  d.order=pass;
  d.threshold=0;
  d.tail=4;
#else
  constexpr int sizes[]={0,8192,32768,131072,32768,32768};
  d.threshold=sizes[pass];
  d.tail=pass==4 ? 16 : pass==5 ? 64 : 4;
#endif
#elif defined(G5_REGROUP)
  d.depth=pass==2 || pass==4 ? 2 : pass==3 ? 1 : 4;
  d.resume=true;
  d.partial=partial;
  d.leaf=pass ? 2 : 0;
  d.split=pass==4;
#else
  d.depth=pass==3 ? 16 : 4;
  d.resume=pass>0;
  d.partial=pass>=2 ? partial : nullptr;
#endif
  d.search=2;
#elif defined(G5_EDGE)
  d.mode=pass ? 5+pass : 2;
  d.search=pass ? 2 : 0;
#elif defined(G5_WIDE)
  d.mode=2+pass;
#else
  d.mode=pass;
#endif
  auto exec=graph(d,stream);
  std::cout<<"schedule "<<pass<<std::endl;
  U64 hash=0;
  for (int rep=-1;rep<5;++rep) {
#ifdef G5_EDGE
    if (d.search==2 && rep==0) {
      check(cudaGraphExecDestroy(exec));
      d.search=1;
#ifdef G5_REGROUP
      if (d.leaf) d.leaf=1;
#endif
      exec=graph(d,stream);
    }
#endif
    auto begin=Clock::now();
    clock.mark(0,stream);
    check(cudaMemsetAsync(d.c,0,sizeof(Counters),stream));
    check(cudaMemcpyAsync(start,incoming.ptr,n*sizeof(Particle),cudaMemcpyHostToDevice,stream));
    clock.mark(1,stream);
#ifdef G5_RESUME
    if (d.partial) check(cudaMemsetAsync(d.partial,0,tallySize*sizeof(Energy),stream));
#endif
    seed<<<(n+127)/128,128,0,stream>>>(d,start,n);
    check(cudaGraphLaunch(exec,stream));
#ifdef G5_RESUME
    if (d.partial) reduceEnergy<<<tallySize/128,128,0,stream>>>(d);
#endif
    clock.mark(2,stream);
    count.pull(d.c,1,stream);
    check(cudaStreamSynchronize(stream));
    auto& c=*count.ptr;
    std::cout<<"drain "<<rep<<" waves "<<c.iteration<<" small "<<c.small<<" peak "<<c.peak<<" failures "<<c.failed
             <<" hits "<<c.hit<<" ends "<<c.end<<" back "<<c.back<<std::endl;
    require(!c.failed && c.end+c.back-c.vacancies==n+c.children,"track closure");
    output.sort(d,c.hit,stream);
    clock.mark(3,stream);
    count.pull(d.c,1,stream);
    check(cudaStreamSynchronize(stream));
    require(!c.failed,"score failure");
    scored.pull(output.rows,c.hit,stream); ended.pull(d.ends,c.end,stream);
    transfers.pull(d.back,c.back,stream); cell.pull(output.table,c.cell,stream);
    clock.mark(4,stream);
    check(cudaStreamSynchronize(stream));
    double elapsed=ms(begin);
#ifdef G5_LARGE
    if (rep>=0) require(elapsed<10000.,"batch latency");
#endif
    double diff=source+c.borrowed-c.returnedMass-c.deposit-c.removed-c.lateEnergy-c.backEnergy;
    double local=0;
    std::memcpy(&local,&c.maxError,sizeof local);
    std::size_t bytes=c.hit*sizeof(Contribution)+c.end*sizeof(End)+c.back*sizeof(ReturnState)+c.cell*sizeof(Cell);
    std::cout<<"work "<<rep<<" charged "<<c.charged<<" photon "<<c.photon<<" planes "<<c.planes
             <<" children "<<c.children<<" drop "<<c.dropped<<" late "<<c.late<<" escaped "<<c.escaped
             <<" recoils "<<c.recoil<<" nuclear "<<c.nuclear<<" vacancies "<<c.vacancies<<" fallback "<<c.returned<<" cells "<<c.cell
             <<" initial "<<source<<" deposit "<<c.deposit<<" back_energy "<<c.backEnergy<<" removed "<<c.removed
             <<" late_energy "<<c.lateEnergy<<" residual "<<diff<<" local "<<local<<std::endl;
    require(std::abs(diff)<1.e-8*source,"energy not closed");
#ifdef G5_SWEEP
    if (rep<0 || rep==4) control.test(pass==0 && rep<0,d,c,output);
#endif
    // Timing ends before host-side validation. Each track has one
    // disposition, vacancies are requests attached to an existing end.
    if (rep==-1) {
      std::array<std::unordered_set<U64>,64> ids;
#ifdef G5_LARGE
      for (auto& set:ids) set.reserve(700000);
#endif
      for (int k=0;k<c.end;++k) {
        auto& id=ended.ptr[k].id;
        require(ids.at(id.event).insert(id.track).second,"duplicate terminal identity");
      }
      for (int k=0;k<c.back;++k) {
        auto& r=transfers.ptr[k];
        if (r.reason==Transfer::vacancy) continue;
        auto& id=r.particle.id;
        require(ids.at(id.event).insert(id.track).second,"duplicate hand-back identity");
      }
      for (auto& p:states) require(ids.at(p.id.event).count(p.id.track),"missing root");
      for (int k=0;k<c.end;++k) {
        auto& id=ended.ptr[k].id;
        if (id.track!=id.root) require(ids.at(id.event).count(id.parent),"missing parent");
      }
      for (int k=0;k<c.hit;++k) {
        auto& hit=scored.ptr[k];
        require(ids.at(hit.particle.event).count(hit.particle.track),"missing hit owner");
      }
      long rows=0;
      for (int k=0;k<c.cell;++k) {
        auto& b=cell.ptr[k]; rows+=b.count;
        require(b.first+b.count<=c.hit && sumCell(scored.ptr,b.first,b.first+b.count).energyGeV==b.energyGeV,"cell total");
      }
      require(rows==c.hit,"missing hit span");
    }
    U64 current=0;
    for (int k=0;k<c.hit;++k) {
      auto& h=scored.ptr[k];
      std::uint32_t bits;
      std::memcpy(&bits,&h.depositGeV,sizeof(bits));
      current=(current^h.cell^h.particle.track^h.step^bits)*1099511628211ull;
    }
    if (rep<0) hash=current;
    require(hash==current,"repeat changed hits");
    std::cout<<"time "<<rep<<" upload "<<clock.between(0,1)<<" transport "<<clock.between(1,2)
             <<" score "<<clock.between(2,3)<<" download "<<clock.between(3,4)<<" wall "<<elapsed
             <<" bytes "<<bytes<<" hash "<<hash<<std::endl;
  }
  check(cudaGraphExecDestroy(exec));
  }
}
#endif
}
#ifndef G5_GRAPH
int main(int argc,char** argv) {
  require(argc==5,"loop ASTRA ROOTS ATOMS RANK");
  odd::run(argv[1],argv[2],argv[3],std::stoi(argv[4]));
  return 0;
}
#endif
