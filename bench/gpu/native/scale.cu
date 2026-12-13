// One host thread launches and times a fixed bank on either one or four devices.
#define G5_CLOCK
#define G5_APPEND
#define G5_REUSE
#define G5_STAGE
#define G5_BUFFER
#define G5_REGROUP
#define G5_RESUME
#define G5_WIDE
#define G5_EDGE
#define G5_SWEEP
#define main sweepDriver
#include "loop.cu"
#undef main
#include <memory>
namespace odd {
#ifdef G5_RAW
#include "raw.inc"
#endif
struct Runner {
  Device d;
  Output out;
  Baseline baseline;
  Pinned<Particle> input;
  Pinned<End> ends{maxEnds};
  Pinned<ReturnState> back{maxReturns};
  Pinned<Contribution> hits{maxHits};
  Pinned<Cell> cells{maxHits};
  Pinned<Counters> stats{1};
  Particle* start;
#ifdef G5_RAW
#ifdef G5_FILE_STREAM
  std::unique_ptr<Pinned<Bank>> raw[50];
#elif defined(G5_EXTENDED)
  std::unique_ptr<Pinned<Bank>> raw[10];
#elif defined(G5_FRESH_BANK)
  std::unique_ptr<Pinned<Bank>> raw[8];
#else
  std::unique_ptr<Pinned<Bank>> raw[2];
#endif
  Bank* staging;
  void setRaw(int group,const std::vector<Bank>& source) {
    require(groupsOfEight[group]->size==source.size(),"different input size");
    raw[group]=std::make_unique<Pinned<Bank>>(source.size());
    std::copy(source.begin(),source.end(),raw[group]->ptr);
  }
  void loadRaw(int group,bool verify) {
    check(cudaMemcpyAsync(staging,raw[group]->ptr,n*sizeof(Bank),cudaMemcpyHostToDevice,stream));
    Particle* original=nullptr;
    int* bad=nullptr;
    if (verify) {
      original=allocate<Particle>(n);
      bad=allocate<int>(1);
      check(cudaMemsetAsync(bad,0,sizeof(int),stream));
#ifdef G5_FILE_STREAM
      require(currentReference==group,"wrong root validation input");
      check(cudaMemcpyAsync(original,input.ptr,n*sizeof(Particle),cudaMemcpyHostToDevice,stream));
#else
      check(cudaMemcpyAsync(original,groupsOfEight[group]->ptr,n*sizeof(Particle),cudaMemcpyHostToDevice,stream));
#endif
    }
    unpack<<<(n+127)/128,128,0,stream>>>(staging,start,n,original,bad);
    if (verify) {
      int changed=0;
      check(cudaMemcpyAsync(&changed,bad,sizeof(int),cudaMemcpyDeviceToHost,stream));
      check(cudaStreamSynchronize(stream));
      check(cudaFree(original)); check(cudaFree(bad));
      std::cout<<"input_fields "<<rank<<" "<<group<<" "<<n<<" differences "<<changed<<std::endl;
      require(changed==0,"decoded root changed");
    }
  }
#endif
  cudaStream_t stream;
  cudaGraphExec_t exec[4];
  ClockSet clock;
  int rank,part,n;
#ifdef G5_FILE_STREAM
  static constexpr int partitions=50;
  int currentReference=-1;
  std::array<int,partitions> lengths{};
#elif defined(G5_WIDE_GROUPS)
  static constexpr int partitions=8;
#elif defined(G5_EXTENDED)
  static constexpr int partitions=10;
#elif defined(G5_STRONG)
  static constexpr int partitions=8;
#else
  static constexpr int partitions=4;
#endif
  double initial=0;
#ifdef G5_DISTINCT
  std::unique_ptr<Pinned<Particle>> groupsOfEight[partitions];
  double incident[partitions]{};
  void stage(int group,const std::vector<Particle>& p) {
    require(!p.empty() && p.size()<=input.size,"bank allocation");
#ifdef G5_FILE_STREAM
    auto& size=lengths.at(group);
    require(!size || size==int(p.size()),"unexpected file length");
    size=int(p.size());
    currentReference=group;
    std::copy(p.begin(),p.end(),input.ptr);
    incident[group]=0.;
#else
    auto& current=groupsOfEight[group];
    current=std::make_unique<Pinned<Particle>>(p.size());
    std::copy(p.begin(),p.end(),current->ptr);
#endif
    for (const auto& x:p) {
#ifdef G5_GROUPED
#ifdef G5_FILE_STREAM
      require(x.id.event<5120,"invalid production event");
#elif defined(G5_EXTENDED)
      require(x.id.event<1024,"invalid event");
#elif defined(G5_FRESH_BANK)
      require(x.id.event<512,"invalid event");
#else
      require(x.id.event<128,"invalid event");
#endif
#else
      require(x.id.event/8==unsigned(4*rank+group),"partition");
#endif
      incident[group]+=x.kineticMeV+rest(x.id.pdg);
    }
  }
#endif
  const Particle* prepareInput(int group) {
#ifdef G5_FILE_STREAM
    n=lengths.at(group);
    require(n>0 && size_t(n)<=input.size,"invalid production length");
    initial=incident[group];
    return input.ptr;
#elif defined(G5_DISTINCT)
    n=groupsOfEight[group]->size;
    initial=incident[group];
    return groupsOfEight[group]->ptr;
#else
    return input.ptr;
#endif
  }
  int eventBase(int group) const {
#ifdef G5_DISTINCT
    return 0;
#else
    return group*16;
#endif
  }
  std::array<Counters,partitions> ref{};
  std::array<U64,partitions> hash{};
  Runner(fs::path root,fs::path atoms,const std::vector<Particle>& p,int id)
    : input(p.size()),rank(id),n(p.size()) {
    check(cudaStreamCreateWithFlags(&stream,cudaStreamNonBlocking));
    d=allocateDevice(root,atoms);
    d.paused=allocate<Stop>(32768);
    d.partial=allocate<Energy>(tallySize);
    start=allocate<Particle>(n);
#ifdef G5_RAW
    staging=allocate<Bank>(n);
#endif
    out.init();
    baseline.init();
    d.mode=8;
    d.depth=d.tail=1;
    exec[0]=graph(d,stream);
#ifdef G5_TILE
    if (std::getenv("G5_TILED"))
      for (auto& q:d.q) {
#ifdef G5_COMBINED
        // The two graphs execute sequentially. Each seed overwrites
        // the active bank before it is read in the chosen layout.
        static_assert(sizeof(Start)==18*sizeof(uint4) && slots%32==0);
        q.tile.base=reinterpret_cast<uint4*>(q.charged);
#else
        q.tile.base=allocate<uint4>(18*slots);
#endif
      }
#endif
#ifdef G5_WIRE
    if (std::getenv("G5_ENCODE")) d.wire=allocateWire();
#endif
    d.tail=4;
#ifdef G5_DENSE
    d.dense=std::stoi(std::getenv("G5_DENSE_BLOCKS"));
    require(d.dense==0 || d.dense==2 || d.dense==3,"block setting");
#endif
#ifdef G5_OFFSET
    d.threshold=std::getenv("G5_QUEUE_LIMIT") ? std::stoi(std::getenv("G5_QUEUE_LIMIT")) : 524288;
    require(d.threshold==262144 || d.threshold==524288,"queue limit");
#else
    d.threshold=131072;
#endif
    d.append=true;
    d.resume=true;
    d.planes=true;
    d.boundaries=allocate<Crossing>(slots);
    d.db.optical=3;
    d.search=d.leaf=2;
#ifdef G5_QUERIES
    int variant=std::stoi(std::getenv("G5_QUERY_MODE"));
    require(variant>=0 && variant<4,"query mode");
    d.db.model.charged.placedRates=variant&1;
    d.db.model.loss.clearance=variant&2;
    d.db.model.loss.geometryErrors=&d.c->failed;
#endif
    exec[1]=graph(d,stream);
#ifdef G5_QUERIES
    d.db.model.loss.geometryErrors=nullptr;
#endif
    d.search=d.leaf=1;
    exec[2]=graph(d,stream);
    auto off=d;
    off.hits=nullptr;
    exec[3]=graph(off,stream);
    std::copy(p.begin(),p.end(),input.ptr);
    for (auto& a:p) initial+=a.kineticMeV+rest(a.id.pdg);
    std::size_t free,total;
    check(cudaMemGetInfo(&free,&total));
    std::cout<<"memory "<<rank<<" "<<total-free<<std::endl;
    require(total-free<deliveryMemory,"device memory");
  }
  void select() { check(cudaSetDevice(rank)); }
  void launch(int block,int mode) {
    select();
    part=block;
    // Use the same event keys on the sequential and parallel clocks.
#ifndef G5_OFFSET
    for (int k=0;k<n;++k) input.ptr[k].id.event=(input.ptr[k].id.event%16)+16*part;
#endif
    clock.mark(0,stream);
    check(cudaMemsetAsync(d.c,0,sizeof(Counters),stream));
    check(cudaMemsetAsync(d.partial,0,sizeof(Energy)*tallySize,stream));
    const auto* source=prepareInput(block);
#ifdef G5_RAW
    if (mode) loadRaw(block,mode==1);
    else
#endif
    check(cudaMemcpyAsync(start,source,n*sizeof(Particle),cudaMemcpyHostToDevice,stream));
    clock.mark(1,stream);
#ifdef G5_OFFSET
    auto active=d;
#ifdef G5_TILE
#ifdef G5_FILE_STREAM
    if (!mode) require(currentReference==block,"wrong expanded control");
#endif
    if (!mode) for (auto& q:active.q) q.tile.base=nullptr;
#endif
    seed<<<(n+127)/128,128,0,stream>>>(active,start,n,eventBase(part));
#else
    seed<<<(n+127)/128,128,0,stream>>>(d,start,n);
#endif
    check(cudaGraphLaunch(exec[mode],stream));
    reduceEnergy<<<tallySize/128,128,0,stream>>>(d);
    clock.mark(2,stream);
    stats.pull(d.c,1,stream);
  }
  void deliver() {
    select();
    check(cudaStreamSynchronize(stream));
    auto c=*stats.ptr;
    if (c.failed) throw std::runtime_error("queue check "+std::to_string(c.failed));
    require(c.end+c.back-c.vacancies==n+c.children,"track closure");
    out.sort(d,c.hit,stream);
    stats.pull(d.c,1,stream);
    clock.mark(3,stream);
    ends.pull(d.ends,c.end,stream);
    back.pull(d.back,c.back,stream);
    hits.pull(out.rows,c.hit,stream);
  }
  void finish() {
    select();
    check(cudaStreamSynchronize(stream));
    auto& c=*stats.ptr;
    require(!c.failed,"output check");
    cells.pull(out.table,c.cell,stream);
    clock.mark(4,stream);
    check(cudaStreamSynchronize(stream));
    require(fabs(initial+c.borrowed-c.returnedMass-c.deposit-c.removed-c.lateEnergy-c.backEnergy)<1.e-8*initial,"energy");
  }
  U64 digest() {
    U64 h=0;
    for (int i=0;i<stats.ptr->hit;++i) {
      auto& row=hits.ptr[i];
      unsigned bits;
      std::memcpy(&bits,&row.depositGeV,sizeof(bits));
      h=(h^row.cell^row.particle.track^row.step^bits)*1099511628211ull;
    }
    return h;
  }
  void verify(int block) {
    for (int m=0;m<4;++m) {
      launch(block,m);
      deliver();
      finish();
      const auto& c=*stats.ptr;
      if (m==3) baseline.ref.hit=baseline.ref.cell=0;
      baseline.test(m==0,d,c,out);
      if (m==0) {
        ref[block]=c;
        hash[block]=digest();
      } else if (m!=3) require(hash[block]==digest(),"hit fields");
      std::cout<<"verified "<<rank<<" "<<block<<" "<<m<<" "<<c.end<<" "<<c.back<<" "<<c.hit<<" "<<hash[block]<<std::endl;
    }
  }
  void report(std::ostream& csv,int width,int mode,int rep) {
    select();
    auto& c=*stats.ptr;
    auto& r=ref[part];
    require(c.end==r.end && c.back==r.back && c.charged==r.charged && c.photon==r.photon &&
            c.planes==r.planes && c.hit==(mode==2 ? r.hit : 0) && c.cell==(mode==2 ? r.cell : 0),"work");
    if (mode==2) require(digest()==hash[part],"repeat changed output");
    csv<<width<<','<<(mode==2)<<','<<rep<<','<<part<<','<<rank<<','<<c.charged<<','<<c.photon<<','<<c.planes
       <<','<<c.end<<','<<c.back<<','<<c.hit<<','<<c.cell<<','<<c.iteration<<','<<c.peak;
    for (int k=0;k<4;++k) csv<<','<<clock.between(k,k+1);
    csv<<'\n';
  }
};
void scale(fs::path root,fs::path input,fs::path atoms) {
  auto states=bank(input,0);
  std::unique_ptr<Runner> gpu[4];
  std::ofstream csv("partitions.csv"),node("clock.csv");
  csv<<"cards,hits,rep,part,rank,charged,photon,planes,ends,returns,contributions,cells,waves,peak,upload,compute,sort,download\n";
  node<<"cards,hits,rep,wall_ms,ms_per_event\n";
  for (int i=0;i<4;++i) {
    check(cudaSetDevice(i));
    gpu[i]=std::make_unique<Runner>(root,atoms,states,i);
    gpu[i]->verify(i);
    if (i>0) {
      gpu[0]->verify(i);
      require(gpu[0]->hash[i]==gpu[i]->hash[i],"cross-device digest");
    }
  }
  for (int width:{1,4}) for (int mode:{2,3}) for (int rep=-1;rep<5;++rep) {
    double elapsed=0;
    for (int first=0;first<4;first+=width) {
      auto before=Clock::now();
      for (int i=0;i<width;++i) gpu[i]->launch(first+i,mode);
      for (int i=0;i<width;++i) gpu[i]->deliver();
      for (int i=0;i<width;++i) gpu[i]->finish();
      double batch=ms(before);
      require(batch<10000,"batch latency");
      elapsed+=batch;
      for (int i=0;i<width;++i) gpu[i]->report(csv,width,mode,rep);
    }
    node<<std::setprecision(12)<<width<<','<<(mode==2)<<','<<rep<<','<<elapsed<<','<<elapsed/64<<std::endl;
    std::cout<<"clock "<<width<<" "<<mode<<" "<<rep<<" "<<elapsed/64<<std::endl;
  }
  csv.close(); node.close();
  require(bool(csv) && bool(node),"timing files");
  for (auto& ptr:gpu) { ptr->select(); ptr.reset(); }
}
}
#ifndef G5_PIPE
int main(int argc,char** argv) {
  require(argc==4,"scale ASTRA BANK ATOMS");
  odd::scale(argv[1],argv[2],argv[3]);
}
#endif
