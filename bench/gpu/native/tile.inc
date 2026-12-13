// A warp stores one 16-byte slice per lane. The navigation pass
// reads only position, direction, placement and the at-rest bit.
// Preserve the original in-memory representation even for a zero
// boundary step, the optical depth history and all cache entries.
static_assert(sizeof(Start)==18*sizeof(uint4));
static_assert(std::is_trivially_copyable_v<Start>);
#ifdef G5_CHARGE_PACK
#include "charge_pack.inc"
#else
struct Tile {
  uint4* base;
  static constexpr int width=32;
  __device__ uint4* first(int i) const {
    return base+(i/width)*width*18+(i%width);
  }
  __device__ void put(int i,const Start& s) const {
    auto* dst=first(i);
#pragma unroll
    for (int k=0;k<18;++k) {
      uint4 v;
      memcpy(&v,reinterpret_cast<const char*>(&s)+sizeof(v)*k,sizeof(v));
      dst[k*width]=v;
    }
  }
  __device__ Start get(int i) const {
    Start s;
    const auto* src=first(i);
#pragma unroll
    for (int k=0;k<18;++k) {
      auto v=src[k*width];
      memcpy(reinterpret_cast<char*>(&s)+sizeof(v)*k,&v,sizeof(v));
    }
    return s;
  }
};
#endif
__device__ inline int ordinalFor(int* count,int group) {
  unsigned peers=__match_any_sync(__activemask(),group);
  int lane=threadIdx.x%32;
  int first=__ffs(peers)-1;
  int base=0;
  if (lane==first) base=atomicAdd(count+group,__popc(peers));
  return __shfl_sync(peers,base,first)+__popc(peers&((1u<<lane)-1));
}
