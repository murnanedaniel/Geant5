// Only change edges. The same kernels and graph arguments are used
// for every schedule. A carry leaves the active photon count at zero.
// Otherwise the inputs and secondaries occupy different photon banks.
inline void branchFlight(cudaGraph_t body,bool full) {
  constexpr int count=7+bins;
  cudaGraphNode_t path[count]{};
  size_t n=1;
  check(cudaGraphGetRootNodes(body,path,&n));
  require(n==1,"nonlinear control graph");
  for (int j=0;j<count;++j) {
    n=1;
    cudaGraphNode_t next{};
    check(cudaGraphNodeGetDependentNodes(path[j],&next,&n));
    require(n==size_t(j+1<count),"unexpected launch chain");
    if (n) path[j+1]=next;
  }
  auto verify=[&](int j,auto kernel) {
    cudaKernelNodeParams p{};
    check(cudaGraphKernelNodeGetParams(path[j],&p));
    require(p.func==reinterpret_cast<void*>(kernel),"graph function order");
  };
  verify(0,beginWave);
  verify(1,scatter);
  verify(2,boundaries);
  verify(3,charges<-1>);
  verify(4,rays<false>);
  verify(5,rays<true>);
  verify(6,collide<0>);
  verify(count-1,nextWave);
  // The charged path must finish before the first collision or,
  // with separate tally storage, before advancing to the next wave.
  check(cudaGraphRemoveDependencies(body,path+3,path+4,1));
  check(cudaGraphAddDependencies(body,path,path+4,1));
  check(cudaGraphAddDependencies(body,path+3,path+(full ? count-1 : 6),1));
}
