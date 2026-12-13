#pragma once
#include <G4Track.hh>
#include <array>
#include <cstdint>
#include <cstring>

namespace birthslots {
// Only the random address uses this table. No slot contains a track,
// a decision, a length or a record of which side used it. Claimed
// blocks are private to one execution of one event.
struct Blocks {
  static constexpr int span=32, size=1<<19;
  std::array<unsigned char,size> used{};
  std::uint64_t signature=0;
  long taken=0,collided=0,redirected=0;
  static std::uint64_t mix(std::uint64_t x) {
    x=(x^(x>>30))*0xbf58476d1ce4e5b9ULL;
    x=(x^(x>>27))*0x94d049bb133111ebULL;
    return x^(x>>31);
  }
  void reset() { used.fill(0); taken=collided=redirected=0; }
  bool start(const G4Track& t) {
    const auto x=t.GetPosition();
    // Choose which uniforms to share. Every track is transported.
    if (x.perp2()>1250.*1250. || std::abs(x.z())>3200.) return false;
    const auto u=t.GetMomentumDirection();
    signature=mix(static_cast<unsigned>(t.GetDefinition()->GetPDGEncoding()));
    for (auto z:{x.x(),x.y(),x.z(),u.x(),u.y(),u.z(),t.GetGlobalTime(),t.GetKineticEnergy()}) {
      std::uint64_t bits;
      std::memcpy(&bits,&z,sizeof bits);
      signature=mix(signature^bits);
    }
    return true;
  }
  int claim(unsigned block) {
    unsigned index=unsigned(mix(signature+block*0x9e3779b97f4a7c15ULL)) & (size-1);
#ifdef G5_BIRTH_RETRY
    if (used[index]) {
      // The odd stride visits distinct slots. Only this execution
      // owns the bitmap, and no random value is read during probing.
      const unsigned stride=unsigned(mix(signature^block^0xb290c19fULL))|1u;
      for (int i=1;i<32 && used[index];++i) index=(index+stride)&(size-1);
      if (!used[index]) ++redirected;
    }
#endif
    if (used[index]) { ++collided; return -1; }
    used[index]=1;
    ++taken;
    return index*span;
  }
};
}
