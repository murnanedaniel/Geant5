// Isolate convex interior navigation from rare irregular requests.
// Slot i belongs to the original charged input, even after compaction.
namespace frontier {
struct Metrics { U64 events, fallback; int verify; };
#ifdef G5_SHAPE_CACHE
#include "shape_cache.inc"
#endif
struct Work {
  int* count;
  int* selected;
  Metrics* stats;
#ifdef G5_SHAPE_CACHE
  View view{};
#endif
};
std::array<Work,4> scratch{};

__global__ void clear(Work w) { *w.count=0; }

__global__ void simple(Device d,Work w) {
  const int j=d.c->iteration&1;
  if (d.c->failed) return;
  const auto& q=d.q[j];
  const auto& g=d.db.nav.geo;
  for (int i=blockIdx.x*blockDim.x+threadIdx.x;i<d.c->n[j].charged;i+=blockDim.x*gridDim.x) {
    const auto t=q.offsets[i];
    d.perm[d.start[t.x]+t.y]=i;
    const auto p=q.read(i).particle;
    if (p.atRest) continue;
    Crossing direct{};
#ifdef G5_SHAPE_CACHE
    if (interior(w.view,p,g.tolerance,direct)) {
      d.boundaries[i]=direct;
      continue;
    }
#else
    if (d.db.nav.interior(p.placement,p.position,p.direction,direct)) {
      const auto& v=g.nodes[p.placement];
      const auto local=v.local.point(p.position);
      double safety=farAway;
#pragma unroll
      for (int k=0;k<6;++k) {
        const auto& f=g.faces[v.solid.first+k];
        double room=f.bound-dot(f.normal,local);
        if (fabs(room)<=g.tolerance) room=0.;
        safety=fmin(safety,room);
      }
      if (safety>=0.) {
        direct.safety=safety;
        d.boundaries[i]=direct;
        continue;
      }
    }
#endif
    const int k=reserve(w.count);
    if (k>=slots) { fail(d.c,8388608); return; }
    w.selected[k]=i;
  }
}

__global__ void resolve(Device d,Work w) {
  if (d.c->failed) return;
  const int j=d.c->iteration&1;
  const int n=*w.count;
  ChargedNavigator nav{d.db.nav,d.leaf,&d.c->failed,d.planes,nullptr};
  for (int k=blockIdx.x*blockDim.x+threadIdx.x;k<n;k+=blockDim.x*gridDim.x) {
    int i=w.selected[k];
    if (i<0 || i>=d.c->n[j].charged) { fail(d.c,8388608); return; }
    const auto p=d.q[j].read(i).particle;
    d.boundaries[i]=nav.next(p.placement,p.position,p.direction);
  }
}

__global__ void verify(Device d,Work w) {
  if (d.c->failed || !w.stats->verify) return;
  const int j=d.c->iteration&1;
  const int n=d.c->n[j].charged;
  if (!threadIdx.x && !blockIdx.x) {
    w.stats->events+=n;
    w.stats->fallback+=*w.count;
  }
  ChargedNavigator nav{d.db.nav,2,&d.c->failed,d.planes,nullptr};
  for (int i=blockIdx.x*blockDim.x+threadIdx.x;i<n;i+=blockDim.x*gridDim.x) {
    const auto p=d.q[j].read(i).particle;
    if (p.atRest) continue;
    const auto c=d.boundaries[i];
    const auto ref=nav.next(p.placement,p.position,p.direction);
    if (c.destination!=ref.destination ||
        __double_as_longlong(c.distance)!=__double_as_longlong(ref.distance) ||
        __double_as_longlong(c.safety)!=__double_as_longlong(ref.safety)) fail(d.c,524288);
  }
}

void install(cudaGraph_t graph,Device d) {
  int rank;
  check(cudaGetDevice(&rank));
  auto& w=scratch.at(rank);
  require(d.boundaries && d.q[0].tile.base && d.q[1].tile.base && d.planes && !d.split,"charged split layout");
  if (!w.stats) w={allocate<int>(1),allocate<int>(slots),allocate<Metrics>(1)};
#ifdef G5_SHAPE_CACHE
  w.view=shapes.at(rank);
  require(w.view.id && w.view.solids,"charged geometry not ready");
#endif
  size_t n=0;
  check(cudaGraphGetNodes(graph,nullptr,&n));
  std::vector<cudaGraphNode_t> nodes(n);
  check(cudaGraphGetNodes(graph,nodes.data(),&n));
  cudaGraphNode_t begin=nullptr,old=nullptr,physics=nullptr;
  for (auto node:nodes) {
    cudaKernelNodeParams p{};
    check(cudaGraphKernelNodeGetParams(node,&p));
    if (p.func==reinterpret_cast<void*>(boundaries)) old=node;
    if (p.func==reinterpret_cast<void*>(beginWave)) begin=node;
    if (p.func==reinterpret_cast<void*>(charges<-1>)) physics=node;
  }
  require(old && begin && physics,"missing charged node");
  cudaKernelNodeParams params{};
  void* args[]={&d,&w};
  params.kernelParams=args;
  params.blockDim=dim3(128);
  params.gridDim=dim3(768);
  params.func=reinterpret_cast<void*>(simple);
  check(cudaGraphKernelNodeSetParams(old,&params));
  cudaGraphNode_t zero,edge,guard;
  cudaKernelNodeParams reset{};
  void* one[]={&w};
  reset.kernelParams=one;
  reset.gridDim=reset.blockDim=dim3(1);
  reset.func=reinterpret_cast<void*>(clear);
  check(cudaGraphAddKernelNode(&zero,graph,&begin,1,&reset));
  check(cudaGraphAddDependencies(graph,&zero,&old,1));
  params.func=reinterpret_cast<void*>(resolve);
  params.gridDim=dim3(432);
  check(cudaGraphAddKernelNode(&edge,graph,&old,1,&params));
  params.func=reinterpret_cast<void*>(verify);
  check(cudaGraphAddKernelNode(&guard,graph,&edge,1,&params));
  check(cudaGraphRemoveDependencies(graph,&old,&physics,1));
  check(cudaGraphAddDependencies(graph,&guard,&physics,1));
}

void start(int rank) {
  Metrics counts{0,0,1};
  check(cudaMemcpy(scratch.at(rank).stats,&counts,sizeof counts,cudaMemcpyHostToDevice));
}
void finish(int rank,int part) {
  Metrics result{};
  auto ptr=scratch.at(rank).stats;
  check(cudaMemcpy(&result,ptr,sizeof result,cudaMemcpyDeviceToHost));
  require(result.verify && result.events>0 && result.fallback>0 && result.events>result.fallback,"charged split coverage");
  check(cudaMemset(ptr,0,sizeof result));
  check(cudaStreamSynchronize(nullptr));
  std::printf("face_verified rank=%d part=%d arrivals=%llu irregular=%llu\n",rank,part,result.events,result.fallback);
}
} // namespace frontier
