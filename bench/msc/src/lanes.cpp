// 4-lane replay of SampleScattering (docs/benchmarks/simd_events.md); compiled with -mavx2 -mno-fma -ffp-contract=off.
// Each lane takes the next call of its stream. A call that returns before SampleCosineTheta is finished at once in scalar code, as in
// Geant4, and the lane takes the following call. When every lane with calls left holds one, the four run together.
#include "Kernels.h"

#ifndef __AVX2__
#error "lanes.cpp needs -mavx2"
#endif

namespace g5msc {
void runLanes(const G4UrbanMscLanes::Params* const* p, CLHEP::MixMaxRng* const* e, G4UrbanMscLanes::Result* const* r,
              const size_t first[4], const size_t len[4], LaneStats& st) {
  size_t pos[4] = {0, 0, 0, 0};
  const G4UrbanMscLanes::Params* pp[4];
  CLHEP::MixMaxRng* ee[4];
  G4UrbanMscLanes::Result* rr[4];
  for (;;) {
    int lanes = 0;
    for (int k = 0; k < 4; ++k) {
      while (pos[k] < len[k]) {
        const size_t i = first[k] + pos[k]++;
        if (G4UrbanMscLanes::EarlyExit(*p[i])) { G4UrbanMscLanes::Init(*p[i], *r[i]); ++st.early; continue; }
        pp[k] = p[i]; ee[k] = e[i]; rr[k] = r[i]; lanes |= 1 << k;
        break;
      }
      if (!(lanes >> k & 1)) { pp[k] = pp[0]; ee[k] = nullptr; rr[k] = nullptr; }  // an empty lane reads lane 0's inputs, masked
    }
    if (!lanes) break;
    for (int k = 0; k < 4; ++k) if (!(lanes >> k & 1)) { for (int j = 0; j < 4; ++j) if (lanes >> j & 1) { pp[k] = pp[j]; break; } }
    G4UrbanMscLanes::SampleScattering4(pp, ee, rr, lanes);
    ++st.rounds; st.busy += __builtin_popcount(lanes);
  }
}
}  // namespace g5msc
