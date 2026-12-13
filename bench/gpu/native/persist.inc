// Reserve cache lines for the placement records. The access policy
// changes only the replacement priority, with no changes to the data.
inline size_t reserveGeometry(const Tables& db) {
  int device;
  check(cudaGetDevice(&device));
  cudaDeviceProp prop{};
  check(cudaGetDeviceProperties(&prop,device));
  size_t bytes=db.nodeBytes;
  require(bytes && bytes<=size_t(prop.accessPolicyMaxWindowSize) &&
          bytes<=size_t(prop.persistingL2CacheMaxSize),"placement cache capacity");
  check(cudaDeviceSetLimit(cudaLimitPersistingL2CacheSize,bytes));
  size_t actual=0;
  check(cudaDeviceGetLimit(&actual,cudaLimitPersistingL2CacheSize));
  require(actual>0,"no persisting cache");
  std::printf("placement_cache card=%d requested=%zu granted=%zu\n",device,bytes,actual);
  return bytes;
}
inline void cachePlacement(cudaGraph_t body,const Tables& db,size_t bytes) {
  size_t size=0;
  check(cudaGraphGetNodes(body,nullptr,&size));
  std::vector<cudaGraphNode_t> nodes(size);
  require(size>0,"empty graph body");
  check(cudaGraphGetNodes(body,nodes.data(),&size));
  cudaKernelNodeAttrValue policy{};
  auto& window=policy.accessPolicyWindow;
  window.base_ptr=const_cast<Node*>(db.nav.geo.nodes);
  window.num_bytes=bytes;
  window.hitRatio=1.0f;
  window.hitProp=cudaAccessPropertyPersisting;
  window.missProp=cudaAccessPropertyNormal;
  for (auto kernel:nodes) {
    check(cudaGraphKernelNodeSetAttribute(kernel,cudaKernelNodeAttributeAccessPolicyWindow,&policy));
    cudaKernelNodeAttrValue got{};
    check(cudaGraphKernelNodeGetAttribute(kernel,cudaKernelNodeAttributeAccessPolicyWindow,&got));
    auto& applied=got.accessPolicyWindow;
    require(applied.base_ptr==window.base_ptr && applied.num_bytes==bytes &&
            applied.hitProp==window.hitProp && applied.hitRatio==1.f,"cache policy readback");
  }
}
