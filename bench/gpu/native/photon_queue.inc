// The fresh input and secondary constructors initialize the unused
// charged state identically. A scattered photon gets state() instead.
// Check those two profiles at every write, even during timing. Store
// the complete dynamic state, including the independently sampled
// polarization, optical depth and random block, without conversion.
namespace photonq {
#if !defined(G5_WIRE) || !defined(G5_TILE) || !defined(G5_APPEND) || defined(G5_GRAPH) || defined(G5_SORT)
#error "The photon queue requires the tiled fresh delivery layout"
#endif
constexpr int width=32;
constexpr int prefix=10;
constexpr int mismatch=1<<30;
struct alignas(16) Slab {
  uint4 slice[prefix+1][width];
};
static_assert(offsetof(Particle,depth)==prefix*sizeof(uint4));
static_assert(offsetof(Particle,boundary)==272 && sizeof(Particle)==280);
static_assert(sizeof(Slab)==176*width && slots%width==0);
static_assert(sizeof(Slab)<=width*sizeof(Particle));
static_assert(std::is_trivially_copyable_v<Particle>);

__device__ inline bool same(double x,double y) {
  return __double_as_longlong(x)==__double_as_longlong(y);
}
__device__ inline bool canonical(const Particle& p) {
  bool fresh=p.step==0;
  bool ok=p.id.pdg==22 && !p.atRest && same(p.rangeAtEntry,0.) &&
          same(p.rangeFactor,fresh ? .04 : 0.) && same(p.minimum,0.);
#pragma unroll
  for (int j=1;j<5;++j) ok&=same(p.depth[j],fresh ? -1. : 0.);
#pragma unroll
  for (int j=0;j<2;++j) {
    auto& a=p.cache[j];
    ok&=same(a.energy,fresh ? farAway : 0.) && same(a.rate,0.) && a.couple==(fresh ? -1 : 0);
  }
  return ok;
}

__device__ inline Particle get(const Particle* bank,int i) {
  const auto& a=reinterpret_cast<const Slab*>(bank)[i/width];
  Particle p{};
#pragma unroll
  for (int j=0;j<prefix;++j) {
    uint4 slice=a.slice[j][i%width];
    memcpy(reinterpret_cast<char*>(&p)+j*sizeof(slice),&slice,sizeof(slice));
  }
  uint4 extra=a.slice[prefix][i%width];
  memcpy(&p.depth[0],&extra,sizeof(double));
  p.boundary=extra.z;
  p.firstScatter=extra.w;
  if (!p.step) {
#pragma unroll
    for (int j=1;j<5;++j) p.depth[j]=-1.;
    for (auto& b:p.cache) b={farAway,0.,-1};
    p.rangeFactor=.04;
  }
  return p;
}

__device__ inline void put(Device& d,Particle* bank,int i,const Particle& p) {
  if (!canonical(p)) fail(d.c,mismatch);
  auto& a=reinterpret_cast<Slab*>(bank)[i/width];
#pragma unroll
  for (int j=0;j<prefix;++j) {
    uint4 slice;
    memcpy(&slice,reinterpret_cast<const char*>(&p)+j*sizeof(slice),sizeof(slice));
    a.slice[j][i%width]=slice;
  }
  uint4 extra;
  memcpy(&extra,&p.depth[0],sizeof(double));
  extra.z=p.boundary;
  extra.w=p.firstScatter;
  a.slice[prefix][i%width]=extra;
}

// A collision contributes a non-negative number of completed planes.
// Even in the unlikely case of a long flight, preserve all high bits.
// No lane outside the current mask is required to participate.
__device__ inline void planes(U64* total,int count) {
  unsigned active=__activemask();
  unsigned x=unsigned(count);
  if (__all_sync(active,x<=0x07ffffffu)) {
    unsigned group=__reduce_add_sync(active,x);
    if ((threadIdx.x&31)==__ffs(active)-1 && group) atomicAdd(total,U64(group));
  } else atomicAdd(total,U64(count));
}
} // namespace photonq
