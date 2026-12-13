#pragma once
#include "../shower/cost.hh"
namespace odd {
#ifdef G5_LINEAGE
__device__ inline Identity owner(const Origin& x) {return x.id;}
__device__ inline bool equal(const Origin& a,const Origin& b) {return cost::bits(a,b);}
#endif
__device__ inline Identity owner(const End& x) {return x.id;}
__device__ inline Identity owner(const ReturnState& x) {return x.particle.id;}
__device__ inline bool equal(const End& a,const End& b) {
  using shower::cost::bits;
#ifdef G5_LINEAGE
  if (!bits(a.direction,b.direction) || !bits(a.polarization,b.polarization)) return false;
#endif
  return bits(a.id,b.id) && bits(a.position,b.position) && bits(a.timeNs,b.timeNs) &&
         bits(a.kineticMeV,b.kineticMeV) && a.step==b.step && a.status==b.status;
}
__device__ inline bool equal(const ReturnState& a,const ReturnState& b) {
  Outcome x{},y{};
  x.next=a.particle; y.next=b.particle;
  return cost::same(x,y) && a.reason==b.reason && a.atom==b.atom && a.shell==b.shell &&
         cost::bits(a.binding,b.binding);
}
template<class T,bool Save> __global__ void keyed(const T* original,const T* now,int n,int* slots,int mask,int* bad) {
  int i=blockDim.x*blockIdx.x+threadIdx.x;
  if (i>=n) return;
  auto p=owner(now[i]);
  unsigned index=mix(p.track^mix(p.event))&mask;
  for (int probe=0;probe<=mask;++probe) {
    int at=Save ? atomicCAS(slots+index,-1,i) : atomicAdd(slots+index,0);
    if (at==-1) {
      if (!Save) atomicAdd(bad,1);
      return;
    }
    int k=at<0 ? -at-2 : at;
    auto r=owner(original[k]);
    if (r.event==p.event && r.track==p.track) {
      if (Save || at<0 || !equal(original[k],now[i]) || atomicCAS(slots+index,k,-k-2)!=k)
        atomicAdd(bad,1);
      return;
    }
    index=(index+1)&mask;
  }
  atomicAdd(bad,1);
}
__global__ void checkHits(const Contribution* a,const Contribution* b,int n,int* errors) {
  int i=blockDim.x*blockIdx.x+threadIdx.x;
  if (i<n && !cost::bits(a[i],b[i])) atomicAdd(errors,1);
}
constexpr int hashCapacity(int cap) {
  int value=1;
  while (value<cap) value*=2;
  return value;
}
struct Baseline {
  Contribution* hits;
  End* ends;
#ifdef G5_LINEAGE
  Origin* born;
#endif
  ReturnState* backs;
  Counters ref{};
  int* table;
  int* errors;
  void init() {
    hits=allocate<Contribution>(maxHits);
    ends=allocate<End>(maxEnds);
#ifdef G5_LINEAGE
    born=allocate<Origin>(maxEnds);
#endif
    backs=allocate<ReturnState>(maxReturns);
    table=allocate<int>(2*hashCapacity(maxEnds));
    errors=allocate<int>(1);
  }
  template<class T> void compare(T* original,T* now,int n,int cap) {
    if (!n) return;
    require(n<=cap,"identity array");
    cap=hashCapacity(cap);
    check(cudaMemset(table,0xff,2*cap*sizeof(int)));
    keyed<T,true><<<(n+127)/128,128>>>(original,original,n,table,2*cap-1,errors);
    keyed<T,false><<<(n+127)/128,128>>>(original,now,n,table,2*cap-1,errors);
  }
  void test(bool save,Device d,const Counters& c,Output& o) {
    if (save) {
      ref=c;
#ifdef G5_LINEAGE
      check(cudaMemcpy(born,d.born,c.children*sizeof(Origin),cudaMemcpyDeviceToDevice));
#endif
      check(cudaMemcpy(hits,o.rows,c.hit*sizeof(Contribution),cudaMemcpyDeviceToDevice));
      check(cudaMemcpy(ends,d.ends,c.end*sizeof(End),cudaMemcpyDeviceToDevice));
      check(cudaMemcpy(backs,d.back,c.back*sizeof(ReturnState),cudaMemcpyDeviceToDevice));
    }
    require(c.hit==ref.hit && c.end==ref.end && c.back==ref.back && c.dropped==ref.dropped &&
            c.children==ref.children && c.cell==ref.cell && c.charged==ref.charged && c.photon==ref.photon &&
            c.planes==ref.planes,"work changed");
    check(cudaMemset(errors,0,sizeof(int)));
#ifdef G5_LINEAGE
    compare(born,d.born,c.children,maxEnds);
#endif
    compare(ends,d.ends,c.end,maxEnds);
    compare(backs,d.back,c.back,maxReturns);
    if (c.hit) checkHits<<<(c.hit+127)/128,128>>>(hits,o.rows,c.hit,errors);
    int bad=0;
    check(cudaMemcpy(&bad,errors,sizeof bad,cudaMemcpyDeviceToHost));
    std::cout<<"identity "<<c.hit<<" "<<c.end<<" "<<c.back<<" differences "<<bad<<std::endl;
    require(bad==0,"return or contribution changed");
  }
};
}
