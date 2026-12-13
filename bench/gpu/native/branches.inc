// Only change edges. The same kernels and graph arguments are used
// for every schedule. A carry leaves the active photon count at zero.
// Otherwise the inputs and secondaries occupy different photon banks.
inline void branchFlight(cudaGraph_t body,bool full,bool fused,bool split=false,bool sparse=false) {
  // With tiled storage, navigation writes the permutation itself.
  const int firstCharge=fused ? 2 : 3;
  const int charge=firstCharge+int(split);
  const int count=charge+4+(sparse ? 5 : bins);
  cudaGraphNode_t path[8+bins]{};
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
  if (!fused) verify(1,scatter);
  verify(firstCharge-1,boundaries);
  if (split) verify(firstCharge,charges<-2>);
  verify(charge,charges<-1>);
  verify(charge+1,rays<false>);
  verify(charge+2,rays<true>);
#ifdef G5_SPARSE_PHOTONS
  if (sparse) {
    verify(charge+3,sparsePhotons);
    verify(charge+4,collide<1>);
    verify(charge+5,collide<2>);
    verify(charge+6,collide<3>);
    verify(charge+7,collide<4>);
    std::printf("sparse_photons checked=10 grids=5\n");
  } else
#endif
  verify(charge+3,collide<0>);
  verify(count-1,nextWave);
  // The charged path must finish before the first collision or,
  // with separate tally storage, before advancing to the next wave.
  check(cudaGraphRemoveDependencies(body,path+charge,path+charge+1,1));
  check(cudaGraphAddDependencies(body,path,path+charge+1,1));
  check(cudaGraphAddDependencies(body,path+charge,path+(full ? count-1 : charge+3),1));
}
