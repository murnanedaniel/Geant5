// Include inside namespace odd after defining Device and childKey.
__device__ inline void capture(Device& d,const Particle& from,Outcome& o,
                               int volume,Vec pre,double last,bool fallback,int* base=nullptr) {
  if (!d.trace) return;
  int i=reserve(&d.trace->steps);
  if (i>=maxRecords) { fail(d.c,8192); return; }
  const auto& to=o.next;
  Packet p{};
  p.key=from.id.track;
#ifdef G5_DUAL
  p.event=unsigned(from.id.event);
#endif
#ifdef G5_INDEX
  p.next=-1;
  if (from.link<0) d.trace->heads[-1-from.link]=i;
  else {
    if (from.link>=i) { fail(d.c,2097152); return; }
    d.trace->step[from.link].next=i;
  }
  o.next.link=i;
#endif
  // A failed relocation can follow several completed photon crossings.
  // Only the uncommitted segment belongs to Geant4.
  bool advanced=from.id.pdg==22 && o.transfer==Transfer::ambiguous && to.step>from.step;
  if (fallback && !advanced) {
    p.transfer=Transfer::ambiguous;
    p.step=from.step;
    d.trace->step[i]=p;
    return;
  }
  p.pre=pre; p.before=volume; p.after=to.placement;
  p.step=to.step; p.counter=to.nextRandomBlock; p.time=to.timeNs;
  p.end=to.position; p.dir=to.direction; p.energy=to.kineticMeV;
  p.deposit=o.deposit; p.path=o.path; p.last=last;
  p.process=o.process; p.draws=o.draws;
  if (from.id.pdg!=22 && p.process==-4) {
    for (int j=0;j<4;++j) if (to.depth[j]==-1.) { p.process=j; break; }
  }
  p.atRest=to.atRest; p.late=o.late; p.stopped=o.terminated; p.boundary=to.boundary;
  p.transfer=o.transfer; p.atom=o.atom; p.shell=o.shell; p.binding=o.vacancyEnergy;
  p.count=o.count;
  if (p.count) {
    p.offset=atomicAdd(&d.trace->children,p.count);
    if (p.offset+p.count>maxEnds) { fail(d.c,16384); return; }
#ifdef G5_INDEX
    *base=d.trace->roots+p.offset;
    for (int j=0;j<p.count;++j) d.trace->heads[*base+j]=-1;
#endif
    for (int j=0;j<p.count;++j)
      d.trace->birth[p.offset+j]={o.children[j],childKey(from,j)};
  }
  d.trace->step[i]=p;
}
