#pragma once
#include <string.h>
#if !defined(G5_INDEX) || !defined(G5_EMPTY)
#error G5_PASSIVE requires G5_INDEX and G5_EMPTY
#endif

namespace odd {
// Only the compact response uses this encoding. A negative count tags
// two childless steps. Each has a four-bit process and eight-bit draw
// count. The existing next, key, volume, event and score index survive.
// Store all twenty binary64 values without conversion. The integer
// slots below are byte storage, including for signed zero.
namespace passive {
static_assert(sizeof(int)==4 && sizeof(double)==8);

SHOWER_HD inline void split(double value,int& lo,int& hi) {
  int words[2];
  memcpy(words,&value,sizeof value);
  lo=words[0];
  hi=words[1];
}
SHOWER_HD inline double join(int lo,int hi) {
  int words[]={lo,hi};
  double value;
  memcpy(&value,words,sizeof value);
  return value;
}
SHOWER_HD inline std::uint64_t bits(double value) {
  std::uint64_t n;
  memcpy(&n,&value,sizeof n);
  return n;
}
SHOWER_HD inline bool same(Vec a,Vec b) {
  return bits(a.x)==bits(b.x) && bits(a.y)==bits(b.y) && bits(a.z)==bits(b.z);
}

// The preceding packet is always present, even for the first pair.
// The native charged processes use small signed indices. Committed
// photons have four-digit process codes. The reader also checks PDG.
// Check every field we will derive or fill with a constant on replay.
SHOWER_HD inline bool eligible(const Packet& prev,const Packet& p,const Node* nodes) {
  if (p.process < -4 || p.process>5 || p.draws<0 || p.draws>255 ||
      p.count || p.offset || p.boundary || p.atRest || p.late ||
      p.transfer!=Transfer::none || p.atom || p.shell || bits(p.binding) ||
      p.before<0 || p.after!=p.before || nodes[p.before].readout.collection>=0 ||
      bits(p.path)!=bits(p.last)) return false;
#ifdef G5_READBACK
  if (p.hit!=-1) return false;
#endif
  return prev.key==p.key && prev.after==p.before && !prev.stopped &&
         !prev.atRest && !prev.late && prev.transfer==Transfer::none &&
         p.step==prev.step+1 && p.counter==prev.counter+(p.draws+1)/2 &&
         same(prev.end,p.pre);
}

SHOWER_HD inline int tag(const Packet& p) { return ((p.process+4)<<8)|p.draws; }
SHOWER_HD inline Packet encode(const Packet& a,const Packet& b) {
  Packet p=a;
  p.count=-1-(tag(a)|(tag(b)<<12));
  p.pre=b.end;
  split(b.dir.x,p.after,p.process);
  split(b.dir.y,p.offset,p.draws);
  split(b.dir.z,p.atom,p.shell);
  p.step=bits(b.time);
  p.counter=bits(b.energy);
  p.last=b.deposit;
  p.binding=b.path;
  p.stopped=b.stopped;
  p.next=b.next;
  return p;
}

SHOWER_HD inline void decode(const Packet& p,bool second,Vec pre,std::uint64_t step,
                             std::uint64_t counter,Packet& r) {
  const int label=((-1-p.count)>>(second ? 12 : 0))&4095;
  r.key=p.key;
#ifdef G5_DUAL
  r.event=p.event;
#endif
#ifdef G5_READBACK
  r.hit=p.hit;
#endif
  r.before=r.after=p.before;
  r.next=p.next;
  r.transfer=Transfer::none;
  r.atRest=r.late=r.boundary=false;
  r.stopped=second && p.stopped;
  r.atom=r.shell=r.count=r.offset=0;
  r.binding=0.;
  r.process=(label>>8)-4;
  r.draws=label&255;
  r.step=step+1;
  r.counter=counter+(r.draws+1)/2;
  r.pre=pre;
  if (second) {
    r.end=p.pre;
    r.dir={join(p.after,p.process),join(p.offset,p.draws),join(p.atom,p.shell)};
    memcpy(&r.time,&p.step,sizeof r.time);
    memcpy(&r.energy,&p.counter,sizeof r.energy);
    r.deposit=p.last;
    r.last=r.path=p.binding;
  } else {
    r.end=p.end;
    r.dir=p.dir;
    r.time=p.time;
    r.energy=p.energy;
    r.deposit=p.deposit;
    r.last=r.path=p.path;
  }
}

#ifdef G5_PASSIVE_CHECK
// Compare semantic fields, ignoring padding and links into the original
// trace. The encoder checks the surviving link to the rest of the list.
SHOWER_HD inline bool match(const Packet& a,const Packet& b) {
#ifdef G5_DUAL
  if (a.event!=b.event) return false;
#endif
#ifdef G5_READBACK
  if (a.hit!=b.hit) return false;
#endif
  return a.key==b.key && a.step==b.step && a.counter==b.counter &&
         same(a.pre,b.pre) && same(a.end,b.end) && same(a.dir,b.dir) &&
         bits(a.time)==bits(b.time) && bits(a.energy)==bits(b.energy) &&
         bits(a.deposit)==bits(b.deposit) && bits(a.path)==bits(b.path) &&
         bits(a.last)==bits(b.last) && bits(a.binding)==bits(b.binding) &&
         a.before==b.before && a.after==b.after && a.process==b.process &&
         a.offset==b.offset && a.count==b.count && a.draws==b.draws &&
         a.atom==b.atom && a.shell==b.shell && a.transfer==b.transfer &&
         a.atRest==b.atRest && a.late==b.late && a.stopped==b.stopped &&
         a.boundary==b.boundary;
}
SHOWER_HD inline bool roundTrip(const Packet& packed,const Packet& prev,
                                const Packet& a,const Packet& b) {
  Packet x,y;
  decode(packed,false,prev.end,prev.step,prev.counter,x);
  decode(packed,true,x.end,x.step,x.counter,y);
  return packed.next==b.next && match(x,a) && match(y,b);
}
#endif
}
}
