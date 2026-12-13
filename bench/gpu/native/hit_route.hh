#pragma once
#include <cstdint>

// A single receiver is allowed to consume the hint, synchronously,
// during one G4VSensitiveDetector::Hit call on the owning worker.
namespace odd::hitroute {
struct Receipt {
  const void* step{};
  const void* detector{};
  std::uint64_t cell{};
  int collection{};
  bool shadow{};
  bool used{};
  bool checked{};
  bool different{};
};
using Lookup = Receipt* (*)();
}
