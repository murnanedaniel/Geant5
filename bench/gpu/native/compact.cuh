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
#ifdef G5_DUAL
    atomicAdd(&local->saved,n);
#endif
    int first=atomicAdd(&count->saved,n);
    if (first+n>t.steps) { fail(d.c,8388608); return; }
    t.heads[i]=first;
    for (int j=head;j>=0;) {
      Packet p=t.step[j];
      j=p.next;
      p.next=j<0 ? -1 : first+1;
      output[first++]=p;
    }
  }
}
}
