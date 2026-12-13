#pragma once
namespace odd::delta {
constexpr int capacity=maxRecords*(sizeof(Packet)/sizeof(Word));
constexpr int fault=1<<30;
static_assert(std::uint64_t(maxRecords)*fullWords<0x7fffffff);

__device__ inline Word describe(const Packet& p,const Packet* prev) {
  // Ambiguous handbacks, wide counters and unusual process ids retain
  // the original record whenever a narrow representation would overflow.
  if (unsigned(p.before)>65535 || unsigned(p.draws)>511 || unsigned(p.count)>2 ||
      p.process < -4 || p.process>16379 || unsigned(p.transfer)>15 ||
      p.step>0xffffffffull || p.counter>0xffffffffull) return verbatim;
  Word tag=Word(p.before)|(Word(p.draws)<<16)|(Word(p.process+4)<<25)|
    (Word(p.transfer)<<39)|(Word(p.atRest)<<43)|(Word(p.late)<<44)|
    (Word(p.stopped)<<45)|(Word(p.boundary)<<46)|(Word(p.count)<<47);
  if (p.next==-1) tag|=terminal;
  if (!prev || p.key!=prev->key || !same(p.pre,prev->end)) tag|=anchor;
  if (prev && p.step==prev->step+1 && p.counter==prev->counter+(p.draws+1)/2) tag|=advance;
  if (p.after!=p.before || p.offset) tag|=links;
  if (p.atom || p.shell || bits(p.binding)) tag|=atomicFields;
  if (bits(p.last)==bits(p.path)) tag|=sameLength;
  if (!bits(p.energy)) tag|=zeroEnergy;
  if (!bits(p.deposit)) tag|=zeroDeposit;
  if (prev && same(p.dir,prev->dir)) tag|=sameDirection;
  return tag;
}
__device__ inline void put(Word*& out,Vec v) {
  *out++=bits(v.x);
  *out++=bits(v.y);
  *out++=bits(v.z);
}
__device__ inline void encode(Word* out,Word tag,const Packet& p) {
  *out++=tag;
  if (tag&verbatim) { memcpy(out,&p,sizeof p); return; }
  if (tag&anchor) { *out++=p.key; put(out,p.pre); }
  if (!(tag&advance)) *out++=p.step|(p.counter<<32);
  if (tag&links) *out++=unsigned(p.after)|(Word(unsigned(p.offset))<<32);
  if (tag&atomicFields) {
    *out++=unsigned(p.atom)|(Word(unsigned(p.shell))<<32);
    *out++=bits(p.binding);
  }
  put(out,p.end);
  if (!(tag&sameDirection)) put(out,p.dir);
  *out++=bits(p.time);
  if (!(tag&zeroEnergy)) *out++=bits(p.energy);
  if (!(tag&zeroDeposit)) *out++=bits(p.deposit);
  *out++=bits(p.path);
  if (!(tag&sameLength)) *out++=bits(p.last);
}

// Compact already made each history contiguous. Adjacent lanes now
// measure adjacent packets and reserve a single contiguous warp span.
// Recycle the full trace only after the ordinary compactor has finished.
__global__ void pack(const Packet* rows,Word* out,Reduction* counts,Counters* stats) {
  const int n=counts->saved;
  if (n<1 || n>maxRecords || __any_sync(0xffffffffu,stats->failed!=0)) return;
  int lane=threadIdx.x&31;
  for (int start=blockIdx.x*blockDim.x+(threadIdx.x&~31);start<n;start+=gridDim.x*blockDim.x) {
    int i=start+lane;
    const Packet* prev=i>0 && i<n && rows[i-1].next==i ? rows+i-1 : nullptr;
    Word tag=i<n ? describe(rows[i],prev) : 0;
    int words=i<n ? length(tag) : 0;
    int inclusive=words;
#pragma unroll
    for (int d=1;d<32;d*=2) {
      int a=__shfl_up_sync(0xffffffffu,inclusive,d);
      if (lane>=d) inclusive+=a;
    }
    int base=lane==31 ? atomicAdd(&counts->words,inclusive) : 0;
    base=__shfl_sync(0xffffffffu,base,31);
    if (i>=n) continue;
    if (base+inclusive>capacity-indexWords(n)) { fail(stats,fault); continue; }
    unsigned offset=base+inclusive-words;
    auto* index=reinterpret_cast<unsigned char*>(out)+sizeof(unsigned)*i;
    memcpy(index,&offset,sizeof offset);
    if (i==n-1 && (n&1)) {
      unsigned zero=0;
      memcpy(index+sizeof(unsigned),&zero,sizeof zero);
    }
    encode(out+indexWords(n)+offset,tag,rows[i]);
  }
}

// A separate launch checks the actual stored bytes against the original
// compact output for every transfer, including timed runs.
__global__ void verify(const Packet* rows,const Word* data,const Reduction* counts,Counters* stats) {
  int n=counts->saved;
  if (stats->failed || n<=0 || n>maxRecords) return;
  int size=indexWords(n)+counts->words;
  if (size>capacity) { fail(stats,fault); return; }
  for (int i=blockIdx.x*blockDim.x+threadIdx.x;i<n;i+=blockDim.x*gridDim.x) {
    const Packet* prev=i && rows[i-1].next==i ? rows+i-1 : nullptr;
    Packet decoded;
    if (!decode(data,size,n,i,prev,decoded) || !equal(decoded,rows[i])) fail(stats,fault);
  }
}

// During a shadow run the lane stays leased until the CPU has walked
// the *downloaded* journal by logical index. The compare stream uses
// bounded host storage even if the response fills a complete bank.
inline void audit(const Packet* original,const Response& r,cudaStream_t stream) {
  int span=std::min(r.count,16384);
  std::vector<Packet> reference(span);
  Cursor cursor;
  for (int first=0;first<r.count;first+=span) {
    int n=std::min(r.count-first,span);
    check(cudaMemcpyAsync(reference.data(),original+first,n*sizeof(Packet),cudaMemcpyDeviceToHost,stream));
    check(cudaStreamSynchronize(stream));
    for (int k=0;k<n;++k) {
      const auto& got=cursor.get(r,first+k);
      require(equal(got,reference[k]),"CPU journal changed a packet");
    }
  }
}
} // namespace odd::delta
