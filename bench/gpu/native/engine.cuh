#pragma once
#include "lepton.cuh"
#ifdef G5_BREM_WAVE
#include "../shower/cost.hh"
#endif
#ifdef G5_GRAPH
#include "record.cuh"
#endif
namespace odd {
using U64=unsigned long long;
#ifdef G5_WIDE_GROUPS
constexpr U64 deliveryMemory=44000000000ull;
#else
constexpr U64 deliveryMemory=32000000000ull;
#endif
#ifdef G5_WIDE_GROUPS
constexpr int groups=1024, slots=2752512, maxHits=8500000, maxReturns=1400000;
constexpr int maxEnds=30000000;
#elif defined(G5_BUNDLE)
// The current and control arrays must fit together with both
// wire buffers. Every storage bound retains its overflow check.
constexpr int groups=1024, slots=1<<21, maxHits=6650000, maxReturns=1<<20;
constexpr int maxEnds=23900000;
#elif defined(G5_RESIDENT)
constexpr int groups=1024, slots=1<<21, maxHits=1<<23, maxReturns=1<<20;
constexpr int maxEnds=1<<25;
#elif defined(G5_BIG_STREAM)
constexpr int groups=1024, slots=1<<19, maxHits=1<<21, maxReturns=1<<19;
constexpr int maxEnds=1<<22;
#elif defined(G5_STREAM) && !defined(G5_AUDIT)
constexpr int groups=1024, slots=1<<18, maxHits=1<<20, maxReturns=1<<18;
constexpr int maxEnds=1<<21;
#elif defined(G5_LARGE)
constexpr int groups=1024, slots=1<<22, maxHits=12<<20, maxReturns=1<<21;
constexpr int maxEnds=1<<26;
#else
constexpr int groups=1024, slots=1<<21, maxHits=1<<22, maxReturns=1<<21;
#ifdef G5_WIDE
constexpr int maxEnds=1<<24;
#else
constexpr int maxEnds=1<<23;
#endif
#endif
struct Counts {
  int charged,photon,group[groups];
#ifdef G5_SORT
  int light[groups];
#endif
};
struct Energy {
  double deposit,removed,borrowed,returnedMass,lateEnergy;
  U64 maxError;
};
struct Counters : Energy {
  Counts n[2];
#ifdef G5_WIRE
  int polarized;
#endif
#ifdef G5_EDGE
  int held;
#ifdef G5_BUFFER
  int carry;
#ifdef G5_APPEND
  int read,write;
#endif
#endif
#endif
  int iteration,failed,hit,end,back,children,dropped,late,nuclear,vacancies,returned,escaped,cell,peak,recoil;
#ifdef G5_MERGE_IO
  int streamTail;
#endif
#ifdef G5_BREM_WAVE
  int radiating;
  U64 queuedBrem,checkedBrem;
#endif
  U64 charged,photon,planes,small;
  double backEnergy;
};
struct Start {
  Particle particle;
  std::uint32_t zero;
};
struct ReturnState {
  Particle particle;
  Transfer reason;
  int shell,atom;
  double binding;
};
#ifdef G5_TILE
#include "tile.inc"
#endif
struct Queue {
  Start* charged;
  Particle* photon;
  int2* offsets;
#ifdef G5_TILE
  Tile tile{};
  __device__ Start read(int i) const { return tile.base ? tile.get(i) : charged[i]; }
#endif
};
#ifdef G5_LINEAGE
struct Origin {
  Identity id;
  double time,energy,weight;
  Vec position,direction,polarization;
  U64 parentStep;
  int placement,ordinal;
};
static_assert(sizeof(Origin)==152);
#endif
#ifdef G5_WIRE
#include "wire.inc"
#endif
struct Device {
#ifdef G5_WIRE
  Wire wire;
#endif
#ifdef G5_LINEAGE
  Origin* born;
#endif
  Tables db;
  Counters* c;
  Queue q[2];
  Work flights;
  int* start;
  int* perm;
#ifdef G5_SORT
  int order;
  int2* placement[2];
  int *begin,*ordered;
#endif
  int* active;
  int mode;
#ifdef G5_EDGE
  Particle* pending;
  int search;
#ifdef G5_RESUME
  Stop* paused;
  Energy* partial;
  bool resume;
  int depth;
#ifdef G5_REGROUP
  int leaf;
  bool split;
#ifdef G5_BUFFER
  int threshold,tail;
#ifdef G5_BREM_WAVE
  bool bremRemainder{};
#endif
#ifdef G5_COHORT
  unsigned cohort;
#endif
#ifdef G5_LARGE
  int block;
#endif
#ifdef G5_STAGE
  bool planes;
#ifdef G5_DENSE
  int dense;
#endif
#ifdef G5_APPEND
  bool append;
#endif
  Crossing* boundaries;
#endif
#endif
#endif
#endif
#endif
  Contribution* hits;
  End* ends;
  ReturnState* back;
#ifdef G5_GRAPH
  Trace* trace;
#endif
};

#ifdef G5_RESUME
// Blocks in a captured graph run in a single stream. Each global thread
// owns its tally slot across successive calls, even in a grid-stride loop.
#ifdef G5_BRANCH
// The first 768 blocks belong to charged updates. The photon
// categories share the final 512 blocks in their serial chain.
constexpr int tallySize=(768+512)*128;
#else
constexpr int tallySize=1024*128;
#endif
__global__ void reduceEnergy(Device d) {
  int i=blockDim.x*blockIdx.x+threadIdx.x;
  auto x=d.partial[i];
  if (x.deposit) atomicAdd(&d.c->deposit,x.deposit);
  if (x.removed) atomicAdd(&d.c->removed,x.removed);
  if (x.borrowed) atomicAdd(&d.c->borrowed,x.borrowed);
  if (x.returnedMass) atomicAdd(&d.c->returnedMass,x.returnedMass);
  if (x.lateEnergy) atomicAdd(&d.c->lateEnergy,x.lateEnergy);
  if (x.maxError) atomicMax(&d.c->maxError,x.maxError);
}
#endif

__device__ inline int reserve(int* counter) {
  unsigned mask=__activemask();
  int lane=threadIdx.x&31;
  int leader=__ffs(mask)-1;
  int base=0;
  if (leader==lane) base=atomicAdd(counter,__popc(mask));
  return __shfl_sync(mask,base,leader)+__popc(mask&((1u<<lane)-1));
}
__device__ inline void add(double* dest,double value) {
  if (value!=0.) atomicAdd(dest,value);
}
__device__ inline void fail(Counters* c,int bit) { atomicOr(&c->failed,bit); }
#ifdef G5_PHOTON_QUEUE
#include "photon_queue.inc"
#endif
__device__ inline U64 mix(U64 a) {
  a=(a^(a>>30))*0xbf58476d1ce4e5b9ull;
  a=(a^(a>>27))*0x94d049bb133111ebull;
  return a^(a>>31);
}
// Event and ancestry, never reservation index, select the next random stream.
__device__ inline U64 childKey(const Particle& p,int ordinal) {
  return (1ull<<63) | mix(p.id.track^mix((p.step+1)*4+ordinal+1));
}
#ifdef G5_GRAPH
#include "capture.inc"
#endif
__device__ inline int kind(const Particle& p,const Geometry& geo) {
  int medium=geo.nodes[p.placement].couple;
  int band=p.atRest ? 0 : p.kineticMeV<1 ? 1 : p.kineticMeV<10 ? 2 : p.kineticMeV<100 ? 3 : 4;
  return medium+32*(int(p.boundary)+2*int(p.id.pdg<0)+4*band);
}
#ifdef G5_SORT
#include "order.cuh"
#endif
#ifdef G5_GRID_CONFIG
using QueueOwner=const Device;
#else
using QueueOwner=Device;
#endif
__device__ inline void send(QueueOwner& d,int which,const Particle& p,unsigned zero=0) {
  auto& q=d.q[which];
  auto& n=d.c->n[which];
  if (p.placement<0 || (!p.atRest && !(p.kineticMeV>0))) { fail(d.c,1); return; }
  if (p.id.pdg==22) {
    int k=reserve(&n.photon);
    if (k>=slots) { fail(d.c,2); return; }
#ifdef G5_SORT
    indexPhoton(d,which,k,p);
#endif
#ifdef G5_APPEND
#ifdef G5_PHOTON_QUEUE
    if (q.tile.base) photonq::put(d,d.q[d.c->write].photon,k,p);
    else
#endif
    d.q[d.c->write].photon[k]=p;
#else
    q.photon[k]=p;
#endif
  } else {
    if (p.id.pdg!=11 && p.id.pdg!=-11) { fail(d.c,32768); return; }
    int k=reserve(&n.charged);
    if (k>=slots) { fail(d.c,4); return; }
#ifdef G5_SORT
    int g=chargeBin(d,p);
#else
    int g=kind(p,d.db.nav.geo);
#ifdef G5_SIGNED_STEPS
    // Swap the low-energy band bits with the sign bit. Leave the
    // high-energy range intact. Invert the mapping at every insertion.
    if (q.tile.base && g<512) {
      int group=(g&63)|((g&64)<<2)|((g&384)>>1);
      int original=(group&63)|((group&256)>>2)|((group&192)<<1);
      if (original!=g || ((group>=256)!=(p.id.pdg<0)) || !(p.kineticMeV<100.)) {
        fail(d.c,1048576);
        return;
      }
      g=group;
    }
#endif
#if defined(G5_COHORT) || defined(G5_REFILL_FINE)
    // Split energy groups only for queue addressing. Use original
    // materials and full energies in the step and reaction samplers.
#ifdef G5_REFILL_FINE
    if (q.tile.base) {
#else
    if (d.cohort & 1u) {
#endif
      const double x=p.kineticMeV;
      int bin=p.atRest ? 0 : x<.1 ? 1 : x<.3 ? 2 : x<1. ? 3 :
              x<3. ? 4 : x<10. ? 5 : x<100. ? 6 : 7;
      g=(g&127)+(bin<<7);
#ifdef G5_REFILL_FINE
      // Independently reconstruct the grouping from ordered thresholds.
      const int wanted=p.atRest ? 0 : 1+(x>=.1)+(x>=.3)+(x>=1.)+(x>=3.)+(x>=10.)+(x>=100.);
      if ((g>>7)!=wanted || (g&31)!=d.db.nav.geo.nodes[p.placement].couple ||
          bool(g&32)!=p.boundary || bool(g&64)!=(p.id.pdg<0)) {
        fail(d.c,1<<30); return;
      }
#endif
    }
#endif
#endif
    if (g>=groups) { fail(d.c,8); return; }
#ifdef G5_TILE
    int ordinal=q.tile.base ? ordinalFor(n.group,g) : atomicAdd(n.group+g,1);
#else
    int ordinal=atomicAdd(n.group+g,1);
#endif
    q.offsets[k]=make_int2(g,ordinal);
#ifdef G5_TILE
#ifdef G5_CHARGE_PACK
    if (q.tile.base) {
      if (!q.tile.put(k,{p,zero})) fail(d.c,1<<30);
    }
#else
    if (q.tile.base) q.tile.put(k,{p,zero});
#endif
    else
#endif
    q.charged[k]={p,zero};
  }
}
__device__ inline void endTrack(QueueOwner& d,const Particle& p,int code) {
  int i=reserve(&d.c->end);
  if (i>=maxEnds) { fail(d.c,16); return; }
#ifdef G5_WIRE_ONLY
  if (d.ends) {
#endif
  d.ends[i]={p.id,p.position,p.timeNs,p.kineticMeV,p.step,code};
#ifdef G5_LINEAGE
  d.ends[i].direction=p.direction;
  d.ends[i].polarization=p.polarization;
#ifdef G5_WIRE_ONLY
  }
#endif
#ifdef G5_WIRE
  if (d.wire.end) d.wire.end[i]={p.position,p.direction,p.timeNs,p.kineticMeV,p.step,code,p.source};
#endif
#endif
}
__device__ inline void returnTrack(QueueOwner& d,const Particle& p,Transfer why,int atom=0,int shell=0,double binding=0) {
  int i=reserve(&d.c->back);
  if (i>=maxReturns) { fail(d.c,32); return; }
  d.back[i]={p,why,shell,atom,binding};
  if (why==Transfer::leave) atomicAdd(&d.c->escaped,1);
  else if (why==Transfer::nuclear) atomicAdd(&d.c->nuclear,1);
  else if (why==Transfer::vacancy) atomicAdd(&d.c->vacancies,1);
  else if (why==Transfer::nonEM) atomicAdd(&d.c->recoil,1);
  else atomicAdd(&d.c->returned,1);
  add(&d.c->backEnergy,why==Transfer::vacancy ? binding : p.kineticMeV+rest(p.id.pdg));
}
G5_SAMPLER bool close(QueueOwner& d,const Particle& from,Outcome& outcome,unsigned zeros,
                             Vec pre,int volume,double last,bool more=false) {
  auto* c=d.c;
  auto& to=outcome.next;
  if (outcome.transfer==Transfer::invalid || outcome.transfer==Transfer::locate) { fail(c,64); return false; }
  if (outcome.transfer==Transfer::ambiguous || outcome.transfer==Transfer::muonPair || zeros>=4) {
#ifdef G5_GRAPH
    capture(d,from,outcome,volume,pre,last,true);
#endif
    // No proposal was committed. Let Geant4 transport the incoming state.
    returnTrack(d,(from.id.pdg==22 && outcome.transfer==Transfer::ambiguous) ? to : from,Transfer::ambiguous);
    return false;
  }
  if (outcome.transfer==Transfer::vacancy && !d.active[volume]) {
    outcome.deposit+=outcome.vacancyEnergy;
    outcome.vacancyEnergy=0;
    outcome.transfer=Transfer::none;
  }
#ifdef G5_GRAPH
  int birthBase=0;
  capture(d,from,outcome,volume,pre,last,false,&birthBase);
#endif
  Balance b=balance(from,outcome);
  double error=fabs(b.error());
  if (!isfinite(error+to.timeNs+to.kineticMeV+dot(to.position,to.direction)) ||
      error>1.e-10*fmax(1.,b.incident) || to.timeNs<from.timeNs || to.step<=from.step ||
      to.id.track!=from.id.track || outcome.count>2) {
    if (!(atomicOr(&c->failed,128)&128))
      printf("invalid event=%llu track=%llu pdg=%d placement=%d process=%d transfer=%d step=%llu to=%llu "
             "pre=%.16g post=%.16g error=%.16g deposit=%.16g returned=%.16g borrowed=%.16g removed=%.16g "
             "count=%d terminated=%d late=%d t=%.16g t1=%.16g\n",
             U64(from.id.event),U64(from.id.track),from.id.pdg,volume,outcome.process,int(outcome.transfer),
             U64(from.step),U64(to.step),from.kineticMeV,to.kineticMeV,b.error(),b.deposit,b.returned,b.borrowed,
             b.removed,outcome.count,outcome.terminated,outcome.late,from.timeNs,to.timeNs);
    return false;
  }
  Energy* e=c;
#ifdef G5_RESUME
  if (d.partial) {
    int slot=blockDim.x*blockIdx.x+threadIdx.x;
    if (slot>=tallySize) { fail(c,262144); return false; }
    e=d.partial+slot;
    e->maxError=max(e->maxError,static_cast<U64>(__double_as_longlong(error)));
    e->borrowed+=b.borrowed;
    e->returnedMass+=b.returned;
    e->deposit+=b.deposit;
  } else
#endif
  {
    if (error>0.) atomicMax(&c->maxError,static_cast<U64>(__double_as_longlong(error)));
    add(&c->borrowed,b.borrowed);
    add(&c->returnedMass,b.returned);
    add(&c->deposit,b.deposit);
  }
  if (outcome.dropped>0) {
    atomicAdd(&c->dropped,1);
    add(&e->removed,outcome.dropped);
  }
  if (d.hits && outcome.deposit>0) {
    Contribution hit{};
    auto status=score(d.db.nav.geo.nodes[volume],{from.id,to.step,pre,to.position,to.timeNs,outcome.deposit},hit);
    if (status==Score::invalid) fail(c,256);
    if (status==Score::recorded) {
      int i=reserve(&c->hit);
      if (i>=maxHits) { fail(c,512); return false; }
      d.hits[i]=hit;
#ifdef G5_HIT_ROUTE
      // The two grid coordinates fit exactly in the packet alignment
      // gap. Only a recorded deposit can consume these bits.
      if (!d.trace || to.link<0 || to.link>=maxRecords ||
          d.trace->step[to.link].key!=from.id.track || d.trace->step[to.link].step!=to.step) {
        fail(c,1<<30);
        return false;
      }
      d.trace->step[to.link].grid=std::uint32_t(hit.cell>>32);
#endif
#ifdef G5_READBACK
      d.trace->step[to.link].hit=i;
#endif
    }
  }
  int target=1-(c->iteration&1);
  for (int j=0;j<outcome.count;++j) {
    const auto& a=outcome.children[j];
    Particle child{};
    child.id={from.id.event,childKey(from,j),from.id.track,from.id.root,a.pdg,a.creator};
    child.placement=volume;
#ifdef G5_INDEX
    child.link=-1-birthBase-j;
#endif
    child.position=to.position; child.direction=a.direction; child.polarization=a.polarization;
    child.kineticMeV=a.energy; child.timeNs=to.timeNs; child.weight=from.weight;
    child.firstScatter=true; child.rangeFactor=0.04;
    child.atRest=a.pdg==-11 && a.energy==0.;
    for (auto& x:child.depth) x=-1;
    for (auto& a:child.cache) a={farAway,0.,-1};
#ifdef G5_LINEAGE
    int slot=reserve(&c->children);
    if (slot>=maxEnds) { fail(c,67108864); return false; }
#ifdef G5_WIRE
    child.source=slot;
    if (d.wire.birth) {
      int pol=-1;
      const auto& a=child.polarization;
      if (__double_as_longlong(a.x) || __double_as_longlong(a.y) || __double_as_longlong(a.z)) {
        pol=reserve(&c->polarized);
        if (pol>=polarCapacity) { fail(c,134217728); return false; }
        d.wire.polar[pol]=a;
      }
      d.wire.birth[slot]={child.position,child.direction,child.timeNs,child.kineticMeV,
        child.id.track,to.step,from.source,volume,child.id.pdg,child.id.creator,j,pol};
    }
#endif
#ifdef G5_WIRE_ONLY
    if (d.born)
#endif
    d.born[slot]={child.id,child.timeNs,child.kineticMeV,child.weight,child.position,
                  child.direction,child.polarization,to.step,volume,j};
#else
    atomicAdd(&c->children,1);
#endif
    if (outcome.late) {
      add(&e->lateEnergy,child.kineticMeV+rest(child.id.pdg));
      endTrack(d,child,-2);
    } else if (a.pdg!=22 && a.pdg!=11 && a.pdg!=-11) {
      returnTrack(d,child,Transfer::nonEM);
    } else send(d,target,child);
  }
  if (outcome.transfer==Transfer::vacancy) {
    returnTrack(d,to,Transfer::vacancy,outcome.atom,outcome.shell,outcome.vacancyEnergy);
  }
  if (outcome.terminated || outcome.late) {
    if (outcome.late) {
      atomicAdd(&c->late,1);
      if (!outcome.terminated) add(&e->lateEnergy,to.kineticMeV+rest(to.id.pdg));
    }
    endTrack(d,to,outcome.late ? -1 : outcome.process);
  } else if (outcome.transfer!=Transfer::none) returnTrack(d,to,outcome.transfer);
  else if (more) return true;
  else send(d,target,to,zeros);
  return false;
}

__global__ void seed(Device d,const Particle* p,int n,int offset=0) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if (i<n) {
    auto t=p[i];
    t.id.event+=offset;
#ifdef G5_WIRE
    t.source=-i-1;
#endif
#ifdef G5_INDEX
    t.link=-1-i;
#endif
    if (t.placement==askHost) t.placement=d.db.nav.geo.locate(t.position,t.direction);
    if (t.placement<0) returnTrack(d,t,Transfer::locate);
    else send(d,0,t);
  }
}

__global__ void beginWave(Device d) {
  auto* c=d.c;
  int j=c->iteration&1;
  auto& n=c->n[j];
  auto& target=c->n[1-j];
  __shared__ int a[groups];
  int k=threadIdx.x;
#ifdef G5_SORT
  photonPrefix(d,j,k);
  __syncthreads();
#endif
  a[k]=n.group[k];
  target.group[k]=0;
  __syncthreads();
  for (int step=1;step<groups;step*=2) {
    int prior=k>=step ? a[k-step] : 0;
    __syncthreads();
    a[k]+=prior;
    __syncthreads();
  }
  d.start[k]=a[k]-n.group[k];
  if (k<bins+1) d.flights.sizes[k]=0;
  if (k==0) {
    if (a[groups-1]!=n.charged) fail(c,1024);
    target.charged=0; target.photon=0;
#ifdef G5_BREM_WAVE
    c->radiating=0;
#endif
#ifdef G5_AUDIT
    int active=n.charged+n.photon+c->held;
    if (c->iteration>=maxWaves) fail(c,33554432);
    else d.trace->queue[c->iteration]=active;
    c->peak=max(c->peak,active);
#else
    c->peak=max(c->peak,n.charged+n.photon);
#endif
#ifdef G5_BUFFER
    c->carry=n.charged>=8192 && n.photon<d.threshold ? n.photon : 0;
#ifdef G5_APPEND
    c->read=c->write;
    // No consumer reads the current photon queue in a deferred wave.
    if (!d.append || !c->carry) c->write^=1;
#endif
    target.photon=c->carry;
    n.photon-=c->carry;
#endif
    c->charged+=n.charged; c->photon+=n.photon;
    c->small+=n.charged+n.photon<1024;
  }
}
__global__ void scatter(Device d) {
  int j=d.c->iteration&1;
  if (d.c->failed) return;
#ifdef G5_BUFFER
  for (int i=blockIdx.x*blockDim.x+threadIdx.x;i<d.c->carry;i+=blockDim.x*gridDim.x) {
#ifdef G5_APPEND
    if (d.append) break;
#endif
    d.q[1-j].photon[i]=d.q[j].photon[i];
#ifdef G5_SORT
    indexPhoton(d,1-j,i,d.q[j].photon[i]);
#endif
  }
#ifdef G5_SORT
  if (sortPhotons(d)) {
    for (int i=blockIdx.x*blockDim.x+threadIdx.x;i<d.c->n[j].photon;i+=blockDim.x*gridDim.x) {
      auto pos=d.placement[j][i];
      d.ordered[d.begin[pos.x]+pos.y]=i;
    }
  }
#endif
#endif
  for (int i=blockIdx.x*blockDim.x+threadIdx.x;i<d.c->n[j].charged;i+=blockDim.x*gridDim.x) {
    auto t=d.q[j].offsets[i];
    d.perm[d.start[t.x]+t.y]=i;
  }
}
#ifdef G5_STAGE
__global__ void boundaries(Device d) {
  int j=d.c->iteration&1;
  if (d.c->failed) return;
  ChargedNavigator nav{d.db.nav,d.leaf,&d.c->failed,d.planes,nullptr};
  for (int i=blockIdx.x*blockDim.x+threadIdx.x;i<d.c->n[j].charged;i+=blockDim.x*gridDim.x) {
#ifdef G5_TILE
    const auto& q=d.q[j];
    if (q.tile.base) {
      auto t=q.offsets[i];
      d.perm[d.start[t.x]+t.y]=i;
    }
    auto p=q.read(i).particle;
#else
    const auto& p=d.q[j].charged[i].particle;
#endif
    if (!p.atRest) d.boundaries[i]=nav.next(p.placement,p.position,p.direction);
  }
}
#endif
#ifdef G5_DENSE
#include "dense.inc"
#endif
#ifdef G5_GRID_CONFIG
template<int Band,class Config> __device__ __forceinline__ void chargeBody(Config& d) {
#elif defined(G5_REGISTER_STUDY)
template<int Band> __device__ __forceinline__ void chargeBody(Device d) {
#else
template<int Band=-1> __global__ void charges(Device d) {
#endif
  int j=d.c->iteration&1;
  if (d.c->failed) return;
  int first=0,last=d.c->n[j].charged;
#ifdef G5_BREM_WAVE
  if (d.bremRemainder && last>=8192) return;
#endif
#ifdef G5_DENSE
  if (d.dense && last>=8192) return;
#endif
#ifdef G5_REGROUP
  if (d.split) {
    if constexpr (Band==-2) last=d.start[512];
    else first=d.start[512];
#ifdef G5_SIGNED_STEPS
    // The two sign kernels skip sparse waves completely.
    if (last<8192) first=0;
    else if (first<0 || first>last || d.start[256]>first) { fail(d.c,1048576); return; }
#endif
  }
#endif
  for (int i=first+blockIdx.x*blockDim.x+threadIdx.x;i<last;i+=blockDim.x*gridDim.x) {
#ifdef G5_TILE
    auto t=d.q[j].read(d.perm[i]);
#else
    auto& t=d.q[j].charged[d.perm[i]];
#endif
    auto p=t.particle;
#ifdef G5_SIGNED_STEPS
    if (d.split && last>=8192 && !(p.kineticMeV>=100.)) { fail(d.c,1048576); return; }
#endif
#ifdef G5_BAND_GRAPH
    if (d.split && (p.kineticMeV<100.)!=(Band==-2)) { fail(d.c,1048576); return; }
#endif
    unsigned zeros=t.zero;
    int limit=d.mode==0 ? 1 : d.mode==1 ? (d.c->n[j].charged<8192 ? 16 : 1) :
                d.mode==2 || d.mode>=6 ? 4 : d.mode==4 ? 64 : 16;
#ifdef G5_RESUME
    limit=d.depth;
#ifdef G5_REGROUP
#ifdef G5_BUFFER
    if (d.c->n[j].charged<8192) limit=d.tail;
#else
    if (d.c->n[j].charged<8192) limit=4;
#endif
#endif
#endif
    int extra=0;
    for (;;) {
#ifdef G5_REGROUP
      if constexpr (Band==-2) if (p.kineticMeV>=100.) { fail(d.c,1048576); return; }
#ifdef G5_STAGE
      const Crossing* cached=d.boundaries && !extra ? d.boundaries+d.perm[i] : nullptr;
#ifdef G5_GRID_CONFIG
      auto r=[&]() {
        if constexpr (std::is_const_v<Config>) {
          Tables scratch=d.db;
          return transportCharge<Band>(scratch,p,d.leaf,&d.c->failed,d.planes,cached);
        } else {
          return transportCharge<Band>(d.db,p,d.leaf,&d.c->failed,d.planes,cached);
        }
      }();
#else
#ifdef G5_SPLIT_SAMPLER
      auto r=transportCharge<-1>(d.db,p,d.leaf,&d.c->failed,d.planes,cached);
#else
      auto r=transportCharge<Band>(d.db,p,d.leaf,&d.c->failed,d.planes,cached);
#endif
#endif
#else
      auto r=transportCharge<Band>(d.db,p,d.leaf,&d.c->failed);
#endif
#else
      auto r=transportCharge<Band>(d.db,p);
#endif
      zeros=(r.geometric==0 && !p.atRest) ? zeros+1 : 0;
      bool more=extra+1<limit;
#ifdef G5_COHORT
      // Before committing the first step, ask whether enough interior
      // trajectories remain to justify one more step in this warp.
      // A false decision always takes the ordinary enqueue path.
      if ((d.cohort & 2u) && extra==0 && limit==1) {
        bool ready=!r.terminated && !r.late && !r.next.atRest &&
                   r.transfer==Transfer::none && !r.next.boundary &&
                   r.next.placement==p.placement && !zeros;
        const unsigned mask=__activemask();
        const unsigned local=__ballot_sync(mask,ready);
        more=ready && __popc(local)>=24;
      }
#endif
      if (!close(d,p,r,zeros,p.position,p.placement,r.path,more)) break;
      p=r.next;
      ++extra;
    }
    if (extra) atomicAdd(&d.c->charged,U64(extra));
  }
}

#if defined(G5_REGISTER_STUDY) || defined(G5_GRID_CONFIG)
template<int Band=-1> __global__ void charges(Device d) { chargeBody<Band>(d); }
#endif
#ifdef G5_REGISTER_STUDY
template<int Blocks> __global__ void __launch_bounds__(128,Blocks) boundedCharge(Device d) {
  chargeBody<-1>(d);
}
#endif
__device__ inline Ray getRay(const Particle& p) {
  return {p.position,p.direction,p.timeNs,p.kineticMeV,p.placement,int(p.id.event),
          int(p.id.track),int(unsigned(p.step)^unsigned(p.id.track>>32))};
}

#ifdef G5_EDGE
__device__ inline bool defer(Device d,int photons,int retry) {
  int limit=d.mode==7 ? 4096 : d.mode==8 ? 32768 : 0;
#ifdef G5_BUFFER
  if (d.c->carry) return true;
#endif
  return photons>0 && d.c->held+retry<limit;
}
#endif
__device__ inline Particle* photonInput(Device d,int j) {
#ifdef G5_APPEND
  return d.q[d.c->read].photon;
#else
  return d.q[j].photon;
#endif
}
__device__ inline decltype(auto) readPhoton(Device d,int j,int i) {
  auto* p=photonInput(d,j);
#ifdef G5_PHOTON_QUEUE
  if (d.q[j].tile.base) return photonq::get(p,i);
  return Particle(p[i]);
#else
  return (p[i]);
#endif
}
template<bool Retry> __global__ void rays(Device d) {
  int j=d.c->iteration&1;
  Work w=d.flights;
  int photons=d.c->n[j].photon;
  int n=Retry ? w.sizes[bins] : photons;
  if (d.c->failed) return;
  int search=0;
#ifdef G5_REUSE
  search=d.search;
#endif
#ifdef G5_EDGE
  if constexpr (Retry) {
    if (defer(d,photons,n)) {
      for (int k=blockIdx.x*blockDim.x+threadIdx.x;k<n;k+=blockDim.x*gridDim.x) {
        int i=w.order[bins*w.pitch+k];
        d.pending[d.c->held+k]=readPhoton(d,j,i);
#ifdef G5_RESUME
        if (d.resume) d.paused[d.c->held+k]=w.stop[i];
#endif
      }
      return;
    }
    if (photons+d.c->held>slots) { fail(d.c,131072); return; }
    n+=d.c->held;
    search=d.search;
  }
#endif
  for (int k=blockIdx.x*blockDim.x+threadIdx.x;k<n;k+=blockDim.x*gridDim.x) {
    int i=k;
#ifdef G5_SORT
    if (!Retry && sortPhotons(d)) i=d.ordered[k];
#endif
    if constexpr (Retry) {
#ifdef G5_EDGE
      if (k>=w.sizes[bins]) {
        int index=k-w.sizes[bins];
        i=photons+index;
#ifdef G5_PHOTON_QUEUE
        if (d.q[j].tile.base) photonq::put(d,photonInput(d,j),i,d.pending[index]);
        else
#endif
        photonInput(d,j)[i]=d.pending[index];
#ifdef G5_RESUME
        if (d.resume) w.stop[i]=d.paused[index];
#endif
      } else
#endif
      i=w.order[bins*w.pitch+k];
    }
    const auto& input=readPhoton(d,j,i);
    auto ray=getRay(input);
    const Stop* saved=nullptr;
#ifdef G5_RESUME
    if (Retry && d.resume) saved=w.stop+i;
#endif
    enqueue(w,i,fly<false,!Retry>(d.db,ray,&d.c->failed,input.depth[0],search,saved));
  }
}
#ifdef G5_SPARSE_PHOTONS
template<int K> __device__ __forceinline__ void collisionClass(Device& d) {
#else
template<int K> __global__ void collide(Device d) {
#endif
  int j=d.c->iteration&1;
  auto w=d.flights;
  if (d.c->failed) return;
  for (int k=blockIdx.x*blockDim.x+threadIdx.x;k<w.sizes[K];k+=blockDim.x*gridDim.x) {
    int i=w.order[K*w.pitch+k];
    auto p=readPhoton(d,j,i);
    auto s=w.stop[i];
    auto r=finish<K>(d.db.model,getRay(p),s);
    r.next.id=p.id;
    r.next.step=p.step+s.steps;
    r.next.weight=p.weight;
    r.next.polarization=p.polarization;
#ifdef G5_WIRE
    r.next.source=p.source;
#endif
    int planes=s.steps-(s.id>=0 && K>0 && K<lateFlight);
#ifdef G5_PHOTON_QUEUE
    if (d.q[j].tile.base) photonq::planes(&d.c->planes,planes);
    else
#endif
    atomicAdd(&d.c->planes,U64(planes));
    Vec pre=translate(s.pos,p.direction,-s.last);
#ifdef G5_GRAPH
    close(d,p,r,0,pre,s.before,s.last);
#else
    close(d,p,r,0,pre,s.id,s.last);
#endif
  }
}

#ifdef G5_SPARSE_PHOTONS
template<int K> __global__ void collide(Device d) { collisionClass<K>(d); }

__global__ void sparsePhotons(Device d) {
  static_assert(bins==10 && lateFlight==7 && hostFlight==8 && brokenFlight==9);
  // All output appends are independent, and distinct lanes own distinct
  // partial sums. Reuse the same sum sequentially on each lane.
  collisionClass<0>(d);
  collisionClass<5>(d);
  collisionClass<6>(d);
  collisionClass<7>(d);
  collisionClass<8>(d);
  collisionClass<9>(d);
}
#endif

__global__ void nextWave(Device d,cudaGraphConditionalHandle handle) {
  auto* c=d.c;
  bool pending=false;
#ifdef G5_EDGE
  int retry=d.flights.sizes[bins];
  c->held=defer(d,c->n[c->iteration&1].photon,retry) ? c->held+retry : 0;
  pending=c->held>0;
#endif
  auto& n=c->n[(++c->iteration)&1];
#ifdef G5_MERGE_IO
  bool more=!c->failed && (n.charged || n.photon || pending);
  // Only the final delivery group sets this flag. Stop at a completed
  // wave, before any kernel of the next wave can start.
  if (!more) c->streamTail=0;
  if (c->streamTail && c->iteration<=192 && c->iteration%8==0) more=false;
  cudaGraphSetConditional(handle,more);
#else
  cudaGraphSetConditional(handle, !c->failed && (n.charged || n.photon || pending));
#endif
}
template<int K=0> void categories(Device d,cudaStream_t stream) {
  constexpr int blocks=K==2 || K==3 ? 512 : K==1 || K==4 ? 192 : 32;
  collide<K><<<d.mode==5 ? (blocks+3)/4 : blocks,128,0,stream>>>(d);
  if constexpr(K+1<bins) categories<K+1>(d,stream);
}
#ifdef G5_BRANCH
#include "branches.inc"
#endif
#ifdef G5_PERSIST
#include "persist.inc"
#endif
#ifdef G5_REGISTER_STUDY
#include "charge_occupancy.inc"
inline cudaGraphExec_t graph(Device d,cudaStream_t stream,int program=0) {
#elif defined(G5_BURST)
#include "burst.inc"
inline cudaGraphExec_t graph(Device d,cudaStream_t stream,burst::Writer writer={}) {
#elif defined(G5_LAUNCH_SEARCH)
#include "launch_shape.inc"
inline cudaGraphExec_t graph(Device d,cudaStream_t stream,int program=0) {
#elif defined(G5_PHOTON_WARP_BUILD)
#ifdef G5_LONG_FIT
#include "launch_shape.inc"
#endif
#include "photonwarp.inc"
#ifdef G5_BREM_WAVE
#include "brem_wave.inc"
#endif
#ifdef G5_GRID_CONFIG
#include "grid_config.inc"
#endif
#ifdef G5_SIGNED_STEPS
#include "signed_steps.inc"
#endif
#ifdef G5_BRANCH_FACES
#include "frontier.inc"
#endif
inline cudaGraphExec_t graph(Device d,cudaStream_t stream,photonwarp::Plan flight={}) {
#else
inline cudaGraphExec_t graph(Device d,cudaStream_t stream) {
#endif
#ifdef G5_PERSIST
  const auto cacheBytes=d.append && std::getenv("G5_PERSIST_NODES") ? reserveGeometry(d.db) : 0;
#endif
  cudaGraph_t g,body;
  cudaGraphConditionalHandle condition;
  check(cudaGraphCreate(&g,0));
  check(cudaGraphConditionalHandleCreate(&condition,g,1,cudaGraphCondAssignDefault));
  cudaGraphNodeParams params{};
  params.type=cudaGraphNodeTypeConditional;
  params.conditional.handle=condition;
  params.conditional.type=cudaGraphCondTypeWhile;
  params.conditional.size=1;
  cudaGraphNode_t node;
  check(cudaGraphAddNode(&node,g,nullptr,0,&params));
  body=params.conditional.phGraph_out[0];
  check(cudaStreamBeginCaptureToGraph(stream,body,nullptr,nullptr,0,cudaStreamCaptureModeGlobal));
  beginWave<<<1,groups,0,stream>>>(d);
#ifdef G5_TILE
  if (d.q[0].tile.base) {
    require(d.boundaries && d.append && d.q[1].tile.base,"tile graph setup");
  } else
#endif
  scatter<<<d.mode==5 ? 128 : 512,128,0,stream>>>(d);
#ifdef G5_STAGE
  if (d.boundaries) boundaries<<<768,128,0,stream>>>(d);
#ifdef G5_DENSE
  if (d.dense) {
    require(d.boundaries && !d.split && d.depth==1,"dense controls");
    if (d.dense==2) denseCharges<2><<<768,128,0,stream>>>(d);
    else denseCharges<3><<<768,128,0,stream>>>(d);
  }
#endif
#endif
#ifdef G5_REGROUP
  if (d.split) {
    charges<-2><<<768,128,0,stream>>>(d);
    charges<-1><<<192,128,0,stream>>>(d);
  } else
#endif
#ifdef G5_LARGE
  charges<-1><<<98304/d.block,d.block,0,stream>>>(d);
  rays<false><<<98304/d.block,d.block,0,stream>>>(d);
#else
  charges<-1><<<d.mode==5 ? 384 : 768,128,0,stream>>>(d);
  rays<false><<<d.mode==5 ? 384 : 768,128,0,stream>>>(d);
#endif
  rays<true><<<256,128,0,stream>>>(d);
#ifdef G5_BRANCH
  auto photons=d;
  require(d.partial && d.mode==8,"parallel accumulation layout");
  photons.partial+=768*128;
#ifdef G5_SPARSE_PHOTONS
  if (flight.mode) {
    require(photons.mode==8 && photons.partial==d.partial+768*128,"photon sum ownership");
    sparsePhotons<<<32,128,0,stream>>>(photons);
    collide<1><<<192,128,0,stream>>>(photons);
    collide<2><<<512,128,0,stream>>>(photons);
    collide<3><<<512,128,0,stream>>>(photons);
    collide<4><<<192,128,0,stream>>>(photons);
  } else
#endif
  categories(photons,stream);
#else
  categories(d,stream);
#endif
  nextWave<<<1,1,0,stream>>>(d,condition);
  check(cudaStreamEndCapture(stream,&body));
#ifdef G5_PERSIST
  if (cacheBytes) cachePlacement(body,d.db,cacheBytes);
#endif
#ifdef G5_BRANCH
  if (d.append && d.boundaries && std::getenv("G5_BRANCH_MODE")) {
    int mode=std::stoi(std::getenv("G5_BRANCH_MODE"));
#ifndef G5_BAND_GRAPH
    require(!d.split,"split branch unavailable");
#endif
    require(mode==1 || mode==2,"parallel mode");
    bool fused=false;
#ifdef G5_TILE
    fused=d.q[0].tile.base!=nullptr;
#endif
#ifdef G5_SPARSE_PHOTONS
    branchFlight(body,mode==2,fused,d.split,flight.mode!=0);
#else
    branchFlight(body,mode==2,fused,d.split);
#endif
  }
#endif
#ifdef G5_REGISTER_STUDY
  if (program) chargeOccupancy(body,d,program);
#elif defined(G5_BURST)
  if (writer.span) burst::install(body,d,writer);
#elif defined(G5_PHOTON_WARP_BUILD)
  if (flight.mode) {
#ifdef G5_LONG_FIT
    reshape(body,d,64);
#endif
    photonwarp::install(body,d,flight,cacheBytes);
#ifdef G5_REFILL_FINE
    require(d.q[0].tile.base && d.q[1].tile.base && d.depth==1 && !d.split,"fine queue configuration");
    std::printf("fine_queue checked=8 depth=1\n");
#endif
#ifdef G5_BREM_WAVE
    bremwave::install(body,d);
#endif
#ifdef G5_GRID_CONFIG
    gridconfig::install(body,d);
#endif
#ifdef G5_SIGNED_STEPS
    signedsteps::install(body,d);
#endif
#ifdef G5_BRANCH_FACES
    frontier::install(body,d);
#endif
  }
#elif defined(G5_LAUNCH_SEARCH)
  if (program) reshape(body,d,program);
#endif
  cudaGraphExec_t exec;
  check(cudaGraphInstantiate(&exec,g,0));
  check(cudaGraphDestroy(g));
  return exec;
}
}
