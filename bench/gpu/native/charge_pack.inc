#if !defined(G5_WIRE) || defined(G5_INDEX) || defined(G5_GRAPH)
#error "Packed charged state requires the delivery layout"
#endif
namespace chargepack {
struct alignas(16) Record {
  U64 track,parent,root;
  unsigned event;
  int creator;
  Vec position,direction;
  double time,kinetic;
  int placement,source;
  unsigned step,block;
  double depth[5],energy[2],rate[2],initial,factor,minimum;
  int couple[2];
  unsigned flags,zeros;
};
static_assert(sizeof(Record)==224 && sizeof(Start)==288 && slots%32==0);
static_assert(std::is_trivially_copyable_v<Record>);
__device__ __constant__ unsigned checkWrites;
__device__ U64 checked;
__device__ inline bool bits(double a,double b) {
  return __double_as_longlong(a)==__double_as_longlong(b);
}
__device__ inline bool representable(const Particle& p) {
  return p.id.event<=0xffffffffull && p.step<=0xffffffffull &&
         p.nextRandomBlock<=0xffffffffull && (p.id.pdg==11 || p.id.pdg==-11) &&
         bits(p.weight,1.) && bits(p.polarization.x,0.) &&
         bits(p.polarization.y,0.) && bits(p.polarization.z,0.);
}
__device__ inline Record pack(const Start& s) {
  const auto& p=s.particle;
  Record a;
  a.track=p.id.track; a.parent=p.id.parent; a.root=p.id.root;
  a.event=unsigned(p.id.event); a.creator=p.id.creator;
  a.position=p.position; a.direction=p.direction;
  a.time=p.timeNs; a.kinetic=p.kineticMeV;
  a.placement=p.placement; a.source=p.source;
  a.step=unsigned(p.step); a.block=unsigned(p.nextRandomBlock);
#pragma unroll
  for (int i=0;i<5;++i) a.depth[i]=p.depth[i];
#pragma unroll
  for (int i=0;i<2;++i) {
    a.energy[i]=p.cache[i].energy;
    a.rate[i]=p.cache[i].rate;
    a.couple[i]=p.cache[i].couple;
  }
  a.initial=p.rangeAtEntry; a.factor=p.rangeFactor; a.minimum=p.minimum;
  a.flags=unsigned(p.id.pdg<0)|(unsigned(p.boundary)<<1)|
          (unsigned(p.firstScatter)<<2)|(unsigned(p.atRest)<<3);
  a.zeros=s.zero;
  return a;
}
__device__ inline Start decode(const Record& a) {
  Start s{};
  auto& p=s.particle;
  p.id={a.event,a.track,a.parent,a.root,(a.flags&1) ? -11 : 11,a.creator};
  p.position=a.position; p.direction=a.direction;
  p.timeNs=a.time; p.kineticMeV=a.kinetic; p.weight=1.;
  p.placement=a.placement; p.source=a.source;
  p.step=a.step; p.nextRandomBlock=a.block;
#pragma unroll
  for (int i=0;i<5;++i) p.depth[i]=a.depth[i];
#pragma unroll
  for (int i=0;i<2;++i) p.cache[i]={a.energy[i],a.rate[i],a.couple[i]};
  p.rangeAtEntry=a.initial; p.rangeFactor=a.factor; p.minimum=a.minimum;
  p.boundary=a.flags&2; p.firstScatter=a.flags&4; p.atRest=a.flags&8;
  s.zero=a.zeros;
  return s;
}
__device__ inline bool vectorBits(Vec a,Vec b) {
  return bits(a.x,b.x) && bits(a.y,b.y) && bits(a.z,b.z);
}
__device__ __noinline__ bool equal(const Start& s,const Start& t) {
  const auto& a=s.particle;
  const auto& b=t.particle;
  if (s.zero!=t.zero || a.id.track!=b.id.track || a.id.parent!=b.id.parent ||
      a.id.root!=b.id.root || a.id.creator!=b.id.creator || a.id.event!=b.id.event ||
      a.id.pdg!=b.id.pdg || !vectorBits(a.position,b.position) ||
      !vectorBits(a.direction,b.direction) || !vectorBits(a.polarization,b.polarization) ||
      !bits(a.timeNs,b.timeNs) || !bits(a.kineticMeV,b.kineticMeV) || !bits(a.weight,b.weight) ||
      a.placement!=b.placement || a.source!=b.source || a.step!=b.step ||
      a.nextRandomBlock!=b.nextRandomBlock || a.boundary!=b.boundary ||
      a.firstScatter!=b.firstScatter || a.atRest!=b.atRest ||
      !bits(a.rangeAtEntry,b.rangeAtEntry) || !bits(a.minimum,b.minimum) ||
      !bits(a.rangeFactor,b.rangeFactor)) return false;
  for (int i=0;i<5;++i) if (!bits(a.depth[i],b.depth[i])) return false;
  for (int i=0;i<2;++i)
    if (a.cache[i].couple!=b.cache[i].couple || !bits(a.cache[i].rate,b.cache[i].rate) ||
        !bits(a.cache[i].energy,b.cache[i].energy)) return false;
  atomicAdd(&checked,1ull);
  return true;
}
} // namespace chargepack
struct Tile {
  uint4* base;
  static constexpr int width=32,slices=sizeof(chargepack::Record)/sizeof(uint4);
  __device__ uint4* first(int i) const { return base+(i/width)*width*slices+i%width; }
  __device__ Start get(int i) const {
    chargepack::Record a;
    auto* src=first(i);
#pragma unroll
    for (int k=0;k<slices;++k) {
      auto v=src[k*width];
      memcpy(reinterpret_cast<char*>(&a)+k*sizeof(v),&v,sizeof(v));
    }
    return chargepack::decode(a);
  }
  __device__ bool put(int i,const Start& s) const {
    if (!chargepack::representable(s.particle)) return false;
    auto* dst=first(i);
    auto a=chargepack::pack(s);
#pragma unroll
    for (int k=0;k<slices;++k) {
      uint4 v;
      memcpy(&v,reinterpret_cast<const char*>(&a)+k*sizeof(v),sizeof(v));
      dst[k*width]=v;
    }
    return !chargepack::checkWrites || chargepack::equal(s,get(i));
  }
};
