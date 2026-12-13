#pragma once
#include <cstddef>
#include <string.h>
#include <stdexcept>

#if !defined(G5_EMPTY) || !defined(G5_INDEX) || defined(G5_PASSIVE) || defined(G5_DUAL) || defined(G5_READBACK) || defined(G5_AUDIT)
#error "The journal requires the single-event indexed compact service"
#endif

namespace odd::delta {
using Word=std::uint64_t;
static_assert(sizeof(Packet)==192 && sizeof(Word)==8 && sizeof(double)==8 && sizeof(int)==4);

// One index per original packet. The second half of the last index word
// is unused for odd counts. Offsets are relative to the payload.
SHOWER_HD inline int indexWords(int count) { return (count+1)/2; }
SHOWER_HD inline Word bits(double v) {
  Word w;
  memcpy(&w,&v,sizeof w);
  return w;
}
SHOWER_HD inline double value(Word w) {
  double v;
  memcpy(&v,&w,sizeof v);
  return v;
}
SHOWER_HD inline int signedBits(unsigned u) {
  int v;
  memcpy(&v,&u,sizeof v);
  return v;
}
SHOWER_HD inline bool same(Vec a,Vec b) {
  return bits(a.x)==bits(b.x) && bits(a.y)==bits(b.y) && bits(a.z)==bits(b.z);
}
// All semantic fields, including the next logical packet, regardless of
// whether the reader normally uses a field for this process.
SHOWER_HD inline bool equal(const Packet& a,const Packet& b) {
  return a.key==b.key && a.step==b.step && a.counter==b.counter &&
    same(a.pre,b.pre) && same(a.end,b.end) && same(a.dir,b.dir) &&
    bits(a.time)==bits(b.time) && bits(a.energy)==bits(b.energy) &&
    bits(a.deposit)==bits(b.deposit) && bits(a.path)==bits(b.path) &&
    bits(a.last)==bits(b.last) && bits(a.binding)==bits(b.binding) &&
    a.before==b.before && a.after==b.after && a.process==b.process &&
    a.offset==b.offset && a.count==b.count && a.draws==b.draws &&
    a.atom==b.atom && a.shell==b.shell && a.next==b.next &&
    a.transfer==b.transfer && a.atRest==b.atRest && a.late==b.late &&
    a.stopped==b.stopped && a.boundary==b.boundary;
}

// Lower bits contain placement, draws, process, transfer, status and
// daughter count. A field can be inferred only after an exact comparison.
constexpr Word terminal=1ull<<49, anchor=1ull<<50, advance=1ull<<51,
               links=1ull<<52, atomicFields=1ull<<53, sameLength=1ull<<54,
               zeroEnergy=1ull<<55, zeroDeposit=1ull<<56, sameDirection=1ull<<57,
               verbatim=1ull<<63;
constexpr int fullWords=1+sizeof(Packet)/sizeof(Word);
SHOWER_HD inline int length(Word tag) {
  if (tag&verbatim) return fullWords;
  // Header, end, direction, time, energy, deposit and path.
  return 11+4*bool(tag&anchor)+!bool(tag&advance)+bool(tag&links)+2*bool(tag&atomicFields)
           +!bool(tag&sameLength)-bool(tag&zeroEnergy)-bool(tag&zeroDeposit)-3*bool(tag&sameDirection);
}
SHOWER_HD inline Vec getVec(const Word*& p) {
  Vec v{value(p[0]),value(p[1]),value(p[2])};
  p+=3;
  return v;
}
SHOWER_HD inline bool decode(const Word* base,int words,int count,int i,const Packet* prev,Packet& p) {
  if (i<0 || i>=count || words<=indexWords(count)) return false;
  unsigned offset;
  memcpy(&offset,reinterpret_cast<const unsigned char*>(base)+sizeof(unsigned)*i,sizeof offset);
  unsigned size=words-indexWords(count);
  if (offset>=size) return false;
  const Word* in=base+indexWords(count)+offset;
  Word tag=*in++;
  if (length(tag)>size-offset) return false;
  if (tag&verbatim) {
    memcpy(&p,in,sizeof p);
    return p.next==-1 || (p.next==i+1 && p.next<count);
  }
  if ((!prev || prev->next!=i) && (!(tag&anchor) || (tag&(advance|sameDirection)))) return false;
  p.before=int(tag&65535);
  p.draws=int((tag>>16)&511);
  p.process=int((tag>>25)&16383)-4;
  p.transfer=Transfer((tag>>39)&15);
  p.atRest=(tag>>43)&1;
  p.late=(tag>>44)&1;
  p.stopped=(tag>>45)&1;
  p.boundary=(tag>>46)&1;
  p.count=int((tag>>47)&3);
  p.next=tag&terminal ? -1 : i+1;
  if (p.next>=count || p.count>2) return false;
  if (tag&anchor) {
    p.key=*in++;
    p.pre=getVec(in);
  } else {
    p.key=prev->key;
    p.pre=prev->end;
  }
  if (tag&advance) {
    p.step=prev->step+1;
    p.counter=prev->counter+(p.draws+1)/2;
  } else {
    Word clocks=*in++;
    p.step=unsigned(clocks);
    p.counter=clocks>>32;
  }
  if (tag&links) {
    Word extra=*in++;
    p.after=signedBits(unsigned(extra));
    p.offset=signedBits(unsigned(extra>>32));
  } else { p.after=p.before; p.offset=0; }
  if (tag&atomicFields) {
    Word extra=*in++;
    p.atom=signedBits(unsigned(extra));
    p.shell=signedBits(unsigned(extra>>32));
    p.binding=value(*in++);
  } else { p.atom=p.shell=0; p.binding=0.; }
  p.end=getVec(in);
  p.dir=tag&sameDirection ? prev->dir : getVec(in);
  p.time=value(*in++);
  p.energy=tag&zeroEnergy ? 0. : value(*in++);
  p.deposit=tag&zeroDeposit ? 0. : value(*in++);
  p.path=value(*in++);
  p.last=tag&sameLength ? p.path : value(*in++);
  return in==base+indexWords(count)+offset+length(tag);
}

// The previous state comes only from this decoded device history.
// A Geant4 track can have normalized its direction before the first read.
struct Cursor {
  Packet rows[2];
  int turn=0;
  const Packet& get(const Response& r,int i) {
    if (i<0 || i>=r.count) throw std::runtime_error("history index");
    if (!r.journal) return r.steps[i];
    auto& out=rows[turn&1];
    const Packet* prev=turn ? &rows[1-(turn&1)] : nullptr;
    if (!decode(r.journal,r.words,r.count,i,prev,out))
      throw std::runtime_error("malformed device history");
    ++turn;
    return out;
  }
};
} // namespace odd::delta
