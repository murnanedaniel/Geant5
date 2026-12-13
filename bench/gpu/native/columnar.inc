// Included inside namespace odd after the resident delivery definitions.
namespace columnar {

__global__ void keys(const Contribution* in,int n,int pass,int* order,U64* key,Counters* c) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if (i>=n) return;
  if (!pass) order[i]=i;
  const auto& a=in[order[i]];
#ifdef G5_KEY_ORDER
  static_assert(nEvents<=1024);
  if (!pass) {
    key[i]=a.particle.track;
    return;
  }
  // The full comparator uses unsigned cell IDs. Retain the sign bit of
  // each grid coordinate as the most significant bit of its 10-bit key.
  const unsigned x=unsigned(a.cell>>32)&65535u, y=unsigned(a.cell>>48);
  const unsigned lo=x&1023u, hi=y&1023u;
  const unsigned rx=lo<512 ? lo : lo|0xfc00u;
  const unsigned ry=hi<512 ? hi : hi|0xfc00u;
  if (rx!=x || ry!=y || a.particle.event>=nEvents || unsigned(a.collection)>=4) fail(c,2048);
  key[i]=(a.particle.event<<54)|(U64(a.collection)<<52)|(U64(hi)<<42)|(U64(lo)<<32)|unsigned(a.cell);
#else
  if (pass==2 && (a.particle.event>=nEvents || unsigned(a.collection)>=4)) fail(c,2048);
  key[i]=pass==0 ? a.particle.track : pass==1 ? a.cell : (a.particle.event<<2)|unsigned(a.collection);
#endif
}

__global__ void emit(const Contribution* in,const int* order,int n,Parts p,
                     int* position,unsigned char* boundary,Counters* c) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if (i>=n) return;
  const auto& a=in[order[i]];
  const auto& id=a.particle;
  const auto& prev=in[order[i ? i-1 : i]];
  bool first=!i || !adjacent(prev,a);
  // One owner advances each track, so equal track keys enter a stable
  // sort in step order. Enforce the full order on every actual output.
  if ((i && !ContributionOrder{}(prev,a)) || id.root>0xffffffffull || a.step>0xffffffffull ||
      (!first && !cost::bits(prev.center,a.center))) fail(c,2048);
  Vec r{a.center[0],a.center[1],a.center[2]};
  double tau=double(a.timeNs)-sqrt(dot(r,r))/299.792458;
  if (!(tau<=25.) || !isfinite(tau) || !(a.depositGeV>=0.f) || !isfinite(a.depositGeV))
    fail(c,4096);
  position[i]=i;
  boundary[i]=first;
  p.track[i]=id.track;
  p.parent[i]=id.parent;
  p.root[i]=unsigned(id.root);
  p.step[i]=unsigned(a.step);
  p.pdg[i]=id.pdg;
  p.creator[i]=id.creator;
  p.x[i]=a.midpoint.x;
  p.y[i]=a.midpoint.y;
  p.z[i]=a.midpoint.z;
  p.time[i]=a.timeNs;
  p.energy[i]=a.depositGeV;
}

__global__ void reduce(const Contribution* in,const int* order,const int* offsets,
                       int n,Parts p,void* storage,Counters* c) {
  int k=blockIdx.x*blockDim.x+threadIdx.x;
  const int count=c->cell;
  if (k>=count) return;
  int lo=offsets[k],hi=k+1<count ? offsets[k+1] : n;
  if (lo<0 || lo>=hi || hi>n || (!k && lo)) { fail(c,4096); return; }
  auto h=hits(storage,count);
  const auto& a=in[order[lo]];
  // The reference sums stored floats in order into a double and rounds
  // once. Parallelize across cells only.
  double sum=0.;
  for (int i=lo;i<hi;++i) sum+=p.energy[i];
  if (!a.cell || !(float(sum)>0.f) || !isfinite(float(sum))) fail(c,4096);
  h.id[k]=a.cell;
  h.event[k]=unsigned(a.particle.event);
  h.collection[k]=a.collection;
  h.x[k]=a.center[0];
  h.y[k]=a.center[1];
  h.z[k]=a.center[2];
  h.energy[k]=float(sum);
  h.begin[k]=lo;
  h.end[k]=hi;
}

void score(Pipe& gpu,int j) {
  auto s=gpu.stream;
  auto& d=gpu.d;
  auto& o=gpu.out;
  auto& b=gpu.buffer[j];
  gpu.stats.pull(d.c,1,s);
  check(cudaStreamSynchronize(s));
  const auto& c=*gpu.stats.ptr;
  require(!c.failed && !c.cell && c.end+c.back-c.vacancies==gpu.n+c.children,"column graph closure");
  const int n=c.hit;
  require(n>=0 && n<=maxHits && d.hits!=b.hits,"column storage");
  if (n) {
    int blocks=(n+255)/256;
    int* order=o.order;
    int* tmp=order+maxHits;
#ifdef G5_KEY_ORDER
    constexpr int passes=2;
#else
    constexpr int passes=3;
#endif
    for (int pass=0;pass<passes;++pass) {
      keys<<<blocks,256,0,s>>>(d.hits,n,pass,order,o.keys,d.c);
      auto bytes=o.bytes;
      check(cub::DeviceRadixSort::SortPairs(o.storage,bytes,o.keys,o.keys+maxHits,
                                            order,tmp,n,0,pass==2 ? (nEvents<=512 ? 11 : nEvents<=1024 ? 12 : 15) : 64,s));
      std::swap(order,tmp);
    }
    // Both radix key arrays are dead. Reuse them for stable cell selection.
    auto* flags=reinterpret_cast<unsigned char*>(o.keys);
    auto* offsets=reinterpret_cast<int*>(o.keys+maxHits);
    auto p=parts(b.hits,n);
    emit<<<blocks,256,0,s>>>(d.hits,order,n,p,tmp,flags,d.c);
    auto bytes=o.bytes;
    check(cub::DeviceSelect::Flagged(o.storage,bytes,tmp,flags,offsets,&d.c->cell,n,s));
    reduce<<<blocks,256,0,s>>>(d.hits,order,offsets,n,p,b.cells,d.c);
    check(cudaGetLastError());
  }
  gpu.stats.pull(d.c,1,s);
  gpu.transfers[j]->time.mark(3,s);
  gpu.snapshot(j,1);
}

// Only one DMA is outstanding per card. Its hit columns become readable
// before the long ancestry copy. Keep the slot leased through event 4.
void transfer(Pipe& gpu,int j) {
  auto& b=gpu.buffer[j];
  auto& x=*gpu.transfers[j];
  const auto& c=x.n;
  auto s=gpu.dma;
  require(c.hit>=0 && c.hit<=x.hits.size && c.cell>=0 && c.cell<=x.cells.size,"column capacity");
  if (c.hit) check(cudaMemcpyAsync(x.hits.ptr,b.hits,c.hit*Parts::bytes,cudaMemcpyDeviceToHost,s));
  if (c.cell) check(cudaMemcpyAsync(x.cells.ptr,b.cells,c.cell*Hits::bytes,cudaMemcpyDeviceToHost,s));
  // Runner::clock is idle during the two-slot pipeline.
  gpu.clock.mark(4,s);
#ifdef G5_MAPPED_TAIL
  // score() synchronized the compute stream before any CPU read.
  // Earlier groups still use the regular overlapping DMA path.
  if (x.part!=gpu.directPart)
#endif
  {
#ifdef G5_MERGE_IO
    gpu.deliverPrefix(j,c);
#else
    x.wireBirth->pull(b.wire.birth,c.children,s);
    x.wireEnd->pull(b.wire.end,c.end,s);
#endif
    x.wirePolar->pull(b.wire.polar,c.polarized,s);
  }
  x.back.pull(b.back,c.back,s);
  x.time.mark(4,s);
}

U64 receive(Pipe& gpu,int j,bool comparing=false) {
  auto& x=*gpu.transfers[j];
  check(cudaEventSynchronize(gpu.clock.e[4]));
  const auto& c=x.n;
  auto p=parts(x.hits.ptr,c.hit);
  auto h=hits(x.cells.ptr,c.cell);
  U64 digest=0;
  unsigned i=0;
  for (int k=0;k<c.cell;++k) {
    require(h.begin[k]==i && i<h.end[k] && h.end[k]<=unsigned(c.hit),"column relation");
    double sum=0.;
    for (;i<h.end[k];++i) {
      unsigned bits;
      std::memcpy(&bits,p.energy+i,sizeof(bits));
      digest=(digest^h.id[k]^p.track[i]^p.step[i]^bits)*1099511628211ull;
      sum+=p.energy[i];
    }
    require(float(sum)==h.energy[k],"column sum");
  }
  if (comparing && digest!=gpu.hash[x.part]) {
    // Only the paired preflight owns a complete independent host copy.
    unsigned at=0;
    for (int k=0;k<c.cell && at<unsigned(c.hit);++k) {
      for (;at<h.end[k] && at<unsigned(gpu.ref[x.part].hit);++at) {
        auto& a=gpu.hits.ptr[at];
        if (h.id[k]!=a.cell || p.track[at]!=a.particle.track || p.step[at]!=a.step ||
            !cost::bits(p.energy[at],a.depositGeV)) {
          std::fprintf(stderr,"column_difference rank=%d group=%d index=%u counts=%d/%d "
                       "track=%llu/%llu step=%llu/%u cell=%llu/%llu energy=%a/%a\n",
                       gpu.rank,x.part,at,gpu.ref[x.part].hit,c.hit,
                       U64(a.particle.track),U64(p.track[at]),U64(a.step),p.step[at],
                       U64(a.cell),U64(h.id[k]),double(a.depositGeV),double(p.energy[at]));
          at=unsigned(c.hit);
          break;
        }
      }
    }
    std::fflush(stderr);
  }
#ifdef G5_BREM_WAVE
  if (!comparing) {
    require(!c.checkedBrem && c.queuedBrem==bremwave::expected.at(gpu.rank).at(x.part) &&
            c.queuedBrem>0,"charged emission count changed");
  }
#endif
  require(i==unsigned(c.hit) && digest==gpu.hash[x.part],"column digest");
  check(cudaEventSynchronize(x.time.e[4]));
  return digest;
}

// Compare the bytes that reached the CPU with Runner's independent mode
// zero launch. Its Cell records arrive in atomic order. Index them by the
// first contribution of each span and require a bijection, including sums.
void audit(Pipe& gpu,int j) {
  auto& x=*gpu.transfers[j];
  const auto& c=x.n;
  auto p=parts(x.hits.ptr,c.hit);
  auto h=hits(x.cells.ptr,c.cell);
  std::vector<int> index(c.hit,-1);
  for (int k=0;k<c.cell;++k) {
    const auto& a=gpu.cells.ptr[k];
    require(a.first<unsigned(c.hit) && index[a.first]<0,"duplicate reference span");
    index[a.first]=k;
  }
  unsigned covered=0;
  collections(h,c.cell,[&](const Collection& slice) {
    require(slice.firstPart==covered && slice.endPart<=unsigned(c.hit),"collection coverage");
    for (unsigned k=slice.firstHit;k<slice.endHit;++k) {
      unsigned first=slice.firstPart+slice.begin(h,k),end=slice.firstPart+slice.end(h,k);
      require(first==covered && first<end && end<=slice.endPart,"collection relation");
      covered=end;
      int at=index.at(first);
      require(at>=0,"missing reference span");
      index[first]=-1;
      const auto& a=gpu.cells.ptr[at];
      require(a.event==slice.event && a.id==h.id[k] && a.collection==slice.collection &&
              a.first==first && a.count==end-first && cost::bits(a.energyGeV,h.energy[k]),"changed cell");
      const double x0=h.x[k],y0=h.y[k],z0=h.z[k];
      const double flight=std::sqrt(x0*x0+y0*y0+z0*z0)/299.792458;
      for (unsigned i=first;i<end;++i) {
        require(double(p.time[i])-flight<=25.,"delivered contribution past readout window");
        Contribution decoded{
          {slice.event,p.track[i],p.parent[i],p.root[i],p.pdg[i],p.creator[i]},
          p.step[i],h.id[k],slice.collection,{h.x[k],h.y[k],h.z[k]},
          p.time[i],p.energy[i],{p.x[i],p.y[i],p.z[i]}};
        require(cost::bits(decoded,gpu.hits.ptr[i]),"changed contribution or owner");
        // Reuse the compared reference row for the decoded candidate. The
        // independent device reference is still in the opposite slot.
        gpu.hits.ptr[i]=decoded;
      }
    }
  });
  require(covered==unsigned(c.hit),"incomplete collection coverage");
  require(std::all_of(index.begin(),index.end(),[](int v){return v==-1;}),"omitted reference cell");
  std::memcpy(x.hits.ptr,gpu.hits.ptr,c.hit*sizeof(Contribution));
}

#ifdef G5_PHOTON_WARP_BUILD
std::array<photonwarp::Plan,4> flightPlans{};
#endif
void install(Pipe& gpu) {
  gpu.select();
  require(gpu.d.wire.birth && gpu.d.wire.end,"columns require encoded births and ends");
#ifdef G5_KEY_ORDER
  // Independently verify the restriction and order of the mapping on
  // every possible value of either stored grid coordinate.
  int last=-1,count=0;
  for (int x=0;x<=65535;++x) {
    int signedValue=x>32767 ? x-65536 : x;
    if (signedValue< -512 || signedValue>511) continue;
    int encoded=x&1023;
    require(encoded>last && (encoded>=512 ? encoded-1024 : encoded)==signedValue,
            "nonmonotonic cell coordinate");
    last=encoded;
    ++count;
  }
  require(count==1024,"coordinate coverage");
  std::printf("key_order rank=%d compared=%d passes=2\n",gpu.rank,count);
#endif
#ifdef G5_MERGE_IO
  // Use segmented delivery in the full comparison against mode zero.
  gpu.splitTail=true;
#endif
#ifdef G5_PHOTON_WARP_BUILD
  auto& flight=flightPlans.at(gpu.rank);
  flight=photonwarp::plan(gpu.d,gpu.rank);
#ifdef G5_SHAPE_CACHE
  require(flight.mode==2,"expected warp refill");
  frontier::make(gpu.d,gpu.rank,flight.view);
#endif
#endif
#ifdef G5_LOSS_INDEX
  lossindex::plans.at(gpu.rank)=lossindex::make(gpu);
#endif
  for (auto& b:gpu.buffer) {
    auto d=gpu.d;
#ifdef G5_LOSS_INDEX
    d.db.model.loss.knots=lossindex::plans.at(gpu.rank).knots;
#endif
#ifdef G5_BAND_GRAPH
    d.split=std::getenv("G5_BAND_SPLIT")!=nullptr;
    std::printf("band_graph rank=%d enabled=%d\n",gpu.rank,int(d.split));
#endif
    d.ends=nullptr;
    d.born=nullptr;
    d.back=b.back;
    d.wire=b.wire;
    check(cudaGraphExecDestroy(b.exec[1]));
#ifdef G5_PHOTON_WARP_BUILD
    b.exec[1]=graph(d,gpu.stream,flight);
#ifdef G5_REFILL_SCALE
    check(cudaGraphExecDestroy(b.exec[0]));
    d.hits=nullptr;
    b.exec[0]=graph(d,gpu.stream,flight);
#endif
#else
    b.exec[1]=graph(d,gpu.stream);
#endif
  }
#ifdef G5_MAPPED_TAIL
  if (std::getenv("G5_DIRECT_FINAL")) {
    const int target=blocksPerCard-1;
    auto& x=*gpu.transfers[target%2];
    auto d=gpu.d;
    d.ends=nullptr;
    d.born=nullptr;
    d.back=gpu.buffer[target%2].back;
    auto map=[](auto& address,auto& pinned) {
      void* device=nullptr;
      check(cudaHostGetDevicePointer(&device,pinned->ptr,0));
      require(device,"unmapped final group");
      address=static_cast<std::remove_reference_t<decltype(address)>>(device);
    };
    map(d.wire.birth,x.wireBirth);
    map(d.wire.end,x.wireEnd);
    map(d.wire.polar,x.wirePolar);
#ifdef G5_BURST
    gpu.writer.dst=d.wire;
    gpu.writer.span=allocate<burst::Span>(1);
    d.wire=gpu.buffer[target%2].wire;
    gpu.direct=graph(d,gpu.stream,gpu.writer);
    std::printf("burst_ready rank=%d group=%d\n",gpu.rank,target);
#else
    gpu.direct=graph(d,gpu.stream);
#endif
    gpu.directPart=target;
    std::printf("direct_ready rank=%d group=%d\n",gpu.rank,target);
  }
#endif
}

#ifdef G5_PAIRED_WORDS
#include "paired_words.inc"
#endif
#ifdef G5_FILE_STREAM
void prepare(Pipe& gpu,const FreshBank& bank,const FreshPlan& plan) {
#else
void prepare(Pipe& gpu) {
#endif
  gpu.select();
#ifdef G5_CHARGE_PACK
  unsigned inspect=1;
  check(cudaMemcpyToSymbol(chargepack::checkWrites,&inspect,sizeof(inspect)));
  U64 prior=0;
#endif
#ifdef G5_PAIRED_WORDS
  edgeWords<<<1,128>>>();
  check(cudaGetLastError());
#endif
  for (int part=0;part<blocksPerCard;++part) {
    const int j=part%2;
    auto& b=gpu.buffer[j];
    auto& other=gpu.buffer[1-j];
    auto& x=*gpu.transfers[j];
    gpu.out.rows=gpu.buffer[0].hits;
    gpu.out.table=gpu.buffer[0].cells;
#ifdef G5_PAIRED_WORDS
    selectWords(0);
#endif
#ifdef G5_FILE_STREAM
    gpu.stage(part,bank.expand(plan.lists[4*part+gpu.rank]));
#endif
    gpu.launch(part,0);
    gpu.deliver();
    gpu.finish();
    auto ref=gpu.baseline;
    ref.ref=*gpu.stats.ptr;
    // Mode zero wrote slot zero. Save its records in slot one when
    // the candidate needs slot zero.
    if (!j) ref.test(true,gpu.d,ref.ref,gpu.out);
    ref.born=other.born;
    ref.ends=other.ends;
    ref.backs=other.back;
    ref.hits=other.hits;
    require(b.hits!=ref.hits && b.born!=ref.born && b.ends!=ref.ends && b.back!=ref.backs,
            "column reference alias");
#ifdef G5_PHOTON_WARP_BUILD
    auto& flight=flightPlans.at(gpu.rank);
    if (flight.mode) photonwarp::start(flight);
#ifdef G5_BREM_WAVE
    require(flight.mode==2,"brems wave requires photon lane refill");
    bremwave::start(gpu.rank);
#endif
#ifdef G5_BRANCH_FACES
    if (flight.mode) frontier::start(gpu.rank);
#endif
#endif
#ifdef G5_PAIRED_WORDS
    selectWords(1);
#endif
    gpu.issue(j,part,1,true);
    score(gpu,j);
    transfer(gpu,j);
    receive(gpu,j,true);
    require(x.n.hit==ref.ref.hit && x.n.cell==ref.ref.cell,"changed column counts");
    audit(gpu,j);
    gpu.checkWire(j,true);
    gpu.verifyLineage(x);
    auto s=gpu.stream;
    check(cudaMemcpyAsync(b.born,x.born->ptr,x.n.children*sizeof(Origin),cudaMemcpyHostToDevice,s));
    check(cudaMemcpyAsync(b.ends,x.ends.ptr,x.n.end*sizeof(End),cudaMemcpyHostToDevice,s));
    check(cudaMemcpyAsync(b.back,x.back.ptr,x.n.back*sizeof(ReturnState),cudaMemcpyHostToDevice,s));
    check(cudaMemcpyAsync(b.hits,x.hits.ptr,x.n.hit*sizeof(Contribution),cudaMemcpyHostToDevice,s));
    check(cudaStreamSynchronize(s));
    auto restored=gpu.d;
    restored.born=b.born;
    restored.ends=b.ends;
    restored.back=b.back;
    gpu.out.rows=b.hits;
    ref.test(false,restored,x.n,gpu.out);
#ifdef G5_CHARGE_PACK
    U64 cur=0;
    check(cudaMemcpyFromSymbol(&cur,chargepack::checked,sizeof(cur)));
    require(cur>prior && cur<=prior+x.n.charged,"charged packing coverage");
    std::printf("charge_pack rank=%d part=%d checked=%llu bytes=224 original=288\n",gpu.rank,part,cur-prior);
    prior=cur;
#endif
#ifdef G5_PHOTON_WARP_BUILD
    if (flight.mode) photonwarp::finishCheck(flight,gpu.rank,part,x.n);
#ifdef G5_BREM_WAVE
    bremwave::finish(gpu.rank,part,x.n);
#endif
#ifdef G5_BRANCH_FACES
    if (flight.mode) frontier::finish(gpu.rank,part);
#endif
#endif
    std::printf("columns_verified rank=%d part=%d slot=%d contributions=%d cells=%d original=%zu columns=%zu\n",
                gpu.rank,part,j,x.n.hit,x.n.cell,x.n.hit*sizeof(Contribution)+x.n.cell*sizeof(Cell),
                x.n.hit*Parts::bytes+x.n.cell*Hits::bytes);
#ifdef G5_REFILL_SCALE
    // Compare the complete returned particle tree from the no-hit graph
    // with the same keyed reference. Only hit and cell counts may change.
    photonwarp::start(flight);
    gpu.issue(j,part,0,true);
    gpu.scoreBank(j);
    gpu.copyBank(j,0);
    gpu.drainCopies();
    gpu.checkWire(j,true);
    gpu.verifyLineage(x);
    check(cudaMemcpyAsync(b.born,x.born->ptr,x.n.children*sizeof(Origin),cudaMemcpyHostToDevice,s));
    check(cudaMemcpyAsync(b.ends,x.ends.ptr,x.n.end*sizeof(End),cudaMemcpyHostToDevice,s));
    check(cudaMemcpyAsync(b.back,x.back.ptr,x.n.back*sizeof(ReturnState),cudaMemcpyHostToDevice,s));
    check(cudaStreamSynchronize(s));
    ref.ref.hit=ref.ref.cell=0;
    ref.test(false,restored,x.n,gpu.out);
    photonwarp::finishCheck(flight,gpu.rank,part,x.n);
    std::printf("particle_only_verified rank=%d part=%d\n",gpu.rank,part);
#endif

  }
#ifdef G5_CHARGE_PACK
  inspect=0;
  check(cudaMemcpyToSymbol(chargepack::checkWrites,&inspect,sizeof(inspect)));
  unsigned mode=1;
  check(cudaMemcpyFromSymbol(&mode,chargepack::checkWrites,sizeof(mode)));
  require(!mode,"charged audit switch");
#endif
#ifdef G5_LOSS_INDEX
  lossindex::finish(gpu);
#endif
  std::size_t free,total;
  check(cudaMemGetInfo(&free,&total));
  require(total-free<deliveryMemory,"column memory");
#ifdef G5_PAIRED_WORDS
  selectWords(1);
  std::printf("paired_words rank=%d groups=%d differences=0\n",gpu.rank,blocksPerCard);
#endif
}

void consume(Pipe& gpu,int part,int rep,std::ostream& f,bool queued=false) {
  const int j=part%2;
  auto& x=*gpu.transfers[j];
  require(x.part==part,"column slot");
  if (!queued) transfer(gpu,j);
  auto digest=receive(gpu,j);
  const auto& c=x.n;
  auto latency=x.time.between(0,4);
  require(latency>0 && latency<10000.,"column latency");
  f<<gpu.rank<<",1,1,"<<rep<<','<<part<<','<<j<<','<<latency<<','<<c.end<<','<<c.back
   <<','<<c.children<<','<<c.hit<<','<<c.cell<<','<<digest;
  for (int k=0;k<4;++k) f<<','<<x.time.between(k,k+1);
  f<<'\n';
}

void run(Pipe& gpu,int rep,std::ostream& f) {
  gpu.select();
  for (int part=0;part<blocksPerCard;++part) {
    const int j=part%2;
    gpu.issue(j,part,1,true);
    if (part) {
      check(cudaStreamWaitEvent(gpu.dma,gpu.transfers[j]->time.e[1],0));
      consume(gpu,part-1,rep,f);
    }
    score(gpu,j);
  }
  consume(gpu,blocksPerCard-1,rep,f);
}

} // namespace columnar
