namespace gridconfig {
__global__ void run(const __grid_constant__ Device d) {
  chargeBody<-1>(d);
}
void install(cudaGraph_t body,Device d) {
  size_t count=0;
  check(cudaGraphGetNodes(body,nullptr,&count));
  std::vector<cudaGraphNode_t> nodes(count);
  check(cudaGraphGetNodes(body,nodes.data(),&count));
  int changed=0;
  for (auto node:nodes) {
    cudaKernelNodeParams p{};
    check(cudaGraphKernelNodeGetParams(node,&p));
    if (p.func!=reinterpret_cast<void*>(charges<-1>)) continue;
    require(!changed && !d.split && d.boundaries && d.partial,"charged grid descriptor");
    void* args[]={&d};
    p.func=reinterpret_cast<void*>(run);
    p.kernelParams=args;
    p.extra=nullptr;
    check(cudaGraphKernelNodeSetParams(node,&p));
    cudaKernelNodeParams read{};
    check(cudaGraphKernelNodeGetParams(node,&read));
    require(read.func==p.func && read.gridDim.x==768 && read.blockDim.x==128,"wrong grid");
    cudaFuncAttributes original{},candidate{};
    check(cudaFuncGetAttributes(&original,charges<-1>));
    check(cudaFuncGetAttributes(&candidate,run));
    std::printf("grid_config descriptor=%zu control_local=%zu candidate_local=%zu control_regs=%d candidate_regs=%d\n",
                sizeof(d),original.localSizeBytes,candidate.localSizeBytes,original.numRegs,candidate.numRegs);
    ++changed;
  }
  require(changed==1,"charged grid not found");
}
}
