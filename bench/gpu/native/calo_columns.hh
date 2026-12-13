#pragma once
#include "../shower/scoring.hh"
#include <cstddef>

namespace odd::columnar {

// Two contiguous copies per group. Arrays run from most to least aligned.
// The relation for hit k is [begin[k], end[k]) in its contribution table.
// An event and collection occupy contiguous ranges in both tables.
struct Parts {
  static constexpr std::size_t bytes=64;
  std::uint64_t *track,*parent;
  double *x,*y,*z; // exact step midpoint in mm
  unsigned *root,*step;
  int *pdg,*creator;
  float *time,*energy; // ns, GeV
};
struct Hits {
  static constexpr std::size_t bytes=40;
  std::uint64_t* id;
  unsigned* event;
  int* collection;
  float *x,*y,*z,*energy;
  unsigned *begin,*end;
};
static_assert(sizeof(std::uint64_t)==8 && sizeof(double)==8 && sizeof(int)==4 && sizeof(float)==4);
static_assert(Parts::bytes<=sizeof(shower::Contribution) && Hits::bytes<=sizeof(shower::Cell));

template<class T> SHOWER_HD T* field(void* base,int count,int offset) {
  return reinterpret_cast<T*>(static_cast<unsigned char*>(base)+std::size_t(count)*offset);
}
SHOWER_HD inline Parts parts(void* p,int n) {
  return {field<std::uint64_t>(p,n,0),field<std::uint64_t>(p,n,8),
          field<double>(p,n,16),field<double>(p,n,24),field<double>(p,n,32),
          field<unsigned>(p,n,40),field<unsigned>(p,n,44),
          field<int>(p,n,48),field<int>(p,n,52),field<float>(p,n,56),field<float>(p,n,60)};
}
SHOWER_HD inline Hits hits(void* p,int n) {
  return {field<std::uint64_t>(p,n,0),field<unsigned>(p,n,8),field<int>(p,n,12),
          field<float>(p,n,16),field<float>(p,n,20),field<float>(p,n,24),field<float>(p,n,28),
          field<unsigned>(p,n,32),field<unsigned>(p,n,36)};
}

// An EDM4hep writer can slice the two tables together and rebase the
// relation indices. Resolve (event,track) with the final truth map before
// attaching a particle link. No transport key is a podio object index.
struct Collection {
  unsigned event;
  int collection;
  unsigned firstHit,endHit,firstPart,endPart;
  unsigned begin(const Hits& h,unsigned k) const { return h.begin[k]-firstPart; }
  unsigned end(const Hits& h,unsigned k) const { return h.end[k]-firstPart; }
};

template<class Visitor> inline void collections(const Hits& h,unsigned size,Visitor visit) {
  for (unsigned k=0;k<size;) {
    unsigned end=k+1;
    while (end<size && h.event[end]==h.event[k] && h.collection[end]==h.collection[k]) ++end;
    visit(Collection{h.event[k],h.collection[k],k,end,h.begin[k],h.end[end-1]});
    k=end;
  }
}

} // namespace odd::columnar
