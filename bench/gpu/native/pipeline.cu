// An independent DMA stream delivers the preceding bank while the GPU
// computes the next one. Each completed transfer has its own host storage.
#define G5_OFFSET
#define G5_PIPE
#include "scale.cu"
namespace odd {
#ifdef G5_GROUPED
constexpr int depth=2;
#elif defined(G5_DISTINCT)
constexpr int depth=4;
#else
constexpr int depth=5;
#endif
struct Download {
#ifdef G5_LINEAGE
  std::unique_ptr<Pinned<Origin>> born;
#endif
#ifdef G5_WIRE
  std::unique_ptr<Pinned<EncodedEnd>> wireEnd;
  std::unique_ptr<Pinned<EncodedBirth>> wireBirth;
  std::unique_ptr<Pinned<Vec>> wirePolar;
#endif
  Pinned<End> ends;
  Pinned<ReturnState> back;
  Pinned<Contribution> hits;
  Pinned<Cell> cells;
  ClockSet time;
  Counters n{};
  int part{};
  Download(int end,int returns,int scored,int count) :
    ends(end),back(returns),hits(scored),cells(count) {}
};
#ifdef G5_GROUPED
#include "grouped.inc"
#endif
struct Buffer {
  End* ends;
  ReturnState* back;
  Contribution* hits;
  Cell* cells;
  cudaGraphExec_t exec[2];
#ifdef G5_LINEAGE
  Origin* born;
#ifdef G5_WIRE
  Wire wire;
#endif
#endif
};
#ifdef G5_HEAD_BANK
struct TailReceipt {
  int failed,streamTail,iteration,children,end;
};
__global__ void publishTail(const Counters* c,TailReceipt* out) {
  *out={c->failed,c->streamTail,c->iteration,c->children,c->end};
}
#endif
struct Pipe : Runner {
  cudaStream_t dma;
#ifdef G5_MAPPED_TAIL
  cudaGraphExec_t direct{};
  int directPart=-1;
#ifdef G5_BURST
  burst::Writer writer;
#endif
#endif
  Buffer buffer[2];
  std::unique_ptr<Download> transfers[depth];
  using Runner::Runner;
#ifdef G5_MERGE_IO
#include "merge_io.inc"
#endif
#ifdef G5_LINEAGE
#include "lineage.inc"
#endif
  void prepare() {
    select();
    check(cudaStreamCreateWithFlags(&dma,cudaStreamNonBlocking));
    buffer[0]={d.ends,d.back,out.rows,out.table,{exec[3],exec[2]}};
    auto alt=d;
#ifdef G5_RESIDENT
    // The original control has already passed. Its storage becomes
    // the alternate output, never the reference for its own comparison.
    alt.ends=baseline.ends;
    alt.back=baseline.backs;
#else
    alt.ends=allocate<End>(maxEnds);
    alt.back=allocate<ReturnState>(maxReturns);
#endif
    auto& b=buffer[1];
    b.ends=alt.ends;
    b.back=alt.back;
#ifdef G5_RESIDENT
    b.hits=baseline.hits;
#else
    b.hits=allocate<Contribution>(maxHits);
#endif
    b.cells=allocate<Cell>(maxHits);
#ifdef G5_LINEAGE
    buffer[0].born=d.born;
#ifdef G5_RESIDENT
    b.born=alt.born=baseline.born;
#else
    b.born=alt.born=allocate<Origin>(maxEnds);
#endif
#ifdef G5_WIRE
    if (d.wire.birth) {
      buffer[0].wire=d.wire;
      b.wire=alt.wire=allocateWire();
    }
#endif
#endif
    b.exec[1]=graph(alt,stream);
    alt.hits=nullptr;
    b.exec[0]=graph(alt,stream);
    std::size_t free,total;
    check(cudaMemGetInfo(&free,&total));
    require(total-free<deliveryMemory,"double buffer memory");
    std::cout<<"resident "<<rank<<" "<<total-free<<std::endl;
    int e=0,r=0,h=0,c=0;
    for (const auto& x:ref) {
      e=std::max(e,x.end); r=std::max(r,x.back);
      h=std::max(h,x.hit); c=std::max(c,x.cell);
    }
#ifdef G5_REFILL_SCALE
    // Receive any other card's group, never assume its actual work
    // counts fit buffers sized from the default local assignment.
    e=maxEnds; r=maxReturns; h=maxHits; c=maxHits;
#endif
    for (auto& x:transfers) {
      x=std::make_unique<Download>(e,r,h,c);
#ifdef G5_LINEAGE
      x->born=std::make_unique<Pinned<Origin>>(e+r);
#ifdef G5_WIRE
      if (d.wire.birth) {
#ifdef G5_MAPPED_TAIL
        // The kernel has the original absolute slot bounds. Allocate
        // for those rather than relying on counts from the preflight.
        x->wireEnd=std::make_unique<Pinned<EncodedEnd>>(maxEnds);
        x->wireBirth=std::make_unique<Pinned<EncodedBirth>>(maxEnds);
#else
        x->wireEnd=std::make_unique<Pinned<EncodedEnd>>(e);
        x->wireBirth=std::make_unique<Pinned<EncodedBirth>>(e+r);
#endif
        x->wirePolar=std::make_unique<Pinned<Vec>>(polarCapacity);
      }
#endif
#endif
    }
  }
  void issue(int j,int key,int score,bool overlap) {
    select();
    auto& x=*transfers[j];
    x.part=key;
    // Completion of the previous copy is the sole permission to
    // overwrite a device output buffer. No host-side spin or polling.
    int distance=overlap ? 2 : 1;
    if (j>=distance) check(cudaStreamWaitEvent(stream,transfers[j-distance]->time.e[4]));
    x.time.mark(0,stream);
    check(cudaMemsetAsync(d.c,0,sizeof(Counters),stream));
    check(cudaMemsetAsync(d.partial,0,sizeof(Energy)*tallySize,stream));
    const auto* source=prepareInput(key);
#ifdef G5_RAW
#ifdef G5_MERGE_IO
    copied[j]={};
    if (prefetched>=0) decodePrefetch(key);
    else
#endif
    loadRaw(key,false);
#else
    check(cudaMemcpyAsync(start,source,n*sizeof(Particle),cudaMemcpyHostToDevice,stream));
#endif
    x.time.mark(1,stream);
    // Some input positions require a CPU location before any wave.
    // Their returns must follow the same slot as later graph returns.
    auto active=d;
    active.ends=buffer[j&1].ends;
    active.back=buffer[j&1].back;
#ifdef G5_LINEAGE
    active.born=buffer[j&1].born;
#endif
    seed<<<(n+127)/128,128,0,stream>>>(active,start,n,eventBase(key));
    auto selected=buffer[j&1].exec[score];
#ifdef G5_MAPPED_TAIL
    if (key==directPart && score) {
      require(direct && j==(key&1),"wrong mapped tail slot");
      selected=direct;
#ifdef G5_BURST
      check(cudaMemsetAsync(writer.span,0,sizeof(burst::Span),stream));
#endif
    }
#endif
#ifdef G5_MERGE_IO
    if (splitTail && key==partitions-1) launchTail(j,selected);
    else
#endif
    check(cudaGraphLaunch(selected,stream));
#ifdef G5_BURST
    if (key==directPart) {
      burst::write<<<64,128,0,stream>>>(buffer[j&1].wire,writer);
      check(cudaGetLastError());
    }
#endif
    reduceEnergy<<<tallySize/128,128,0,stream>>>(d);
    x.time.mark(2,stream);
#ifndef G5_SUBMIT
    stats.pull(d.c,1,stream);
#endif
  }
  void scoreBank(int j) {
    select();
    auto& x=*transfers[j];
    auto& b=buffer[j&1];
#ifdef G5_SUBMIT
    stats.pull(d.c,1,stream);
#endif
    check(cudaStreamSynchronize(stream));
    auto c=*stats.ptr;
    require(!c.failed && c.end+c.back-c.vacancies==n+c.children,"graph closure");
    out.rows=b.hits;
    out.table=b.cells;
    out.sort(d,c.hit,stream);
    stats.pull(d.c,1,stream);
    x.time.mark(3,stream);
  }
  void snapshot(int j,int score) {
    select();
    auto& x=*transfers[j];
    check(cudaStreamSynchronize(stream));
    auto c=x.n=*stats.ptr;
    const auto& r=ref[x.part];
    require(!c.failed && c.end==r.end && c.back==r.back && c.hit==score*r.hit &&
            c.cell==score*r.cell && c.charged==r.charged && c.photon==r.photon && c.planes==r.planes,"work");
    require(fabs(initial+c.borrowed-c.returnedMass-c.deposit-c.removed-c.lateEnergy-c.backEnergy)<1.e-8*initial,"energy");
#ifdef G5_LINEAGE
    require(c.children==r.children,"birth count");
#endif
  }
  void transfer(int j) {
    select();
    auto& x=*transfers[j];
    auto& b=buffer[j&1];
    auto& c=x.n;
#ifdef G5_LINEAGE
#ifdef G5_WIRE
    if (d.wire.birth) {
      x.wireBirth->pull(b.wire.birth,c.children,dma);
      x.wireEnd->pull(b.wire.end,c.end,dma);
      x.wirePolar->pull(b.wire.polar,c.polarized,dma);
    } else
#endif
#endif
    {
#ifdef G5_LINEAGE
      x.born->pull(b.born,c.children,dma);
#endif
      x.ends.pull(b.ends,c.end,dma);
    }
    x.back.pull(b.back,c.back,dma);
    x.hits.pull(b.hits,c.hit,dma);
    x.cells.pull(b.cells,c.cell,dma);
    x.time.mark(4,dma);
  }
  void copyBank(int j,int score) {
    snapshot(j,score);
    transfer(j);
  }
  void drainCopies() {
    select();
    check(cudaStreamSynchronize(dma));
  }
#ifdef G5_WIRE
#include "unpack.inc"
#ifdef G5_WIRE_ONLY
#include "lean.inc"
#endif
#endif
  void verifyBuffers(int partition=-1) {
    // The second slot uses another graph instance with different
    // output pointers. Include its complete keyed returns in preflight.
#ifdef G5_RESIDENT
    Baseline versus=baseline;
    versus.hits=buffer[0].hits;
    versus.ends=buffer[0].ends;
    versus.backs=buffer[0].back;
    versus.born=buffer[0].born;
    require(versus.hits!=buffer[1].hits && versus.ends!=buffer[1].ends &&
            versus.backs!=buffer[1].back && versus.born!=buffer[1].born,"output alias");
#endif
    int expected=-1;
    for (int j=0;j<2;++j) {
      issue(j,partition<0 ? rank%depth : partition,1,true);
      scoreBank(j);
      copyBank(j,1);
      drainCopies();
      int located=0;
      for (int k=0;k<stats.ptr->back;++k) {
        const auto& row=transfers[j]->back.ptr[k];
        if (row.reason==Transfer::locate) {
          require(row.particle.id.root==row.particle.id.track && !row.particle.step,"late location request");
          ++located;
        }
      }
      if (j) require(located==expected,"inconsistent location returns");
      expected=located;
      std::cout<<"initial_locations "<<rank<<" "<<j<<" "<<located<<std::endl;
      auto test=d;
      test.ends=buffer[j].ends;
      test.back=buffer[j].back;
#ifdef G5_LINEAGE
      test.born=buffer[j].born;
#ifdef G5_WIRE
      if (d.wire.birth) checkWire(j);
#endif
      if (j==0) verifyLineage(*transfers[j]);
#endif
#ifdef G5_RESIDENT
      if (j==0) versus.ref=*stats.ptr;
      else versus.test(false,test,*stats.ptr,out);
#else
      baseline.test(j==0,test,*stats.ptr,out);
#endif
    }
  }
  void record(std::ostream& f,int width,int score,int rep,int overlap) {
    select();
    for (int j=0;j<depth;++j) {
      auto& x=*transfers[j];
#ifdef G5_DISTINCT
      if (score && overlap && rep<0) {
        verifyLineage(x);
#ifdef G5_GROUPED
        compareContributions(x);
#endif
      }
#endif
      auto& c=x.n;
      U64 h=0;
      for (int i=0;i<c.hit;++i) {
        auto& row=x.hits.ptr[i];
        unsigned bits;
        std::memcpy(&bits,&row.depositGeV,sizeof(bits));
        h=(h^row.cell^row.particle.track^row.step^bits)*1099511628211ull;
      }
      if (score) require(h==hash[x.part],"hit digest");
      long rows=0;
      for (int i=0;i<c.cell;++i) {
        const auto& a=x.cells.ptr[i];
        require(a.first+a.count<=c.hit && sumCell(x.hits.ptr,a.first,a.first+a.count).energyGeV==a.energyGeV,"cell sum");
        rows+=a.count;
      }
      require(rows==c.hit,"coverage");
      auto latency=x.time.between(0,4);
      require(latency<10000.,"bank latency");
      f<<width<<','<<score<<','<<rep<<','<<overlap<<','<<j<<','<<x.part<<','<<rank<<','<<latency
       <<','<<c.charged<<','<<c.photon<<','<<c.end<<','<<c.back<<','<<c.hit<<','<<c.cell;
      for (int k=0;k<4;++k) f<<','<<x.time.between(k,k+1);
#ifdef G5_SUBMIT
      float elapsedFromPrior=0;
      if (j) {
        check(cudaEventElapsedTime(&elapsedFromPrior,transfers[j-1]->time.e[0],x.time.e[0]));
        f<<','<<transfers[j-1]->time.between(0,4)-elapsedFromPrior;
      } else f<<",0";
#endif
      f<<'\n';
    }
  }
};
using Cards=std::unique_ptr<Pipe>[4];
inline void group(Cards& cards,int width,int first,int score,int overlap) {
  for (int j=0;j<depth;++j) {
#ifdef G5_DISTINCT
    for (int i=0;i<width;++i) cards[i]->issue(j,j,score,overlap);
#else
    for (int i=0;i<width;++i) cards[i]->issue(j,first+i,score,overlap);
#endif
#ifdef G5_SUBMIT
    if (overlap && j) for (int i=0;i<width;++i) {
#ifdef G5_PHASED
      cards[i]->select();
      check(cudaStreamWaitEvent(cards[i]->dma,cards[i]->transfers[j]->time.e[1],0));
#endif
      cards[i]->transfer(j-1);
    }
#endif
    for (int i=0;i<width;++i) cards[i]->scoreBank(j);
    for (int i=0;i<width;++i) {
      cards[i]->snapshot(j,score);
#ifdef G5_SUBMIT
      if (overlap && j+1!=depth) continue;
#endif
      cards[i]->transfer(j);
    }
  }
  for (int i=0;i<width;++i) cards[i]->drainCopies();
}
inline void bankHeader(std::ostream& csv) {
  csv<<"cards,hits,rep,overlap,bank,part,rank,latency_ms,charged,photons,ends,returns,records,cells,upload,compute,sort,copy";
#ifdef G5_SUBMIT
  csv<<",concurrent_ms";
#endif
  csv<<'\n';
}
#ifdef G5_CONTINUOUS
#include "continuous.inc"
#elif defined(G5_DISTINCT)
#include "distinct.inc"
#else
void runPipe(fs::path root,fs::path input,fs::path atoms) {
  auto states=bank(input,0);
  std::unique_ptr<Pipe> cards[4];
  for (int i=0;i<4;++i) {
    check(cudaSetDevice(i));
    cards[i]=std::make_unique<Pipe>(root,atoms,states,i);
    cards[i]->verify(i);
    if (i>0) {
      cards[0]->verify(i);
      require(cards[0]->hash[i]==cards[i]->hash[i],"cross-device checks");
    }
  }
  for (auto& card:cards) { card->prepare(); card->verifyBuffers(); }
  std::ofstream csv("banks.csv"),times("groups.csv");
  bankHeader(csv);
  times<<"cards,hits,rep,overlap,ms_per_event\n";
  // One card processes all four partitions, in the same order as four
  // worker groups. Calculation excludes only independent host checks.
  for (int width:{4,1}) for (int score:{1,0}) for (int overlap:{0,1}) {
    if (!overlap && (width==1 || !score)) continue;
#ifdef G5_SUBMIT
    if (width==1) continue; // Single-device reference is a separate measured control.
#endif
    for (int rep=-1;rep<5;++rep) {
      double elapsed=0.;
      for (int first=0;first<4;first+=width) {
        auto begin=Clock::now();
        group(cards,width,first,score,overlap);
        elapsed+=ms(begin);
        for (int i=0;i<width;++i) cards[i]->record(csv,width,score,rep,overlap);
      }
      times<<std::setprecision(12)<<width<<','<<score<<','<<rep<<','<<overlap<<','<<elapsed/(64*depth)<<std::endl;
      std::cout<<"group "<<width<<" "<<score<<" "<<rep<<" "<<overlap<<" "<<elapsed/(64*depth)<<std::endl;
    }
  }
  csv.close(); times.close();
  require(bool(csv) && bool(times),"timing output");
  for (auto& card:cards) { card->select(); card.reset(); }
}
#endif
}
int main(int argc,char** argv) {
  require(argc==4,"pipeline ASTRA BANK ATOMS");
  odd::runPipe(argv[1],argv[2],argv[3]);
}
