// Scalar replay of SampleScattering (docs/benchmarks/simd_events.md); compiled with -march=x86-64 -mtune=generic -ffp-contract=off.
#include "Kernels.h"

namespace g5msc {
void runScalar(const G4UrbanMscLanes::Params* const* p, CLHEP::MixMaxRng* const* e, G4UrbanMscLanes::Result* const* r, size_t n) {
  for (size_t i = 0; i < n; ++i) G4UrbanMscLanes::SampleScatteringScalar(*p[i], e[i], *r[i]);
}
}  // namespace g5msc
