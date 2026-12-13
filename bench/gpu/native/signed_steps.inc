namespace signedsteps {
struct Prepared {
  const Crossing* crossing;
  __device__ Crossing next(int,Vec,Vec) const { return *crossing; }
};

// The generic kernel handles every sparse queue, where several steps
// per thread may require navigation again. Here each entry has exactly
// one owner and one step. All moving tracks have a prepared crossing.
template<int Pdg> __global__ void low(Device d) {
  constexpr bool electron=Pdg==11;
  int j=d.c->iteration&1;
  if (d.c->failed || d.c->n[j].charged<8192) return;
  int first=electron ? 0 : d.start[256];
  int last=d.start[electron ? 256 : 512];
  for (int i=first+blockIdx.x*blockDim.x+threadIdx.x;i<last;i+=blockDim.x*gridDim.x) {
    int slot=d.perm[i];
    auto start=d.q[j].read(slot);
    auto& p=start.particle;
    if (p.id.pdg!=Pdg || !(p.kineticMeV<100.) || (electron && p.atRest)) {
      fail(d.c,1048576);
      return;
    }
    // The predicates above must hold before specializing these inputs.
    p.id.pdg=Pdg;
    if constexpr (electron) p.atRest=false;
    g5c::Rng rng{unsigned(p.id.event),unsigned(p.id.track),unsigned(p.nextRandomBlock),
                 unsigned(p.step)^unsigned(p.id.track>>32),4,{},0};
    G4HepEmRandomEngine engine(&rng);
    auto r=stepWith<-2>(d.db.model,p,engine,Prepared{d.boundaries+slot});
    r.draws=rng.draws;
    r.next.nextRandomBlock=rng.c0;
    unsigned zeros=r.geometric==0 && !p.atRest ? start.zero+1 : 0;
    close(d,p,r,zeros,p.position,p.placement,r.path);
  }
}

void install(cudaGraph_t body,Device d) {
  require(d.q[0].tile.base && d.q[1].tile.base && d.boundaries && d.append &&
          !d.split && d.depth==1 && d.partial,"signed charged queue settings");
  cudaGraphNode_t nav=nullptr,general=nullptr;
  size_t count=0;
  check(cudaGraphGetNodes(body,nullptr,&count));
  std::vector<cudaGraphNode_t> nodes(count);
  check(cudaGraphGetNodes(body,nodes.data(),&count));
  cudaKernelNodeParams old{};
  for (auto n:nodes) {
    cudaKernelNodeParams p{};
    check(cudaGraphKernelNodeGetParams(n,&p));
    if (p.func==reinterpret_cast<void*>(boundaries)) {
      require(!nav,"duplicate navigation");
      nav=n;
    }
    if (p.func==reinterpret_cast<void*>(charges<-1>)) {
      require(!general,"duplicate charged kernel");
      general=n;
      old=p;
    }
  }
  require(nav && general && old.blockDim.x==128 && old.gridDim.x==768,"charged launch dimensions");
  size_t n=1;
  cudaGraphNode_t edge=nullptr;
  check(cudaGraphNodeGetDependentNodes(nav,&edge,&n));
  require(n==1 && edge==general,"unexpected navigation dependency");
  // Each member of the serial chain may use the entire charged tally
  // region. None may enter the concurrent photon region above it.
  d.split=true;
  void* args[]={&d};
  old.kernelParams=args;
  old.extra=nullptr;
  check(cudaGraphKernelNodeSetParams(general,&old));
  check(cudaGraphRemoveDependencies(body,&nav,&general,1));
  cudaGraphNode_t prev=nav;
  for (int pdg:{11,-11}) {
    cudaKernelNodeParams p{};
    p.blockDim=dim3(128);
    p.gridDim=dim3(pdg==11 ? 768 : 384);
    p.func=pdg==11 ? reinterpret_cast<void*>(low<11>) : reinterpret_cast<void*>(low<-11>);
    p.kernelParams=args;
    cudaGraphNode_t node;
    check(cudaGraphAddKernelNode(&node,body,&prev,1,&p));
    if (std::getenv("G5_PERSIST_NODES")) {
      cudaKernelNodeAttrValue policy{},actual{};
      check(cudaGraphKernelNodeGetAttribute(general,cudaKernelNodeAttributeAccessPolicyWindow,&policy));
      check(cudaGraphKernelNodeSetAttribute(node,cudaKernelNodeAttributeAccessPolicyWindow,&policy));
      check(cudaGraphKernelNodeGetAttribute(node,cudaKernelNodeAttributeAccessPolicyWindow,&actual));
      const auto& window=actual.accessPolicyWindow;
      require(window.base_ptr==d.db.nav.geo.nodes && window.num_bytes==d.db.nodeBytes &&
              window.hitProp==cudaAccessPropertyPersisting && window.hitRatio==1.f,
              "signed charge geometry cache");
    }
    cudaKernelNodeParams read{};
    check(cudaGraphKernelNodeGetParams(node,&read));
    require(read.func==p.func && read.blockDim.x==128 && read.gridDim.x==p.gridDim.x,
            "signed node replacement");
    cudaFuncAttributes attr{};
    if (pdg==11) check(cudaFuncGetAttributes(&attr,low<11>));
    else check(cudaFuncGetAttributes(&attr,low<-11>));
    std::printf("signed_step pdg=%d registers=%d local=%zu\n",pdg,attr.numRegs,attr.localSizeBytes);
    prev=node;
  }
  check(cudaGraphAddDependencies(body,&prev,&general,1));
}
} // namespace signedsteps
