// Records of the Bertini capture (docs/benchmarks/bertini_capture.md), shared by the capture library and the replay.
#pragma once
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

#include "G4HadFinalState.hh"
#include "G4HadSecondary.hh"
#include "G4DynamicParticle.hh"
#include "G4ParticleDefinition.hh"

namespace g5cascade {

// FNV-1a over 64 bits, twice with different offsets, as one 128-bit value. It only has to tell outputs apart.
struct Hash {
  uint64_t a = 1469598103934665603ULL, b = 0x84222325cbf29ce4ULL;
  void bytes(const void* p, size_t n) {
    auto* c = static_cast<const unsigned char*>(p);
    for (size_t i = 0; i < n; ++i) { a = (a ^ c[i]) * 1099511628211ULL; b = (b ^ c[i]) * 0x100000001b3ULL; b ^= b >> 29; }
  }
  void d(double x) { bytes(&x, sizeof x); }
  void i(int64_t x) { bytes(&x, sizeof x); }
  void s(const std::string& x) { i(int64_t(x.size())); bytes(x.data(), x.size()); }
};

// Canonical bytes of a model's output: everything that G4HadronicProcess reads from it, except the transformation to the lab frame,
// which the process sets after the call.
inline void encodeOutput(const G4HadFinalState* r, std::vector<unsigned char>& out) {
  out.clear();
  auto put = [&](const void* p, size_t n) { auto* c = static_cast<const unsigned char*>(p); out.insert(out.end(), c, c + n); };
  auto d = [&](double x) { put(&x, sizeof x); };
  auto i = [&](int64_t x) { put(&x, sizeof x); };
  auto s = [&](const std::string& x) { i(int64_t(x.size())); put(x.data(), x.size()); };
  if (!r) { i(-1); return; }
  i(int(r->GetStatusChange())); d(r->GetEnergyChange());
  d(r->GetMomentumChange().x()); d(r->GetMomentumChange().y()); d(r->GetMomentumChange().z());
  d(r->GetWeightChange()); d(r->GetLocalEnergyDeposit());
  i(int64_t(r->GetNumberOfSecondaries()));
  for (size_t k = 0; k < r->GetNumberOfSecondaries(); ++k) {
    const G4HadSecondary* h = r->GetSecondary(k);
    const G4DynamicParticle* p = h->GetParticle();
    const G4ParticleDefinition* def = p->GetDefinition();
    i(def->GetPDGEncoding()); s(def->GetParticleName());
    d(p->GetMass()); d(p->GetCharge()); d(p->GetKineticEnergy());
    d(p->GetMomentumDirection().x()); d(p->GetMomentumDirection().y()); d(p->GetMomentumDirection().z());
    d(p->GetPolarization().x()); d(p->GetPolarization().y()); d(p->GetPolarization().z());
    d(h->GetTime()); d(h->GetWeight()); i(h->GetCreatorModelID());
    const G4ParticleDefinition* res = h->GetParentResonanceDef();
    s(res ? std::string(res->GetParticleName()) : std::string()); i(h->GetParentResonanceID());
  }
}

// One captured call. Written as: header, then the engine state before, then the output bytes if kept.
struct RecordHead {
  uint32_t magic = 0x47354342;  // "G5CB"
  uint32_t version = 1;
  uint64_t priority = 0;
  uint64_t runSeed = 0;
  int32_t event = 0;
  uint32_t ordinal = 0;         // number of the call within the event and thread
  int32_t instance = 0;         // index of the original Bertini instance in the walk
  int32_t thread = 0;
  int32_t pdg = 0;
  char particle[40] = {0};
  double ekin = 0, mom[4] = {0, 0, 0, 0}, dir[3] = {0, 0, 0}, bound = 0, time = 0;
  int32_t A = 0, Z = 0;
  uint64_t cpuNs = 0;
  uint64_t outA = 0, outB = 0, engA = 0, engB = 0;
  uint32_t nEngine = 0;
  uint32_t nOutput = 0;         // bytes of the output kept, 0 if only the hash
};

}  // namespace g5cascade
