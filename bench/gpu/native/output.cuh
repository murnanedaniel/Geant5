#pragma once
#include "engine.cuh"
#include <cub/device/device_radix_sort.cuh>
namespace odd {
__global__ void buildKeys(const Contribution* rows,int n,int part,const int* order,int* initial,U64* key) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if (i>=n) return;
  int j=part==0 ? i : order[i];
  if (!part) initial[i]=i;
  const auto& c=rows[j];
  key[i]=part==0 ? c.step : part==1 ? c.particle.track : part==2 ? c.cell :
    (c.particle.event<<8)|unsigned(c.collection);
}
__global__ void arrange(const Contribution* input,Contribution* out,const int* order,int n,Counters* stats) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if (i>=n) return;
  out[i]=input[order[i]];
  if (i && !ContributionOrder{}(input[order[i-1]],input[order[i]])) fail(stats,2048);
}
__device__ inline bool adjacent(const Contribution& a,const Contribution& b) {
  return a.cell==b.cell && a.particle.event==b.particle.event && a.collection==b.collection;
}
__global__ void cells(const Contribution* hits,int n,Cell* out,Counters* stats) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if (i>=n || (i && adjacent(hits[i-1],hits[i]))) return;
  int j=i+1;
  while (j<n && adjacent(hits[i],hits[j])) ++j;
  auto c=sumCell(hits,i,j);
  if (!c.id || !(c.energyGeV>0)) fail(stats,4096);
  out[reserve(&stats->cell)]=c;
}
struct Output {
  U64* keys;
  int* order;
  Contribution* rows;
  Cell* table;
  unsigned char* storage;
  std::size_t bytes{};
  void init() {
    keys=allocate<U64>(2*maxHits);
    order=allocate<int>(2*maxHits);
    rows=allocate<Contribution>(maxHits);
    table=allocate<Cell>(maxHits);
    check(cub::DeviceRadixSort::SortPairs(nullptr,bytes,keys,keys+maxHits,order,order+maxHits,maxHits));
    storage=allocate<unsigned char>(bytes);
  }
  void sort(Device d,int n,cudaStream_t s) {
    if (!n) return;
    int blocks=(n+255)/256;
    for (int k=0;k<4;++k) {
      auto* src=order+(k&1)*maxHits;
      auto* dst=order+((k+1)&1)*maxHits;
      buildKeys<<<blocks,256,0,s>>>(d.hits,n,k,src,src,keys);
      check(cub::DeviceRadixSort::SortPairs(storage,bytes,keys,keys+maxHits,src,dst,n,0,k==3 ? 40 : 64,s));
    }
    arrange<<<blocks,256,0,s>>>(d.hits,rows,order,n,d.c);
    cells<<<blocks,256,0,s>>>(rows,n,table,d.c);
  }
};
}
