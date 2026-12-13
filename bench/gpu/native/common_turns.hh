#pragma once
// Private addresses for a development-only common random number test.
// A consumer can only read a dense array of uniforms. No keys, counts,
// track flags, eligibility decisions or occupied positions are exported.
#include <CLHEP/Random/MixMaxRng.h>
#include <G4LogicalVolume.hh>
#include <G4Region.hh>
#include <G4Track.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VTouchable.hh>
#include <Randomize.hh>
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <random>
#include <stdexcept>
#include <vector>

namespace commonturns {
struct Plan {
  // Units of 2^24 doubles including the old direct primary rectangle.
  // The other four ranges contain the tracker, non-EM, other EM, and
  // in the all-turn control only, calorimeter EM. No collision or
  // change in one of the last three ranges can perturb the tracker.
  static constexpr int unit=1<<24, span=16;
#ifdef G5_ALL_TURNS
  static constexpr int lanes=4, units=13;
#else
  static constexpr int lanes=3, units=5;
#endif
  static constexpr int words=unit*units;
  enum {tracker, otherSpecies, outer, calorimeter};
  static constexpr int start[5]={1,2,4,5,13};
  struct Account {
    long turns{},claims{},redirects{},misses{},draws{},local{};
  };
  std::array<Account,lanes> totals{};
  std::vector<unsigned char> used;
  int lane{},offset{},index{},remaining{};
  long spill{},resumed{},excluded{};
  std::uint64_t signature{};
  static std::uint64_t mix(std::uint64_t x) {
    x=(x^(x>>30))*0xbf58476d1ce4e5b9ULL;
    x=(x^(x>>27))*0x94d049bb133111ebULL;
    return x^(x>>31);
  }
  void reset() {
    used.assign((words-unit)/span,0);
    totals={};
    spill=resumed=excluded=0;
  }
  static void pad(std::vector<double>& table,int event) {
    // Keep padding on the original engine's support. Never send the
    // independent event seed to a consumer, including in job logs.
    if (event<0 || event>=32 || table.size()!=words ||
        !dynamic_cast<CLHEP::MixMaxRng*>(G4Random::getTheEngine()))
      throw std::runtime_error("unexpected pilot engine or event");
    std::random_device entropy;
    const long seed=0x40000000u | ((entropy() & 0x01ffffffu)<<5) | unsigned(event);
    CLHEP::MixMaxRng auxiliary(seed);
    for (int i=0;i<words;i+=unit) auxiliary.flatArray(unit,table.data()+i);
  }
  static bool inCalo(const G4Track& t) {
    // This controls only the uniform source. Never change a track.
    if (!t.GetTouchable()) return false;
    auto* volume=t.GetTouchable()->GetVolume();
    if (!volume || !volume->GetLogicalVolume()) return false;
    auto* r=volume->GetLogicalVolume()->GetRegion();
    if (!r) return false;
    const auto& name=r->GetName();
    return name=="ECalBarrelRegion" || name=="ECalEndcapRegion" ||
           name=="HCalBarrelRegion" || name=="HCalEndcapRegion" ||
           name=="G5AbsorberECal" || name=="G5AbsorberHCal";
  }
  bool begin(const G4Track& t,bool primary) {
    const auto x=t.GetPosition();
    const int pdg=t.GetDefinition()->GetPDGEncoding();
    const int step=t.GetCurrentStepNumber();
    const bool inside=x.perp2()<=1250.*1250. && std::abs(x.z())<=3200.;
    if (primary || inside) lane=tracker;
    else if (pdg!=11 && pdg!=-11 && pdg!=22) lane=otherSpecies;
    else lane=inCalo(t) ? calorimeter : outer;
    if (lane>=lanes) { ++excluded; return false; }
    // An initial primary uses its original row first. Excess draws
    // enter the same tracker pool with a separate address by row.
    if (primary) signature=mix(0x7000000000000000ULL+unsigned(t.GetTrackID()));
    else {
      signature=mix(unsigned(pdg) | (std::uint64_t(unsigned(step))<<32));
      const auto u=t.GetMomentumDirection();
      for (double z:{x.x(),x.y(),x.z(),u.x(),u.y(),u.z(),t.GetGlobalTime(),t.GetKineticEnergy()}) {
        std::uint64_t bits;
        std::memcpy(&bits,&z,sizeof bits);
        signature=mix(signature^bits);
      }
    }
    ++totals[lane].turns;
    if (step) ++resumed;
    index=remaining=0;
    return true;
  }
  int claim() {
    auto& c=totals[lane];
    const unsigned first=(start[lane]-1)*(unit/span);
    const unsigned size=(start[lane+1]-start[lane])*(unit/span);
    const auto h=mix(signature+std::uint64_t(index++)*0x9e3779b97f4a7c15ULL);
    const unsigned stride=unsigned(h>>32)|1u;
    // Each range is a power of two. The odd stride samples distinct
    // blocks in this turn without inspecting their values.
    unsigned k=unsigned(h)&(size-1);
#ifdef G5_LONG_PROBE
    constexpr int attempts=2048;
#else
    constexpr int attempts=64;
#endif
    for (int i=0;i<attempts;++i,k=(k+stride)&(size-1)) {
      auto& busy=used.at(first+k);
      if (busy) continue;
      busy=1;
      ++c.claims;
      if (i) ++c.redirects;
      return unit+int(first+k)*span;
    }
    ++c.misses;
    return -1;
  }
  int reserve(bool overflow) {
    if (!remaining) { offset=claim(); remaining=span; }
    const int j=span-remaining;
    --remaining;
    if (overflow) ++spill;
    if (offset<0) { ++totals[lane].local; return -1; }
    ++totals[lane].draws;
    return offset+j;
  }
  void report(int event) const {
    for (int i=0;i<lanes;++i) {
      const auto& c=totals[i];
      std::printf("G5_POOL event=%d lane=%d turns=%ld claims=%ld redirects=%ld misses=%ld draws=%ld local=%ld\n",
                  event,i,c.turns,c.claims,c.redirects,c.misses,c.draws,c.local);
    }
    std::printf("G5_TURNS event=%d spill=%ld resumed=%ld excluded=%ld\n",event,spill,resumed,excluded);
  }
};
} // namespace commonturns
