// Records of G4UrbanMscModel::SampleScattering calls (docs/benchmarks/simd_events.md).
// Written by libGeant5MscCapture, read by g5_msc_replay. The model inputs and outputs are the structs of the
// replay header G4UrbanMscLanes.hh (stack/patches/geant4/screen/urban-msc-lanes.patch).
#pragma once
#include <cstdint>

#include "G4UrbanMscLanes.hh"

namespace g5msc {

constexpr int kEngineWords = 38;  // MixMaxRng::put(): id, 17 x (low, high), counter, sumtot (low, high)

struct Record {
  uint64_t runSeed;
  int32_t event;     // event id
  int32_t thread;
  uint64_t ordinal;  // number of the call within the event
  uint32_t window;   // ordinal / window length
  uint32_t pid;      // process of the run
  G4UrbanMscLanes::Params in;
  G4UrbanMscLanes::Result out;
  uint32_t engIn[kEngineWords];
  uint32_t engOut[kEngineWords];
};

}  // namespace g5msc
