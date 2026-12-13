#pragma once
namespace odd {
// The transport graph has ended. A subthreshold secondary with no
// sensitive response, no daughter and no return has no DD4hep truth
// record or references. Its birth still goes through the original stack.
__global__ void compact(Device d,Packet* output,Reduction* count) {
  const Trace& t=*d.trace;
  if (d.c->failed) return;
  for (int i=blockIdx.x*blockDim.x+threadIdx.x;i<t.roots+t.children;i+=blockDim.x*gridDim.x) {
    int head=t.heads[i];
    if (head<0) continue;
    if (head>=t.steps) { fail(d.c,8388608); return; }
#ifdef G5_DUAL
    const unsigned event=t.step[head].event;
#ifdef G5_ASYNC_SERVICE
    // Check even histories which will have no packets on the host.
    if (event!=t.firstEvent && event!=t.lastEvent) { fail(d.c,8388608); return; }
#endif
    Reduction* local=count+(event==t.firstEvent ? 1 : 2);
#else
    Reduction* local=count;
#endif
    bool empty=i>=t.roots;
#ifdef G5_AUDIT
    if (t.allCallbacks) empty=false;
#endif
    int pdg=0;
    if (empty) {
      auto& child=t.birth[i-t.roots].child;
      pdg=child.pdg;
      empty=(pdg==22 || pdg==11 || pdg==-11) && child.energy<100.;
    }
#ifdef G5_PASSIVE
    // Bits mark the first record of disjoint pairs. Keep later records
    // of long histories explicit. The input trace remains immutable.
    std::uint64_t pairs=0;
    int previous=-1;
    bool pending=false;
#endif
    int n=0,last=0;
    double deposit=0.;
    for (int j=head;j>=0;) {
      if (j>=t.steps) { fail(d.c,8388608); return; }
      const auto& p=t.step[j];
#ifdef G5_DUAL
      if (p.event!=event) { fail(d.c,8388608); return; }
#endif
      if (p.next!=-1 && p.next<=j) { fail(d.c,8388608); return; }
      ++n;
#ifdef G5_PASSIVE
      if (t.packedPairs && previous>=0 && n<=64 && pdg!=22) {
        const bool candidate=passive::eligible(t.step[previous],p,d.db.nav.geo.nodes);
        if (pending && candidate) {
          pairs|=std::uint64_t(1)<<(n-2);
          pending=false;
        } else pending=candidate && !p.stopped;
      }
      previous=j;
#endif
      if (empty) {
        if (p.key!=t.birth[i-t.roots].key) { fail(d.c,8388608); return; }
        if (p.count || p.late || p.transfer!=Transfer::none || p.before<0 ||
            (p.deposit>0 && d.db.nav.geo.nodes[p.before].readout.collection>=0)) empty=false;
        last=j;
        deposit+=p.deposit;
      }
      j=p.next;
    }
    if (empty && t.step[last].stopped) {
      t.heads[i]=-2;
      atomicAdd(&local->omitted,n);
      atomicAdd(&local->tracks,1);
      if (pdg==22) {
        atomicAdd(&local->photons,n);
        atomicAdd(&local->planes,int(t.step[last].step)-n);
      } else atomicAdd(&local->charged,n);
      add(&local->deposit,deposit);
      continue;
    }
#ifdef G5_PASSIVE
    if (pairs) {
      int slotsSaved=__popcll(pairs);
      atomicAdd(&local->omitted,slotsSaved);
      n-=slotsSaved;
    }
#endif
#ifdef G5_DUAL
    atomicAdd(&local->saved,n);
#endif
    int first=atomicAdd(&count->saved,n);
    if (first+n>t.steps) { fail(d.c,8388608); return; }
    t.heads[i]=first;
#if defined(G5_PASSIVE) && defined(G5_PASSIVE_CHECK)
    previous=-1;
#endif
    for (int j=head;j>=0;) {
      Packet p=t.step[j];
#ifdef G5_PASSIVE
      if (pairs&1) {
        const auto& b=t.step[p.next];
        p=passive::encode(p,b);
#ifdef G5_PASSIVE_CHECK
        if (t.packedPairs==2 && (previous<0 || !passive::roundTrip(p,t.step[previous],t.step[j],b))) {
          fail(d.c,1<<30);
          return;
        }
        j=t.step[j].next;
#endif
        pairs>>=1;
      }
      pairs>>=1;
#ifdef G5_PASSIVE_CHECK
      previous=j;
#endif
#endif
      j=p.next;
      p.next=j<0 ? -1 : first+1;
      output[first++]=p;
    }
  }
}
}
