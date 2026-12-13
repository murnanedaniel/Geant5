#pragma once
#include "track.hh"

namespace shower {
struct TransferStats {
  double kernelMs, roundTripMs;
  std::uint64_t inputBytes, outputBytes, peakBytes;
  unsigned registers, stackBytes;
  double occupancy;
};
constexpr int capacity = 131072;
struct DeviceAPI {
  int (*open)(const char* directory,const char* geometry,const char* alignment);
  int (*run)(int count,const Particle* input,Outcome* output,Contribution* hits,
             Score* scores,double* errors,TransferStats* stats);
  const char* (*error)();
};
}
extern "C" const shower::DeviceAPI* g5_shower_api();
