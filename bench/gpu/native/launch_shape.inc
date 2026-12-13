// Reuse the exact captured kernel and arguments. The existing energy
// tally reserves 768 blocks for charged tracks and 512 for collisions.
// Keep those regions disjoint for every launch geometry.
inline void reshape(cudaGraph_t body,Device d,int program) {
  require(program>0 && program<1024 && d.append && d.partial && !d.split,"launch setting");
  int gpu=0;
  check(cudaGetDevice(&gpu));
  cudaDeviceProp prop{};
  check(cudaGetDeviceProperties(&prop,gpu));
  size_t size=0;
  check(cudaGraphGetNodes(body,nullptr,&size));
  std::vector<cudaGraphNode_t> nodes(size);
  check(cudaGraphGetNodes(body,nodes.data(),&size));
  int seen=0;
  for (auto node:nodes) {
    cudaKernelNodeParams p{};
    check(cudaGraphKernelNodeGetParams(node,&p));
    int code=0,cap=768*128,which=-1;
    if (p.func==reinterpret_cast<void*>(charges<-1>)) {
      code=program&7;
      which=0;
    } else if (p.func==reinterpret_cast<void*>(rays<false>)) {
      code=(program>>3)&7;
      which=1;
    } else if (p.func==reinterpret_cast<void*>(collide<2>) ||
               p.func==reinterpret_cast<void*>(collide<3>)) {
      cap=512*128;
      code=(program>>6)&7;
      which=2;
    } else continue;
    ++seen;
    if (!code) continue;
    const int widths[]={128,96,64,32,224,256,160,192};
    int threads=widths[code],active=0;
    check(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&active,p.func,threads,0));
    int resident=active*prop.multiProcessorCount;
    require(active>0 && resident>0,"unlaunchable kernel size");
    int waves=std::max(1,(cap/threads)/resident);
    if (program&512) waves=1;
    int blocks=std::min(cap/threads,waves*resident);
    require(blocks>0 && threads*blocks<=cap && threads%32==0,"unsafe tally dimensions");
    p.gridDim=dim3(blocks);
    p.blockDim=dim3(threads);
    // The graph may use a different partial-sum pointer for photon
    // sampling. Preserve the retrieved kernel arguments verbatim.
    check(cudaGraphKernelNodeSetParams(node,&p));
    cudaKernelNodeParams actual{};
    check(cudaGraphKernelNodeGetParams(node,&actual));
    require(actual.func==p.func && int(actual.gridDim.x)==blocks && int(actual.blockDim.x)==threads,
            "launch readback");
    if (!gpu)
      std::printf("launch_shape program=%d kind=%d blocks=%d threads=%d active=%d\n",
                  program,which,blocks,threads,active);
  }
  require(seen==4,"missing scheduler kernels");
}
