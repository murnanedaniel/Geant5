// Included in namespace odd, after the original transport kernels. In a
// dense wave each source slot is immutable until all emissions are done.
// The queued step owns no output, child or tally until close() runs once.
namespace bremwave {
#ifdef G5_BREM_REPLAY
constexpr int capacity=slots;
constexpr int minimum=8192;
struct Saved { int input; };
#else
constexpr int capacity=1<<19;
constexpr int minimum=8192;
struct Saved {
  Particle next;
  g5c::Rng stream;
  alignas(G4HepEmRandomEngine) unsigned char engine[sizeof(G4HepEmRandomEngine)];
  double path,geometric,deposit;
  int input;
  bool late;
};
static_assert(std::is_trivially_copyable_v<G4HepEmRandomEngine>);
static_assert(std::is_trivially_copyable_v<Saved> && sizeof(Saved)<=400);
#endif
struct Work {
  Saved* rows;
  int* audit;
};
std::array<Work,4> work{};
std::array<std::array<U64,10>,4> expected{};

struct Prepared {
  const Crossing* entry;
  __device__ Crossing next(int,Vec,Vec) const { return *entry; }
};

__global__ void advance(Device d,Work w) {
  int j=d.c->iteration&1;
  int n=d.c->n[j].charged;
  if (d.c->failed || n<minimum) return;
  for (int i=blockIdx.x*blockDim.x+threadIdx.x;i<n;i+=blockDim.x*gridDim.x) {
    const int input=d.perm[i];
    if (unsigned(input)>=unsigned(n)) { fail(d.c,1<<30); return; }
    auto a=d.q[j].read(input);
    auto& p=a.particle;
    g5c::Rng rng{unsigned(p.id.event),unsigned(p.id.track),unsigned(p.nextRandomBlock),
                 unsigned(p.step)^unsigned(p.id.track>>32),4,{},0};
    G4HepEmRandomEngine random(&rng);
    auto r=stepWith<-1,Prepared,true>(d.db.model,p,random,Prepared{d.boundaries+input});
    if (r.process==exact::queuedBrem) {
      // A bremsstrahlung winner cannot have crossed, emitted a child,
      // dropped energy to a cut or transferred the parent to the host.
      if (p.atRest || r.count || r.terminated || r.transfer!=Transfer::none ||
          r.dropped!=0. || r.restFromMatter!=0. || r.restToMatter!=0. ||
          r.next.placement!=p.placement || r.next.atRest || r.next.boundary ||
          r.next.depth[1]!=-1. || !(r.next.kineticMeV>0.)) {
        fail(d.c,1<<30);
        return;
      }
      const int k=reserve(&d.c->radiating);
      if (k>=capacity) { fail(d.c,1<<30); return; }
#ifdef G5_BREM_REPLAY
      // No transport or scoring state has been committed. Rerun the
      // accepted slot with the complete sampler in its own launch.
      w.rows[k].input=input;
#else
      auto& q=w.rows[k];
      q.next=r.next;
      q.stream=rng;
      // Preserve the cached Gaussian and the unused Philox words.
      // Never let a second kernel dereference a producer's stack.
      random.SetObject(nullptr);
      memcpy(q.engine,&random,sizeof(random));
      q.path=r.path;
      q.geometric=r.geometric;
      q.deposit=r.deposit;
      q.input=input;
      q.late=r.late;
#endif
    } else {
      r.draws=rng.draws;
      r.next.nextRandomBlock=rng.c0;
      const auto zeros=r.geometric==0 && !p.atRest ? a.zero+1 : 0;
      close(d,p,r,zeros,p.position,p.placement,r.path);
    }
  }
}

// A clean replay starts from the entry, recalculates the geometry and
// traverses the ordinary whole-step path, including veto and production
// cut. It has no side effect on the queued draw stream or event totals.
__device__ __noinline__ Outcome endpoint(Device& d,const Particle& p,int input) {
  return transportCharge<-1>(d.db,p,d.leaf,&d.c->failed,d.planes,d.boundaries+input);
}

__device__ __noinline__ void checkEmission(Device& d,const Particle& p,const Outcome& r) {
  auto ref=transportCharge<-1>(d.db,p,2,&d.c->failed,d.planes,nullptr);
  if (!cost::same(ref,r) || ref.next.source!=r.next.source) {
    if (!(atomicOr(&d.c->failed,1<<30)&(1<<30)))
      printf("brems_mismatch event=%llu track=%llu step=%llu process=%d/%d draws=%d/%d energy=%a/%a\n",
             U64(p.id.event),U64(p.id.track),U64(p.step),ref.process,r.process,
             ref.draws,r.draws,ref.next.kineticMeV,r.next.kineticMeV);
    return;
  }
  atomicAdd(&d.c->checkedBrem,1ull);
}

__global__ void emit(Device d,Work w) {
  const int j=d.c->iteration&1;
  const int n=d.c->radiating;
  if (d.c->failed || !n) return;
  if (n<0 || n>capacity || n>d.c->n[j].charged) { fail(d.c,1<<30); return; }
  if (!blockIdx.x && !threadIdx.x) d.c->queuedBrem+=n;
  const int inspect=*w.audit;
  for (int k=blockIdx.x*blockDim.x+threadIdx.x;k<n;k+=blockDim.x*gridDim.x) {
    const auto& q=w.rows[k];
    if (unsigned(q.input)>=unsigned(d.c->n[j].charged)) { fail(d.c,1<<30); return; }
    auto a=d.q[j].read(q.input);
    auto& p=a.particle;
#ifdef G5_BREM_REPLAY
    auto r=endpoint(d,p,q.input);
    if (r.process!=1 || r.count!=1 || r.children[0].pdg!=22) {
      fail(d.c,1<<30);
      return;
    }
#else
    Outcome r{};
    auto& to=r.next;
    to=q.next;
    if (to.id.event!=p.id.event || to.id.track!=p.id.track ||
        to.step!=p.step+1 || to.source!=p.source || to.placement!=p.placement) {
      fail(d.c,1<<30);
      return;
    }
    auto rng=q.stream;
    G4HepEmRandomEngine random(nullptr);
    memcpy(&random,q.engine,sizeof(random));
    random.SetObject(&rng);
    auto& model=d.db.model;
    const auto& node=model.geometry.nodes[p.placement];
    LocalMaterial material{model.geometry,p.placement,model.coupleToTable[node.couple],
                           node.plate>=0,true,model.loss,to.cache,p.id.pdg<0};
    const int mc=model.charged.mapping[material.couple];
    exact::Input s{};
    s.pdg=p.id.pdg;
    exact::Result result{};
    result.process=1;
    result.energy=to.kineticMeV;
    result.dir=to.direction;
    result.pos=to.position;
    result.time=to.timeNs;
    result.volume=to.placement;
    exact::collide<LocalMaterial,false,true>(model.charged,s,material,mc,nullptr,
                                            result,random,nullptr);
    if (result.fail || result.n!=1 || result.child[0].pdg!=22 || result.process!=1) {
      fail(d.c,1<<30);
      return;
    }
    if (result.energy<=0.) {
      // Preserve all stop, late-window and at-rest transitions at this
      // endpoint by using the full original step on the original input.
      r=endpoint(d,p,q.input);
      if (r.process!=1 || r.count!=1) { fail(d.c,1<<30); return; }
    } else {
      to.kineticMeV=result.energy;
      to.direction=result.dir;
      to.nextRandomBlock=rng.c0;
      const auto& child=result.child[0];
      r.children[0]={child.dir,child.polarization,child.energy,child.pdg,2003};
      r.count=1;
      r.process=1;
      r.draws=rng.draws;
      r.deposit=q.deposit;
      r.geometric=q.geometric;
      r.path=q.path;
      r.late=q.late;
    }
#endif
    if (inspect) checkEmission(d,p,r);
    const auto zeros=r.geometric==0 ? a.zero+1 : 0;
    close(d,p,r,zeros,p.position,p.placement,r.path);
  }
}

// Insert a serial chain after navigation, on the charged side of the
// existing fork. All three kernels reuse the charged partial-sum slots
// in sequence. The concurrent photon kernels retain their own slots.
void install(cudaGraph_t graph,Device d) {
  require(!d.split && d.append && d.partial && d.boundaries && d.planes &&
          d.depth==1 && d.q[0].tile.base && d.q[1].tile.base,"brems queue layout");
  int rank;
  check(cudaGetDevice(&rank));
  auto& w=work.at(rank);
  if (!w.rows) {
    w={allocate<Saved>(capacity),allocate<int>(1)};
    check(cudaMemset(w.audit,0,sizeof(int)));
  }
  size_t n=0;
  check(cudaGraphGetNodes(graph,nullptr,&n));
  std::vector<cudaGraphNode_t> nodes(n);
  check(cudaGraphGetNodes(graph,nodes.data(),&n));
  cudaGraphNode_t nav=nullptr,rest=nullptr;
  cudaKernelNodeParams original{};
  for (auto node:nodes) {
    cudaKernelNodeParams p{};
    check(cudaGraphKernelNodeGetParams(node,&p));
    if (p.func==reinterpret_cast<void*>(boundaries)) {
      require(!nav,"duplicate navigator");
      nav=node;
    }
    if (p.func==reinterpret_cast<void*>(charges<-1>)) {
      require(!rest,"duplicate charged kernel");
      original=p;
      rest=node;
    }
  }
  require(nav && rest && original.gridDim.x==768 && original.blockDim.x==128,"brems graph");
  size_t count=1;
  cudaGraphNode_t next=nullptr;
  check(cudaGraphNodeGetDependentNodes(nav,&next,&count));
  require(count==1 && next==rest,"brems dependency");
  d.bremRemainder=true;
  void* args[]={&d,&w};
  original.kernelParams=args;
  original.extra=nullptr;
  check(cudaGraphKernelNodeSetParams(rest,&original));
  check(cudaGraphRemoveDependencies(graph,&nav,&rest,1));
  cudaGraphNode_t prev=nav;
  for (int i=0;i<2;++i) {
    cudaGraphNode_t node;
    cudaKernelNodeParams p{};
    p.gridDim=dim3(i ? 384 : 768);
    p.blockDim=dim3(128);
    p.kernelParams=args;
    p.func=i ? reinterpret_cast<void*>(emit) : reinterpret_cast<void*>(advance);
    check(cudaGraphAddKernelNode(&node,graph,&prev,1,&p));
    cudaKernelNodeParams read{};
    check(cudaGraphKernelNodeGetParams(node,&read));
    require(read.func==p.func && read.blockDim.x==128 && read.gridDim.x==p.gridDim.x,
            "brems node readback");
    if (std::getenv("G5_PERSIST_NODES")) {
      cudaKernelNodeAttrValue policy{},got{};
      check(cudaGraphKernelNodeGetAttribute(rest,cudaKernelNodeAttributeAccessPolicyWindow,&policy));
      check(cudaGraphKernelNodeSetAttribute(node,cudaKernelNodeAttributeAccessPolicyWindow,&policy));
      check(cudaGraphKernelNodeGetAttribute(node,cudaKernelNodeAttributeAccessPolicyWindow,&got));
      const auto& window=got.accessPolicyWindow;
      require(window.base_ptr==d.db.nav.geo.nodes && window.num_bytes==d.db.nodeBytes &&
              window.hitProp==cudaAccessPropertyPersisting && window.hitRatio==1.f,"brems cache");
    }
    prev=node;
  }
  check(cudaGraphAddDependencies(graph,&prev,&rest,1));
  cudaFuncAttributes a{},b{};
  check(cudaFuncGetAttributes(&a,advance));
  check(cudaFuncGetAttributes(&b,emit));
#ifdef G5_BREM_REPLAY
  std::printf("brems_replay rank=%d slots=%d\n",rank,capacity);
#endif
  std::printf("brems_graph rank=%d bytes=%zu advance_regs=%d emit_regs=%d\n",
              rank,sizeof(Saved)*capacity,a.numRegs,b.numRegs);
}

void start(int rank) {
  auto& w=work.at(rank);
  require(w.rows && w.audit,"missing brems queue");
  int value=1;
  check(cudaMemcpy(w.audit,&value,sizeof(value),cudaMemcpyHostToDevice));
}
void finish(int rank,int part,const Counters& c) {
  require(c.queuedBrem>0 && c.queuedBrem==c.checkedBrem && c.queuedBrem<=c.charged,
          "incomplete brems replay");
  expected.at(rank).at(part)=c.queuedBrem;
  auto* flag=work.at(rank).audit;
  check(cudaMemset(flag,0,sizeof(int)));
  int value=-1;
  check(cudaMemcpy(&value,flag,sizeof(value),cudaMemcpyDeviceToHost));
  require(!value,"brems audit still active");
  std::printf("brems_verified rank=%d part=%d queued=%llu checked=%llu\n",
              rank,part,c.queuedBrem,c.checkedBrem);
}
} // namespace bremwave
