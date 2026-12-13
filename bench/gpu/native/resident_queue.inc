// Included inside odd, for fresh_delivery only. A single cooperative
// launch owns one input bank until both species and all retries drain.
namespace resident {
constexpr int threads=128;
constexpr int warps=threads/32;
constexpr unsigned full=0xffffffffu;
static_assert(groups==1024 && bins==10 && tallySize%threads==0);
enum { navigation, retry, sampling, stop };

// A warp initially owns its rank. The first workers to finish steal
// subsequent tiles. No atomic requests at all for short queues.
struct Tickets {
  int* cursor;
  int size;
  int ticket;
  __device__ Tickets(int* head,int count)
      : cursor(head),size(count),ticket(blockIdx.x*warps+threadIdx.x/32) {}
  __device__ void advance() {
    if (size<=gridDim.x*warps) {
      ticket=size;
      return;
    }
    int next=0;
    if (threadIdx.x%32==0) next=atomicAdd(cursor,1);
    ticket=__shfl_sync(full,next,0);
  }
};
__device__ inline int tiles(int n) { return (n+31)/32; }

// Block zero publishes one immutable dispatch plan per wave. Replace
// the *current* histogram by its exclusive prefix. Nobody appends there
// until the next wave, when it is cleared as the new target. This frees
// the graph's d.start scratch for queue heads and the common stop flag.
__device__ inline void publish(Device& d,int wave) {
  const int t=threadIdx.x,lane=t%32,warp=t/32,j=wave&1;
  auto* c=d.c;
  auto& n=c->n[j];
  auto& dst=c->n[1-j];
  constexpr int span=groups/threads;
  int count[span],sum=0;
#pragma unroll
  for (int k=0;k<span;++k) {
    count[k]=n.group[t*span+k];
    sum+=count[k];
    dst.group[t*span+k]=0;
  }
  int inclusive=sum;
#pragma unroll
  for (int stride=1;stride<32;stride*=2) {
    int v=__shfl_up_sync(full,inclusive,stride);
    if (lane>=stride) inclusive+=v;
  }
  __shared__ int totals[warps];
  if (lane==31) totals[warp]=inclusive;
  __syncthreads();
  int base=inclusive-sum,total=0;
#pragma unroll
  for (int w=0;w<warps;++w) {
    if (w<warp) base+=totals[w];
    total+=totals[w];
  }
#pragma unroll
  for (int k=0;k<span;++k) {
    n.group[t*span+k]=base;
    base+=count[k];
  }
  if (t<stop) d.start[t]=gridDim.x*warps;
  if (t<bins) d.flights.sizes[t]=0;
  if (t==0) {
    if (wave) {
      int waiting=d.flights.sizes[bins];
      c->held=defer(d,dst.photon,waiting) ? c->held+waiting : 0;
    }
    d.flights.sizes[bins]=0;
    c->iteration=wave;
    if (total!=n.charged) fail(c,1024);
    d.start[stop]=c->failed || !(n.charged || n.photon || c->held);
    c->peak=max(c->peak,n.charged+n.photon);
    c->carry=n.charged>=8192 && n.photon<d.threshold ? n.photon : 0;
    c->read=c->write;
    if (!c->carry) c->write^=1;
    dst.charged=0;
    dst.photon=c->carry;
    n.photon-=c->carry;
    c->charged+=n.charged;
    c->photon+=n.photon;
    if (!d.start[stop]) c->small+=n.charged+n.photon<1024;
  }
}

// Long flights go first. Idle warps can switch immediately to preparing
// charged crossings and a material, sign and energy permutation.
__device__ inline void navigate(Device& d,int j,int nc,int np,bool fused) {
  auto& q=d.q[j];
  auto* input=photonInput(d,j);
  int rays=tiles(np);
  int lane=threadIdx.x%32;
  for (Tickets a(d.start+navigation,rays+tiles(nc));a.ticket<a.size;a.advance()) {
    int i=a.ticket*32+lane;
    if (a.ticket<rays) {
      if (i<np) {
        const auto& p=input[i];
        enqueue(d.flights,i,fly<false,true>(d.db,getRay(p),&d.c->failed,p.depth[0],d.search));
      }
    } else {
      i-=rays*32;
      if (i<nc) {
        int2 pos=q.offsets[i];
        d.perm[d.c->n[j].group[pos.x]+pos.y]=i;
        if (!fused) {
          auto p=q.read(i).particle;
          ChargedNavigator nav{d.db.nav,d.leaf,&d.c->failed,d.planes,nullptr};
          if (!p.atRest) d.boundaries[i]=nav.next(p.placement,p.position,p.direction);
        }
      }
    }
  }
}

// The fast pass never writes the pending bank. A held ray retains its
// original input and its exact optical depth at the last interior face.
__device__ inline void retryTile(Device& d,int j,int np,int waiting,bool hold,int k) {
  auto w=d.flights;
  int held=d.c->held;
  if (k>=waiting+(hold ? 0 : held)) return;
  auto* input=photonInput(d,j);
  int i;
  if (k<waiting) i=w.order[bins*w.pitch+k];
  else {
    i=np+k-waiting;
    input[i]=d.pending[k-waiting];
    w.stop[i]=d.paused[k-waiting];
  }
  if (hold) {
    d.pending[held+k]=input[i];
    d.paused[held+k]=w.stop[i];
  } else {
    const auto& p=input[i];
    enqueue(w,i,fly<false,false>(d.db,getRay(p),&d.c->failed,p.depth[0],d.search,w.stop+i));
  }
}

__device__ inline void chargedTile(Device& d,int j,int k,int count,bool fused) {
  if (k>=count) return;
  int i=d.perm[k];
  auto t=d.q[j].read(i);
  auto p=t.particle;
  unsigned zeros=t.zero;
  int limit=count<8192 ? d.tail : d.depth;
  for (int step=0;;++step) {
    auto cached=step || fused ? nullptr : d.boundaries+i;
    auto r=transportCharge<-1>(d.db,p,d.leaf,&d.c->failed,d.planes,cached);
    zeros=r.geometric==0 && !p.atRest ? zeros+1 : 0;
    if (!close(d,p,r,zeros,p.position,p.placement,r.path,step+1<limit)) {
      if (step) atomicAdd(&d.c->charged,U64(step));
      break;
    }
    p=r.next;
  }
}

// Keep the original category specializations and share the commit path.
// Each warp receives exactly one category, including its last partial tile.
template<int K=0>
__device__ inline Outcome dispatch(Models& model,Ray ray,Stop point,int category) {
  if constexpr (K+1<bins) {
    if (category!=K) return dispatch<K+1>(model,ray,point,category);
  }
  return finish<K>(model,ray,point);
}
__device__ inline void collisionTile(Device& d,int j,int tile) {
  auto w=d.flights;
  int lane=threadIdx.x%32;
  int category=0;
  for (;category<bins;++category) {
    int count=tiles(w.sizes[category]);
    if (tile<count) break;
    tile-=count;
  }
  if (category==bins) return;
  int k=tile*32+lane;
  U64 planes=0;
  if (k<w.sizes[category]) {
    int i=w.order[category*w.pitch+k];
    auto p=photonInput(d,j)[i];
    auto s=w.stop[i];
    auto r=dispatch(d.db.model,getRay(p),s,category);
    r.next.id=p.id;
    r.next.step=p.step+s.steps;
    r.next.weight=p.weight;
    r.next.polarization=p.polarization;
    r.next.source=p.source;
    planes=U64(s.steps-(s.id>=0 && category>0 && category<lateFlight));
    Vec pre=translate(s.pos,p.direction,-s.last);
    close(d,p,r,0,pre,s.id,s.last);
  }
#pragma unroll
  for (int step=16;step;step/=2) planes+=__shfl_down_sync(full,planes,step);
  if (!lane) atomicAdd(&d.c->planes,planes);
}

__global__ void __launch_bounds__(threads,2) pump(Device d,bool fused) {
  auto grid=cooperative_groups::this_grid();
  for (int wave=0;;++wave) {
    if (!blockIdx.x) publish(d,wave);
    grid.sync();
    // All workers see the same flag. Failures raised during a phase
    // reach the next publication together, never a partial grid exit.
    if (d.start[stop]) break;
    int j=wave&1;
    int nc=d.c->n[j].charged,np=d.c->n[j].photon;
    navigate(d,j,nc,np,fused);
    grid.sync();
    int waiting=d.flights.sizes[bins];
    bool hold=defer(d,np,waiting);
    int held=d.c->held;
    if ((hold && held+waiting>32768) || (!hold && np+held>slots)) {
      if (!blockIdx.x && !threadIdx.x) fail(d.c,131072);
      grid.sync();
      break;
    }

    // Slow retries and charged sampling touch disjoint inputs. Let the
    // first idle warps take up to one grid of charged tiles while the
    // edge workers finish. The rest share a queue with the collisions.
    int edges=tiles(waiting+(hold ? 0 : held));
    int early=edges && !hold ? min(tiles(nc),int(gridDim.x)*warps) : 0;
#pragma unroll 1
    for (int phase=edges ? retry : sampling;phase<=sampling;++phase) {
      int photons=edges,first=0,last=early;
      if (phase==sampling) {
        first=early;
        last=tiles(nc);
        photons=0;
        if (np || (!hold && held)) {
#pragma unroll
          for (int k=0;k<bins;++k) photons+=tiles(d.flights.sizes[k]);
        }
      }
      for (Tickets a(d.start+phase,photons+last-first);a.ticket<a.size;a.advance()) {
        int lane=threadIdx.x%32;
        if (a.ticket>=photons) chargedTile(d,j,32*(first+a.ticket-photons)+lane,nc,fused);
        else if (phase==retry) retryTile(d,j,np,waiting,hold,32*a.ticket+lane);
        else collisionTile(d,j,a.ticket);
      }
      grid.sync();
    }
  }
}

int parseMode(const char* s) {
  require(!std::strcmp(s,"0") || !std::strcmp(s,"1") || !std::strcmp(s,"2"),
          "G5_RESIDENT_QUEUE must be 0, 1 or 2");
  return s[0]-'0';
}

// Keep the outer pipeline (seed, timing events, reduction, score, DMA)
// intact. Replace only the body graph in each scored slot. The runtime
// occupancy limit and the tally array both bound the cooperative grid.
cudaGraphExec_t makeGraph(Device d,int rank,int mode) {
  require(d.mode==8 && d.resume && d.append && d.depth==1 && !d.split &&
          d.partial && d.pending && d.paused && d.boundaries && d.hits &&
          d.q[0].tile.base && d.q[1].tile.base && d.flights.pitch==slots &&
          d.wire.birth && d.wire.end && d.wire.polar,"resident layout");
  cudaDeviceProp prop{};
  check(cudaGetDeviceProperties(&prop,rank));
  require(prop.cooperativeLaunch && prop.warpSize==32,"cooperative grid unavailable");
  int residentBlocks=0;
  check(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&residentBlocks,pump,threads,0));
  const int blocks=std::min(int(tallySize/threads),residentBlocks*prop.multiProcessorCount);
  require(blocks>0,"resident occupancy");
  cudaFuncAttributes attr{};
  check(cudaFuncGetAttributes(&attr,pump));
  std::printf("resident_grid rank=%d mode=%d blocks=%d threads=%d registers=%d local=%zu\n",
              rank,mode,blocks,threads,attr.numRegs,attr.localSizeBytes);
  bool fused=mode==2;
  cudaGraph_t body;
  check(cudaGraphCreate(&body,0));
  cudaKernelNodeParams params{};
  void* args[]={&d,&fused};
  params.func=reinterpret_cast<void*>(pump);
  params.gridDim=dim3(blocks);
  params.blockDim=dim3(threads);
  params.kernelParams=args;
  cudaGraphNode_t node;
  check(cudaGraphAddKernelNode(&node,body,nullptr,0,&params));
  cudaKernelNodeAttrValue launch{};
  launch.cooperative=1;
  check(cudaGraphKernelNodeSetAttribute(node,cudaKernelNodeAttributeCooperative,&launch));
  if (std::getenv("G5_PERSIST_NODES")) cachePlacement(body,d.db,d.db.nodeBytes);
  cudaKernelNodeAttrValue applied{};
  check(cudaGraphKernelNodeGetAttribute(node,cudaKernelNodeAttributeCooperative,&applied));
  require(applied.cooperative,"cooperative graph attribute");
  cudaGraphExec_t exec;
  check(cudaGraphInstantiate(&exec,body,0));
  check(cudaGraphDestroy(body));
  return exec;
}

void compareCells(Cell* a,Cell* b,int count) {
  auto order=[](const Cell& x,const Cell& y) { return x.first<y.first; };
  std::sort(a,a+count,order);
  std::sort(b,b+count,order);
  for (int i=0;i<count;++i) {
    auto& x=a[i];
    auto& y=b[i];
    require(x.first==y.first && x.count==y.count && x.event==y.event && x.id==y.id &&
            x.collection==y.collection && cost::bits(x.energyGeV,y.energyGeV),"resident cell changed");
  }
}

// Source indexes depend on atomic reservation order. Verify the identity
// reached by every return link before the keyed particle comparison.
void checkSources(Pipe& gpu,const Download& x) {
  auto* roots=gpu.prepareInput(x.part);
  for (int i=0;i<x.n.back;++i) {
    const auto& p=x.back.ptr[i].particle;
    int index=p.source;
    require(index>=-gpu.n && index<x.n.children,"resident return source");
    const auto& owner=index<0 ? roots[-1-index].id : x.born->ptr[index].id;
    require(cost::bits(owner,p.id),"resident return link");
  }
}

void verify(Pipe& gpu,int part,int mode) {
  int j=part%2;
  auto& b=gpu.buffer[j];
  auto& other=gpu.buffer[1-j];
  // The independent control always writes full records to slot zero.
  gpu.out.rows=gpu.buffer[0].hits;
  gpu.out.table=gpu.buffer[0].cells;
  gpu.launch(part,0);
  gpu.deliver();
  gpu.finish();
  auto ref=gpu.baseline;
  ref.ref=*gpu.stats.ptr;
  ref.born=other.born;
  ref.ends=other.ends;
  ref.backs=other.back;
  ref.hits=other.hits;
  require(b.born!=ref.born && b.ends!=ref.ends && b.back!=ref.backs && b.hits!=ref.hits,
          "resident control alias");
  if (!j) ref.test(true,gpu.d,ref.ref,gpu.out);

  gpu.issue(j,part,1,true);
  gpu.scoreBank(j);
  gpu.copyBank(j,1);
  gpu.drainCopies();
  auto& x=*gpu.transfers[j];
  auto& n=x.n;
  auto& r=ref.ref;
  require(n.late==r.late && n.nuclear==r.nuclear && n.vacancies==r.vacancies &&
          n.returned==r.returned && n.escaped==r.escaped && n.recoil==r.recoil &&
          n.cell==r.cell && n.maxError==r.maxError && n.iteration>=0 && n.held==0 &&
          !n.n[n.iteration&1].charged && !n.n[n.iteration&1].photon,"resident closure");
  gpu.checkWire(j,true);
  gpu.verifyLineage(x);
  checkSources(gpu,x);
  compareCells(gpu.cells.ptr,x.cells.ptr,n.cell);
  // Upload the actual decoded delivery for the keyed comparison. This
  // includes the transferred returns and the sorted contribution bytes.
  auto upload=[&](auto* dst,const auto* src,int count) {
    if (count) check(cudaMemcpyAsync(dst,src,count*sizeof(*src),cudaMemcpyHostToDevice,gpu.stream));
  };
  upload(b.born,x.born->ptr,n.children);
  upload(b.ends,x.ends.ptr,n.end);
  upload(b.back,x.back.ptr,n.back);
  upload(b.hits,x.hits.ptr,n.hit);
  check(cudaStreamSynchronize(gpu.stream));
  auto restored=gpu.d;
  restored.born=b.born;
  restored.ends=b.ends;
  restored.back=b.back;
  ref.test(false,restored,n,gpu.out);
  std::printf("resident_verified rank=%d group=%d slot=%d mode=%d waves=%d small=%llu peak=%d\n",
              gpu.rank,part,j,mode,n.iteration,n.small,n.peak);
}

void prepare(Pipe& gpu,int mode) {
  gpu.select();
  for (auto& b:gpu.buffer) {
    auto candidate=gpu.d;
    candidate.ends=nullptr;
    candidate.born=nullptr;
    candidate.back=b.back;
    candidate.wire=b.wire;
    auto exec=makeGraph(candidate,gpu.rank,mode);
    check(cudaGraphExecDestroy(b.exec[1]));
    b.exec[1]=exec;
  }
  for (int part=0;part<blocksPerCard;++part) verify(gpu,part,mode);
  std::size_t free,total;
  check(cudaMemGetInfo(&free,&total));
  require(total-free<32000000000ull,"resident memory");
  std::printf("resident_ready rank=%d mode=%d bytes=%zu groups=%d\n",
              gpu.rank,mode,total-free,blocksPerCard);
}
} // namespace resident
