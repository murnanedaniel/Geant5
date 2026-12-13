#pragma once
namespace odd::branch {
constexpr unsigned open=1u<<31;
constexpr unsigned parentMask=open-1;
static_assert(maxRecords<parentMask && sizeof(Packet)==192);
static_assert(offsetof(Packet,branch)==172 && offsetof(Packet,binding)==176);

// The compacting kernel has finished. Each nonempty descendant's first
// packet has one parent. An omitted leaf has no daughter, sensitive hit
// or return. Every other missing history forces ordinary playback.
__global__ void link(Device d,Packet* steps,const Reduction* counts) {
  if (d.c->failed) return;
  const auto& trace=*d.trace;
  const auto limit=d.db.nodeBytes/sizeof(Node);
  for (int i=blockIdx.x*blockDim.x+threadIdx.x;i<trace.roots+trace.children;i+=blockDim.x*gridDim.x) {
    int first=trace.heads[i];
    if (first<0) continue;
    if (first>=counts->saved) { fail(d.c,1<<30); return; }
    bool eligible=i>=trace.roots;
    if (eligible) {
      const auto& child=trace.birth[i-trace.roots].child;
      eligible=(child.pdg==11 || child.pdg==-11 || child.pdg==22) &&
               child.energy>=0 && child.energy<100.;
    }
    auto key=steps[first].key;
    for (int j=first;j>=0;) {
      const auto& r=steps[j];
      if (r.key!=key || r.count<0 || r.count>2 ||
          (r.count && (r.offset<0 || r.offset>trace.children-r.count)) ||
          (r.next!=-1 && (r.next!=j+1 || r.next>=counts->saved))) {
        fail(d.c,1<<30); return;
      }
      if (r.transfer!=Transfer::none || r.late || !(r.time<=25.5) ||
          unsigned(r.before)>=limit || unsigned(r.after)>=limit || !(r.deposit>=0.) ||
          (r.deposit>0 && d.db.nav.geo.nodes[r.before].readout.collection>=0) ||
          r.stopped!=(r.next==-1)) eligible=false;
      for (int k=0;k<r.count;++k) {
        int slot=trace.roots+r.offset+k;
        int head=trace.heads[slot];
        if (slot<=i || head>=counts->saved || head< -2) { fail(d.c,1<<30); return; }
        if (head==-1) eligible=false;
        else if (head>=0) {
          if (steps[head].key!=trace.birth[slot-trace.roots].key ||
              (atomicOr(&steps[head].branch,unsigned(first+1))&parentMask)) {
            fail(d.c,1<<30); return;
          }
        }
      }
      j=r.next;
    }
    if (!eligible) atomicOr(&steps[first].branch,open);
  }
}

// Mark all ancestors of a nonterminal or observable history. Once the
// flag was set, the first writer already owns the rest of the ascent.
// The strict birth-slot ordering above rules out cycles.
__global__ void propagate(Device d,Packet* steps,const Reduction* counts) {
  if (d.c->failed) return;
  const auto& trace=*d.trace;
  for (int i=blockIdx.x*blockDim.x+threadIdx.x;i<trace.roots+trace.children;i+=blockDim.x*gridDim.x) {
    int head=trace.heads[i];
    if (head<0) continue;
    unsigned state=atomicOr(&steps[head].branch,0u);
    if ((i>=trace.roots)!=bool(state&parentMask)) { fail(d.c,1<<30); return; }
    if (!(state&open)) continue;
    while (unsigned parent=state&parentMask) {
      if (parent>unsigned(counts->saved)) { fail(d.c,1<<30); return; }
      state=atomicOr(&steps[parent-1].branch,open);
      if (state&open) break;
    }
  }
}
}
