// Replace only the charged node. The slot already owns its device
// parameters. Other branches retain disjoint regions of the tally.
void chargeOccupancy(cudaGraph_t body,Device d,int program) {
  require(program>=1 && program<=3 && !d.split && d.partial && d.boundaries,"occupancy settings");
  size_t size=0;
  check(cudaGraphGetNodes(body,nullptr,&size));
  std::vector<cudaGraphNode_t> nodes(size);
  check(cudaGraphGetNodes(body,nodes.data(),&size));
  int count=0;
  for (auto node:nodes) {
    cudaKernelNodeParams p{};
    check(cudaGraphKernelNodeGetParams(node,&p));
    if (p.func!=reinterpret_cast<void*>(charges<-1>)) continue;
    require(p.blockDim.x==128 && p.gridDim.x==768,"unexpected charge configuration");
    if (program==2) p.func=reinterpret_cast<void*>(boundedCharge<3>);
    if (program==3) p.func=reinterpret_cast<void*>(boundedCharge<4>);
    void* args[]={&d};
    p.kernelParams=args;
    p.extra=nullptr;
    if (program!=1) check(cudaGraphKernelNodeSetParams(node,&p));
    cudaKernelNodeParams test{};
    check(cudaGraphKernelNodeGetParams(node,&test));
    require(test.func==p.func,"wrong charged kernel");
    int active=0;
    check(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&active,p.func,128,0));
    cudaFuncAttributes attr{};
    check(cudaFuncGetAttributes(&attr,p.func));
    require(active>0,"empty occupancy");
    std::printf("charge_occupancy program=%d resident=%d registers=%d local=%zu\n",
                program,active,attr.numRegs,attr.localSizeBytes);
    ++count;
  }
  require(count==1,"charge substitution count");
}
