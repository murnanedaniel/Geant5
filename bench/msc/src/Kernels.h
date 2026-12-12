// Drivers of the replay kernels (docs/benchmarks/simd_events.md). scalar.cpp is compiled with the target flags of the official build,
// lanes.cpp with -mavx2 -mno-fma; both without contraction of multiply-add.
#pragma once
#include <cstddef>
#include <cstdint>

#include "CLHEP/Random/MixMaxRng.h"
#include "G4UrbanMscLanes.hh"

namespace g5msc {

struct LaneStats { uint64_t rounds = 0, busy = 0, early = 0; };

// n calls, in order.
void runScalar(const G4UrbanMscLanes::Params* const* p, CLHEP::MixMaxRng* const* e, G4UrbanMscLanes::Result* const* r, size_t n);

// Four streams of calls, one per lane. Stream k is the calls first[k] .. first[k] + len[k] - 1 of the arrays.
void runLanes(const G4UrbanMscLanes::Params* const* p, CLHEP::MixMaxRng* const* e, G4UrbanMscLanes::Result* const* r,
              const size_t first[4], const size_t len[4], LaneStats& st);

}  // namespace g5msc
