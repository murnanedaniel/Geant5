// Inside odd, in the optional photonwarp executable only. Keep retry,
// collisions, all charged transport and the seed graph unmodified.
namespace photonwarp {

// Each indexed face fits in two memory sectors. The low bits of tag
// encode a backwards link, a forwards link and the local Z axis. Higher
// bits hold the original material index. The host proves every index.
struct alignas(16) Slab {
  Vec offset;
  double half,width,span,slope;
  int frame;
  unsigned tag;
};
static_assert(sizeof(Slab)==64);
struct GeometryView {
  const Slab* faces;
  const Transform* frames;
#ifdef G5_LANE_SEARCH
  int cadence=4;
#endif
};
struct Audit {
  U64 checked;
  int enabled;
  int* visited;
};
struct Plan {
  GeometryView view;
  Audit* audit;
  int* visited;
  int mode;
};

// Frame IDs intern all nine doubles by bit pattern, including signed
// zero. No tolerances enter the cache key. Recompute the local point
// from the current world position even on a cache hit.
struct Walk {
  Stop s;
  Vec direction,local;
  double initialTime,energy,tau,selector;
  int frame,zeros;
  Opacity opacity;

  __device__ void begin(const GammaTables& t,const Particle& p) {
    Ray ray=getRay(p);
    auto rng=stream(ray,0);
    tau=-log(rng.u());
    if (p.depth[0]>=0) tau=p.depth[0];
    // The second uniform lives in the same private Philox block.
    // It is used only on collision. Retries replay this block as usual.
    selector=rng.u();
    initialTime=ray.time;
    energy=ray.energy;
    direction=ray.dir;
    s={ray.pos,ray.time,0,0,ray.placement,0,0,0};
    zeros=0;
    frame=-1;
    opacity={};
    opacity.interval.set(t,energy);
  }

  __device__ bool inside(GeometryView view,const Slab& a,double tol,double& path,int& to) {
    if (!(a.tag&3u)) return false;
    const auto& rotation=view.frames[a.frame];
    Vec x=translate(a.offset,rotation.direction(s.pos),1.);
    if (frame!=a.frame) {
      frame=a.frame;
      local=rotation.direction(direction);
    }
    bool z=a.tag&4u;
    double w=z ? x.z : x.y;
    double dw=z ? local.z : local.y;
    bool forward=dw>0;
    if (!(a.tag&(1u<<forward)) || fabs(dw)<1.e-5 || fabs(w)>a.half+tol) return false;
    to=s.id+(forward ? 1 : -1);
    const auto& b=view.faces[to];
    double room=a.half-(forward ? w : -w);
    if (fabs(room)<=tol) room=0;
    path=room/fabs(dw);
    Vec end=translate(x,local,path);
    double span=fmin(a.span,b.span)-1.e-6;
    double width=fmin(a.width+a.slope*end.z,b.width+b.slope*end.z)-1.e-6;
    return !(fabs(end.x)>width || fabs(z ? end.y : end.z)>span);
  }

  // Exactly one physical step per call. A failed interior test publishes
  // the last completed boundary for the existing irregular flight kernel.
  __device__ bool advance(const Tables& db,GeometryView view) {
    if (s.id<0) { s.process=hostFlight; return false; }
    const auto& a=view.faces[s.id];
    double distance;
    int to;
    if (!inside(view,a,db.nav.geo.tolerance,distance,to)) {
      s.residual=tau;
      s.zeros=zeros;
      s.process=bins;
      return false;
    }
    int mc=int(a.tag>>3);
    const auto& t=db.model.photon;
    double mu=opacity.lookup(t,mc,energy,3);
    double path=mu>0 ? tau/mu : farAway;
    bool cross=distance<path;
    double step=cross ? distance : path;
    if (!(step>=0 && step<farAway && mu>=0)) { s.process=brokenFlight; return false; }
    zeros=step>0 ? 0 : zeros+1;
    if (zeros>=4) { s.process=hostFlight; return false; }
    s.pos=translate(s.pos,direction,step);
    s.path+=step;
    s.last=step;
    s.time=initialTime+s.path/exact::light;
    ++s.steps;
    if (!cross) {
      s.process=int(t.flight(mc,energy,tau).choose(selector));
      return false;
    }
    ++s.direct;
    s.id=to;
    tau=fmax(0.,tau-step*mu);
    if (s.time>25.5 && s.time-sqrt(dot(s.pos,s.pos))/exact::light>25.5) {
      s.process=lateFlight;
      return false;
    }
    return true;
  }
};

__device__ inline decltype(auto) photon(const Particle* input,int i) {
#ifdef G5_PHOTON_QUEUE
  return photonq::get(input,i);
#else
  return (input[i]);
#endif
}

template<bool Refill>
__global__ void direct(Device d,GeometryView view) {
  int j=d.c->iteration&1;
  int n=d.c->n[j].photon;
  // All lanes of a warp must agree on entry to the refill loop.
  if (!n || __any_sync(0xffffffffu,d.c->failed!=0)) return;
  if (n<0 || n>d.flights.pitch) { fail(d.c,2); return; }
  auto* input=photonInput(d,j);
  int tid=blockIdx.x*blockDim.x+threadIdx.x;
  int stride=blockDim.x*gridDim.x;
  Walk w;
  if constexpr (!Refill) {
    for (int i=tid;i<n;i+=stride) {
      w.begin(d.db.model.photon,photon(input,i));
      while (w.advance(d.db,view)) {}
      enqueue(d.flights,i,w.s);
    }
  } else {
    // Warp r owns stripe r of every grid stride. Finished lanes claim
    // contiguous ordinals by ballot, with no global counter. Live lanes
    // keep their optical depth, frame and eight material opacities.
    constexpr unsigned all=0xffffffffu;
    int lane=tid%32;
    int base=tid-lane;
    int count=(n/stride)*32+min(32,max(0,n%stride-base));
    int next=0,index=0;
    bool live=false;
    while (true) {
      unsigned vacant=__ballot_sync(all,!live);
      if (next>=count && vacant==all) break;
      if (next<count && vacant) {
        int pick=next+__popc(vacant&((1u<<lane)-1));
        if (!live && pick<count) {
          index=base+(pick/32)*stride+pick%32;
          w.begin(d.db.model.photon,photon(input,index));
          live=true;
        }
        next+=__popc(vacant);
      }
      if (live) {
        // Amortize each refill vote over a fixed number of exact planes.
#ifdef G5_LANE_SEARCH
        const int quota=view.cadence;
#else
        constexpr int quota=4;
#endif
#pragma unroll 1
        for (int k=0;k<quota;++k) {
          if (!w.advance(d.db,view)) {
            enqueue(d.flights,index,w.s);
            live=false;
            break;
          }
        }
      }
    }
  }
}

// Do not compare padding. All dynamic flight fields, including the
// residual and zero-step run length on an interrupted flight, are checked.
__device__ bool identical(const Stop& a,const Stop& b) {
  return a.id==b.id && a.process==b.process && a.steps==b.steps && a.direct==b.direct &&
         a.zeros==b.zeros &&
         __double_as_longlong(a.pos.x)==__double_as_longlong(b.pos.x) &&
         __double_as_longlong(a.pos.y)==__double_as_longlong(b.pos.y) &&
         __double_as_longlong(a.pos.z)==__double_as_longlong(b.pos.z) &&
         __double_as_longlong(a.time)==__double_as_longlong(b.time) &&
         __double_as_longlong(a.path)==__double_as_longlong(b.path) &&
         __double_as_longlong(a.last)==__double_as_longlong(b.last) &&
         __double_as_longlong(a.residual)==__double_as_longlong(b.residual);
}
__global__ void shadow(Device d,Audit* audit) {
  if (!audit->enabled) return;
  int j=d.c->iteration&1;
  int n=d.c->n[j].photon;
  if (n<=0 || n>d.flights.pitch || d.c->failed) return;
  if (!blockIdx.x && !threadIdx.x) {
    int total=0;
    for (int k=0;k<=bins;++k) total+=d.flights.sizes[k];
    if (total!=n) fail(d.c,536870912);
    audit->checked+=n;
  }
  auto* input=photonInput(d,j);
  for (int i=blockIdx.x*blockDim.x+threadIdx.x;i<n;i+=blockDim.x*gridDim.x) {
    // Flatten the process queues independently of the lane scheduler.
    // Equal total size plus unique, in-range owners proves coverage.
    int ordinal=i,category=0;
    for (;category<=bins;++category) {
      int size=d.flights.sizes[category];
      if (ordinal<size) break;
      ordinal-=size;
    }
    if (category>bins || ordinal<0 || ordinal>=d.flights.pitch) {
      fail(d.c,536870912);
      continue;
    }
    int k=d.flights.order[category*d.flights.pitch+ordinal];
    int stamp=d.c->iteration+1;
    if (k<0 || k>=n || d.flights.stop[k].process!=category ||
        atomicExch(audit->visited+k,stamp)==stamp) {
      fail(d.c,536870912);
      continue;
    }
    const auto& p=photon(input,i);
    Stop ref=fly<false,true>(d.db,getRay(p),&d.c->failed,p.depth[0],d.search);
    const auto& got=d.flights.stop[i];
    if (!identical(ref,got) && !(atomicOr(&d.c->failed,536870912)&536870912)) {
      printf("photon_warp_mismatch event=%llu track=%llu input=%d process=%d/%d stop=%d/%d steps=%d/%d path=%.17g/%.17g\n",
             U64(p.id.event),U64(p.id.track),i,ref.process,got.process,ref.id,got.id,
             ref.steps,got.steps,ref.path,got.path);
    }
  }
}

Plan plan(const Device& d,int rank) {
  const char* option=std::getenv("G5_PHOTON_WARP");
  if (!option || !std::strcmp(option,"0")) return {};
  require(!std::strcmp(option,"1") || !std::strcmp(option,"2"),"G5_PHOTON_WARP must be 0, 1 or 2");
  require(d.db.nodeBytes && d.db.nodeBytes%sizeof(Node)==0 && d.db.optical==3 && d.flights.pitch==slots &&
          d.search==1 && d.resume && d.append && d.mode==8,"photon warp control mismatch");
#ifdef G5_PHOTON_QUEUE
  require(d.q[0].tile.base && d.q[1].tile.base && d.append,"photon queue configuration");
  std::printf("photon_queue rank=%d bytes=%zu control=%zu\n",rank,
              sizeof(photonq::Slab)/photonq::width,sizeof(Particle));
#endif
  int n=d.db.nodeBytes/sizeof(Node);
  std::vector<Node> nodes(n);
  std::vector<Link> links(n);
  check(cudaMemcpy(nodes.data(),d.db.nav.geo.nodes,d.db.nodeBytes,cudaMemcpyDeviceToHost));
  check(cudaMemcpy(links.data(),d.db.nav.links,n*sizeof(Link),cudaMemcpyDeviceToHost));
  using Bits=std::array<U64,9>;
  static_assert(sizeof(Bits)==sizeof(Transform::basis));
  std::map<Bits,int> seen;
  std::vector<Transform> frames;
  std::vector<Slab> faces(n);
  int paths=0;
  for (int i=0;i<n;++i) {
    const auto& v=links[i];
    const auto& t=nodes[i].local;
    unsigned mask=0;
    for (int side=0;side<2;++side) {
      int j=v.next[side];
      if (j<0) continue;
      require(j==i+2*side-1 && j<n && links[j].next[1-side]==i,"photon warp nonlocal link");
      mask|=1u<<side;
      ++paths;
    }
    int frame=-1;
    unsigned tag=0;
    if (mask) {
      int mc=nodes[i].couple;
      require((v.axis==1 || v.axis==2) && (mc==0 || mc==1 || (mc>=11 && mc<=16)),
              "photon warp axis or material");
      Bits key;
      std::memcpy(key.data(),t.basis,sizeof(key));
      auto entry=seen.emplace(key,int(frames.size()));
      if (entry.second) frames.push_back(t);
      frame=entry.first->second;
      require(!std::memcmp(frames[frame].basis,t.basis,sizeof(key)),"changed photon frame");
      tag=(unsigned(mc)<<3)|(unsigned(v.axis==2)<<2)|mask;
    }
    faces[i]={t.offset,v.half,v.width,v.span,v.slope,frame,tag};
  }
  require(paths>0 && !frames.empty(),"empty photon stack map");
  Plan p{{upload(faces),upload(frames)},allocate<Audit>(1),allocate<int>(slots),option[0]-'0'};
  check(cudaStreamSynchronize(nullptr));
  std::printf("photon_map rank=%d mode=%d placements=%d frames=%zu directed=%d bytes=%zu\n",
              rank,p.mode,n,frames.size(),paths,n*sizeof(Slab)+frames.size()*sizeof(Transform));
  return p;
}

// The original graph has already passed its branch-order checks. Keep
// that topology, replace only the direct node, and require the shadow
// to finish before retry can overwrite any interrupted flight records.
void install(cudaGraph_t body,Device d,Plan p,size_t cacheBytes) {
  size_t count=0;
  check(cudaGraphGetNodes(body,nullptr,&count));
  std::vector<cudaGraphNode_t> nodes(count);
  check(cudaGraphGetNodes(body,nodes.data(),&count));
  cudaGraphNode_t first=nullptr,retry=nullptr;
  for (auto node:nodes) {
    cudaKernelNodeParams info{};
    check(cudaGraphKernelNodeGetParams(node,&info));
    if (info.func==reinterpret_cast<void*>(rays<false>)) {
      require(!first,"duplicate direct node");
      first=node;
    }
    if (info.func==reinterpret_cast<void*>(rays<true>)) {
      require(!retry,"duplicate edge node");
      retry=node;
    }
  }
  require(first && retry,"missing photon flight nodes");
  size_t n=1;
  cudaGraphNode_t next=nullptr;
  check(cudaGraphNodeGetDependentNodes(first,&next,&n));
  require(n==1 && next==retry,"unexpected photon graph edge");
  cudaKernelNodeParams params{};
  void* args[]={&d,&p.view};
  params.func=p.mode==1 ? reinterpret_cast<void*>(direct<false>) : reinterpret_cast<void*>(direct<true>);
  params.kernelParams=args;
  params.blockDim=dim3(128);
  params.gridDim=dim3(p.mode==1 ? 768 : 432);
#ifdef G5_LANE_SEARCH
  const char* setting=std::getenv("G5_LANE_PROGRAM");
  require(setting && p.mode==2,"expected a warp refill program");
  const int code=std::stoi(setting);
  require(code>=0 && code<64,"invalid lane program");
  const int steps[]={4,2,1,8},width[]={128,96,64,160};
  p.view.cadence=steps[code&3];
  const int threads=width[(code>>2)&3];
  int device,active=0;
  check(cudaGetDevice(&device));
  cudaDeviceProp prop{};
  check(cudaGetDeviceProperties(&prop,device));
  check(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&active,direct<true>,threads,0));
  require(threads%32==0 && active>0 && prop.warpSize==32,"unsupported refill launch");
  const int blocks[]={432,active*prop.multiProcessorCount,
                      2*active*prop.multiProcessorCount,2*prop.multiProcessorCount};
  params.blockDim=dim3(threads);
  params.gridDim=dim3(blocks[code>>4]);
  require(params.gridDim.x*params.blockDim.x<slots,"photon launch extent");
  std::printf("lane_program code=%d threads=%d blocks=%u active=%d period=%d\n",
              code,threads,params.gridDim.x,active,p.view.cadence);
#endif
  check(cudaGraphKernelNodeSetParams(first,&params));
  cudaKernelNodeParams actual{};
  check(cudaGraphKernelNodeGetParams(first,&actual));
  require(actual.func==params.func && actual.gridDim.x==params.gridDim.x && actual.blockDim.x==params.blockDim.x,
          "photon warp kernel replacement");
#ifdef G5_LANE_SEARCH
  GeometryView stored;
  require(actual.kernelParams && actual.kernelParams[1],"missing photon kernel view");
  std::memcpy(&stored,actual.kernelParams[1],sizeof stored);
  require(stored.faces==p.view.faces && stored.frames==p.view.frames &&
          stored.cadence==p.view.cadence,"wrong photon refill interval");
#endif
  if (cacheBytes) {
    cudaKernelNodeAttrValue attr{};
    auto& window=attr.accessPolicyWindow;
    window.base_ptr=const_cast<Slab*>(p.view.faces);
    window.num_bytes=(d.db.nodeBytes/sizeof(Node))*sizeof(Slab);
    require(window.num_bytes<=cacheBytes,"photon warp cache window");
    window.hitRatio=1.f;
    window.hitProp=cudaAccessPropertyPersisting;
    window.missProp=cudaAccessPropertyNormal;
    check(cudaGraphKernelNodeSetAttribute(first,cudaKernelNodeAttributeAccessPolicyWindow,&attr));
    cudaKernelNodeAttrValue got{};
    check(cudaGraphKernelNodeGetAttribute(first,cudaKernelNodeAttributeAccessPolicyWindow,&got));
    require(got.accessPolicyWindow.base_ptr==window.base_ptr &&
            got.accessPolicyWindow.num_bytes==window.num_bytes,"photon warp cache mismatch");
  }
  cudaKernelNodeParams test{};
  void* testArgs[]={&d,&p.audit};
  test.func=reinterpret_cast<void*>(shadow);
  test.gridDim=dim3(256);
  test.blockDim=dim3(128);
  test.kernelParams=testArgs;
  cudaGraphNode_t compare;
  check(cudaGraphAddKernelNode(&compare,body,&first,1,&test));
  check(cudaGraphRemoveDependencies(body,&first,&retry,1));
  check(cudaGraphAddDependencies(body,&compare,&retry,1));
  cudaFuncAttributes resources{};
  if (p.mode==1) check(cudaFuncGetAttributes(&resources,direct<false>));
  else check(cudaFuncGetAttributes(&resources,direct<true>));
  std::printf("photon_kernel mode=%d blocks=%u registers=%d local=%zu\n",
              p.mode,params.gridDim.x,resources.numRegs,resources.localSizeBytes);
}

// All writes to the audit flag occur outside active graph launches.
// No graph mutation between preflight and timing. The disabled shadow
// still incurs its launch and first flag load in the measured interval.
void start(Plan p) {
  check(cudaMemset(p.visited,0,slots*sizeof(int)));
  Audit state{0,1,p.visited};
  check(cudaMemcpy(p.audit,&state,sizeof(state),cudaMemcpyHostToDevice));
  check(cudaStreamSynchronize(nullptr));
}
void finishCheck(Plan p,int rank,int part,const Counters& result) {
  Audit state{};
  check(cudaMemcpy(&state,p.audit,sizeof(state),cudaMemcpyDeviceToHost));
  require(state.enabled && state.checked && state.checked==result.photon && !result.failed,
          "incomplete direct flight shadow");
  check(cudaMemset(p.audit,0,sizeof(state)));
  check(cudaStreamSynchronize(nullptr));
  std::printf("photon_verified rank=%d part=%d mode=%d flights=%llu planes=%llu\n",
              rank,part,p.mode,state.checked,result.planes);
}
} // namespace photonwarp
