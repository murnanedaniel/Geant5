// In the final group, transfer the immutable prefix from wave k while
// k+1 appends new records. Never read the producer's live counters in
// the transfer branch. End-of-graph code drains the last published span.
namespace burst {
struct Counts { int children,ends,polar; };
struct Span { Counts first,last; };
struct Writer {
  Span* span{};
  Wire dst{};
};
static_assert(std::is_trivially_copyable_v<Span>);
__global__ void publish(Counters* c,Span* span) {
  if (c->failed) return;
  const auto old=span->last;
  if (c->children<old.children || c->children>maxEnds ||
      c->end<old.ends || c->end>maxEnds ||
      c->polarized<old.polar || c->polarized>polarCapacity) {
    fail(c,1048576);
    return;
  }
  *span={old,{c->children,c->end,c->polarized}};
}

template<class T>
__device__ inline void store(T* out,const T* in,int first,int last) {
  static_assert(alignof(T)>=8 && sizeof(T)%8==0 && std::is_trivially_copyable_v<T>);
  constexpr int stride=sizeof(T)/8;
  auto p=reinterpret_cast<const unsigned char*>(in);
  auto q=reinterpret_cast<unsigned char*>(out);
  for (int i=first*stride+int(blockDim.x*blockIdx.x+threadIdx.x);
       i<last*stride;i+=int(gridDim.x*blockDim.x)) {
    U64 word;
    memcpy(&word,p+8ull*i,8);
    memcpy(q+8ull*i,&word,8);
  }
}
__global__ void write(Wire input,Writer writer) {
  const auto range=*writer.span;
  store(writer.dst.birth,input.birth,range.first.children,range.last.children);
  store(writer.dst.end,input.end,range.first.ends,range.last.ends);
  store(writer.dst.polar,input.polar,range.first.polar,range.last.polar);
}

void install(cudaGraph_t body,Device d,Writer writer) {
  cudaGraphNode_t head{},tail{};
  size_t count=1;
  check(cudaGraphGetRootNodes(body,&head,&count));
  require(count==1,"missing graph root");
  count=0;
  check(cudaGraphGetNodes(body,nullptr,&count));
  std::vector<cudaGraphNode_t> nodes(count);
  check(cudaGraphGetNodes(body,nodes.data(),&count));
  for (auto node:nodes) {
    cudaKernelNodeParams p{};
    check(cudaGraphKernelNodeGetParams(node,&p));
    if (p.func==reinterpret_cast<void*>(nextWave)) {
      require(!tail,"ambiguous graph termination");
      tail=node;
    }
  }
  require(head && tail && writer.span && writer.dst.birth && d.wire.birth,"missing device stream");
  cudaKernelNodeParams copy{},record{};
  void* copyArgs[]={&d.wire,&writer};
  void* recordArgs[]={&d.c,&writer.span};
  copy.func=reinterpret_cast<void*>(write);
  copy.kernelParams=copyArgs;
  copy.blockDim=dim3(128);
  copy.gridDim=dim3(64);
  record.func=reinterpret_cast<void*>(publish);
  record.kernelParams=recordArgs;
  record.gridDim=record.blockDim=dim3(1);
  cudaGraphNode_t move,commit;
  check(cudaGraphAddKernelNode(&move,body,&head,1,&copy));
  check(cudaGraphAddDependencies(body,&move,&tail,1));
  check(cudaGraphAddKernelNode(&commit,body,&tail,1,&record));
}
} // namespace burst
