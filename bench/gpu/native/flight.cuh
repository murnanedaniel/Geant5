#pragma once
#include "adjacent.hh"
#ifdef G5_EDGE
#include "edge.cuh"
#endif
#include "../shower/load.cuh"
#ifdef G5_PLATE_RANGE
#include "stack_range.cuh"
#endif

#ifdef G5_SHARED_PHYSICS
#define G5_SAMPLER __device__ __noinline__
#else
#define G5_SAMPLER __device__ inline
#endif
namespace odd {
struct Tables {
  Models model;
  Navigator nav;
#if defined(G5_PERSIST) || defined(G5_BRANCH_TAGS)
  size_t nodeBytes{};
#endif
#ifdef G5_REUSE
  int optical;
#endif
};
struct Stop {
  Vec pos;
  double time,path,last;
  int id,process,steps,direct;
#ifdef G5_RESUME
  double residual;
  int zeros;
#endif
#ifdef G5_GRAPH
  int before;
#endif
};
enum { outsideFlight=0, lateFlight=7, hostFlight=8, brokenFlight=9, bins=10 };
struct Work {
  Stop* stop;
  int* order;
  int* sizes;
  int pitch;
};
__device__ inline void enqueue(Work w,int i,Stop s) {
  w.stop[i]=s;
  unsigned active=__activemask();
  unsigned group=__match_any_sync(active,s.process);
  int leader=__ffs(group)-1;
  int lane=threadIdx.x&31;
  int base=0;
  if (lane==leader) base=atomicAdd(w.sizes+s.process,__popc(group));
  int slot=__shfl_sync(group,base,leader)+__popc(group&((1u<<lane)-1));
  w.order[s.process*w.pitch+slot]=i;
}
// The first Philox block supplies the free path and process selector.
// The collision starts with the next block, independent of execution order.
__device__ inline g5c::Rng stream(Ray r,unsigned block) {
  return {unsigned(r.event),unsigned(r.track),block,unsigned(r.serial),4,{},0};
}
__device__ inline double rate(const GammaTables& t,int medium,double energy) {
  auto& mat=t.materials[medium];
  int k=energy<t.lowBoundary ? 0 : energy<t.pairBoundary ? 2 : energy<t.highBoundary ? 6 : 10;
  double result=mat.densityScale*mat.general[k].evaluate(t.knots,energy);
  return k ? result : t.photoRate(mat,energy)+result;
}

#ifdef G5_REUSE
#include "reuse.cuh"
#endif

template<bool Validate,bool FastOnly=false>
G5_SAMPLER Stop fly(const Tables& db,Ray ray,int* errors,double residual=-1,int search=0,const Stop* previous=nullptr) {
  auto rng=stream(ray,0);
  double tau=-log(rng.u());
  if (residual>=0) tau=residual;
  Stop s{ray.pos,ray.time,0,0,ray.placement,0,0,0};
  if (s.id<0) { s.process=hostFlight; return s; }
  int zeros=0;
#ifdef G5_REUSE
  Opacity opacity{};
  if (db.optical&1) opacity.interval.set(db.model.photon,ray.energy);
#endif
#ifdef G5_RESUME
  if (previous) {
    s=*previous;
    s.process=outsideFlight;
    tau=s.residual;
    zeros=s.zeros;
  }
#endif
  for (;;) {
    Crossing face{};
    bool interior=db.nav.interior(s.id,s.pos,ray.dir,face);
    if (!interior) {
      if constexpr (FastOnly) {
#ifdef G5_RESUME
        s.residual=tau;
        s.zeros=zeros;
#endif
        s.process=bins;
        return s;
      }
#ifdef G5_EDGE
      if (search) {
        face=Edge{db.nav.geo}.next(s.id,s.pos,ray.dir);
        if (search==2) {
          auto reference=db.nav.geo.next(s.id,s.pos,ray.dir);
          if (reference.destination!=face.destination || reference.distance!=face.distance)
            atomicOr(errors,65536);
        }
      } else
#endif
      face=db.nav.geo.next(s.id,s.pos,ray.dir);
    }
    else if constexpr (Validate) {
      auto check=db.nav.geo.next(s.id,s.pos,ray.dir);
      if (check.distance!=face.distance || check.destination!=face.destination)
        atomicAdd(errors,1);
    }
    if (face.destination==askHost) { s.process=hostFlight; break; }
    const auto& t=db.model.photon;
    int mc=db.nav.geo.nodes[s.id].couple;
#ifdef G5_REUSE
    double mu=opacity.lookup(t,mc,ray.energy,db.optical);
    if (search==2 && __double_as_longlong(mu)!=__double_as_longlong(t.flight(mc,ray.energy,tau).opacity))
      atomicOr(errors,16777216);
#else
    double mu=rate(t,mc,ray.energy);
#endif
    if constexpr (Validate) {
      double reference=t.flight(mc,ray.energy,tau).opacity;
      if (mu!=reference) atomicAdd(errors+1,1);
    }
    double path=mu>0 ? tau/mu : farAway;
    bool cross=face.distance<path;
    double step=cross ? face.distance : path;
    if (!(step>=0 && step<farAway && mu>=0)) { s.process=brokenFlight; break; }
    zeros=step>0 ? 0 : zeros+1;
    if (zeros>=4) { s.process=hostFlight; break; }
    s.pos=translate(s.pos,ray.dir,step);
    s.path+=step;
    s.last=step;
#ifdef G5_GRAPH
    s.before=s.id;
#endif
    s.time=ray.time+s.path/exact::light;
    ++s.steps;
    if (!cross) {
      s.process=int(t.flight(mc,ray.energy,tau).choose(rng.u()));
      break;
    }
    if (interior) ++s.direct;
    s.id=face.destination;
    tau=fmax(0.,tau-step*mu);
    if (s.id<0) break;
    if (s.time>25.5 && s.time-sqrt(dot(s.pos,s.pos))/exact::light>25.5) {
      s.process=lateFlight;
      break;
    }
  }
  return s;
}

template<bool Validate>
__global__ void propagate(Tables db,const Ray* input,int n,Work w,int* errors) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if (i<n) enqueue(w,i,fly<Validate>(db,input[i],errors));
}
template<bool Retry>
__global__ void separate(Tables db,const Ray* input,int n,Work w) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if constexpr (Retry) {
    if (i>=w.sizes[bins]) return;
    i=w.order[bins*w.pitch+i];
  } else if (i>=n) return;
  enqueue(w,i,fly<false,!Retry>(db,input[i],nullptr));
}

inline void trace(Tables db,const Ray* input,int n,Work w,bool split) {
  check(cudaMemsetAsync(w.sizes,0,(bins+1)*sizeof(int)));
  if (split) {
    separate<false><<<(n+127)/128,128>>>(db,input,n,w);
    separate<true><<<(n+127)/128,128>>>(db,input,n,w);
  } else propagate<false><<<(n+127)/128,128>>>(db,input,n,w,nullptr);
}
__device__ inline Particle state(Ray r,Stop s) {
  Particle a{};
  a.id={unsigned(r.event),unsigned(r.track),0,unsigned(r.track),22,0};
  a.direction=r.dir; a.position=s.pos; a.timeNs=s.time;
  a.kineticMeV=r.energy; a.weight=1;
  a.placement=s.id; a.step=r.serial;
  a.depth[0]=-1;
  return a;
}

template<int Kind>
G5_SAMPLER Outcome finish(Models& model,Ray r,Stop s) {
  Particle a=state(r,s);
  Outcome o{};
  o.next=a;
  o.path=o.geometric=s.path;
  o.next.step+=s.steps;
  o.next.boundary=false;
  o.next.nextRandomBlock=1;
  if constexpr (Kind==0 || Kind>=lateFlight) {
    o.process=1091;
    if constexpr (Kind==0) o.transfer=Transfer::leave;
    if constexpr (Kind==lateFlight) o.late=true;
    if constexpr (Kind==hostFlight) o.transfer=Transfer::ambiguous;
    if constexpr (Kind==brokenFlight) o.transfer=Transfer::invalid;
    o.next.boundary=s.steps>0;
  } else {
    auto random=stream(r,1);
    G4HepEmRandomEngine engine(&random);
    samplePhoton(model,a,o,Process(Kind),engine);
    o.next.nextRandomBlock=random.c0;
    o.draws=2+random.draws;
    o.late=s.time>25.5 && s.time-sqrt(dot(s.pos,s.pos))/exact::light>25.5;
  }
  return o;
}
template<int Kind>
__global__ void apply(Models m,const Ray* input,Work w,Outcome* out) {
  int slot=blockIdx.x*blockDim.x+threadIdx.x;
  if (slot>=w.sizes[Kind]) return;
  int i=w.order[Kind*w.pitch+slot];
  out[i]=finish<Kind>(m,input[i],w.stop[i]);
}
template<int K=0> void finishAll(Models m,const Ray* in,Work work,int n,Outcome* out) {
  apply<K><<<(n+127)/128,128>>>(m,in,work,out);
  if constexpr(K+1<bins) finishAll<K+1>(m,in,work,n,out);
}

inline Tables init(const fs::path& root) {
  auto path=root/"geo-63090933/geometry.bin";
#ifdef G5_REUSE
  verifyGrid(path);
#endif
  auto model=importModels(root/"cpu-63085096",path,root/"align-63089643.out");
  std::ifstream f(path,std::ios::binary);
  auto h=take<Header>(f,1)[0];
  auto nodes=take<Node>(f,h.nodes);
  auto faces=take<Face>(f,h.faces);
#ifdef G5_EDGE
  verifyStacks(nodes,faces);
#endif
  auto links=neighbors(nodes,faces,h.tolerance/2);
#ifdef G5_PLATE_RANGE
  loadPlate(root,model,nodes);
#endif
  Geometry host{nodes.data(),faces.data(),h.roots,h.tolerance/2};
  int checked=0;
  for (int i=0;i<h.nodes;++i) for (int k=0;k<2;++k) {
    int j=links[i].next[k];
    if (j<0) continue;
    require(links[j].next[1-k]==i,"asymmetric neighbors");
    auto& a=nodes[i];
    Vec origin=a.local.world({});
    Vec step=links[i].axis==2 ? Vec{0,0,1} : Vec{0,1,0};
    auto dir=translate(a.local.world(step),origin,-1);
    if (!k) dir={-dir.x,-dir.y,-dir.z};
    auto ref=host.next(i,origin,dir);
    require(ref.destination==j && std::abs(ref.distance-links[i].half)<1.e-8,"wrong face");
    ++checked;
  }
  std::cout<<"directed_links "<<checked<<std::endl;
  require(checked>0,"empty links");
  Tables db{model,{model.geometry,upload(links)}};
#if defined(G5_PERSIST) || defined(G5_BRANCH_TAGS)
  db.nodeBytes=nodes.size()*sizeof(Node);
#endif
  return db;
}
}
