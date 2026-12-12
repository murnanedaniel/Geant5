// Capture of G4UrbanMscModel::SampleScattering calls in the official run (docs/benchmarks/simd_events.md).
//
// G5MscRunAction, at the start of each worker run, finds every G4UrbanMscModel and G4UrbanFluctuation of the thread through the
// processes of all particles and swaps the pointer to their virtual table for that of a derived class without data members. The derived
// classes count calls per event (ComputeTruePathLengthLimit, SampleScattering, SampleFluctuations, SampleGlandz) and forward each call
// once to the original function. Nothing is copied and no random number is drawn. With record > 0, SampleScattering of e- and e+ also
// writes whole windows of consecutive calls: the inputs (model members, the energy at the end of the step and the transport mean free
// path there, as SampleScattering computes them), the engine state, and every output. The energy and mean free path are computed by the
// same model functions before the call, with the same arguments; their caches end in the same state. The bit-identity test of the record
// job checks that the run does not change.
//
// The model members are private. This file reads them by including G4UrbanMscModel.hh with private and protected defined as public,
// after every header it depends on, so that only that class is affected. Measurement code only; never part of a production build.
#include <DDG4/Factories.h>
#include <DDG4/Geant4RunAction.h>

#include "G4DynamicParticle.hh"
#include "G4Event.hh"
#include "G4EventManager.hh"
#include "G4Exception.hh"
#include "G4Material.hh"
#include "G4MaterialCutsCouple.hh"
#include "G4ParticleChangeForMSC.hh"
#include "G4ParticleDefinition.hh"
#include "G4ParticleTable.hh"
#include "G4Positron.hh"
#include "G4Electron.hh"
#include "G4ProcessManager.hh"
#include "G4Threading.hh"
#include "G4Track.hh"
#include "G4UniversalFluctuation.hh"
#include "G4UrbanFluctuation.hh"
#include "G4VEnergyLossProcess.hh"
#include "G4VMscModel.hh"
#include "G4VMultipleScattering.hh"
#include "Randomize.hh"

#include <atomic>
#include <cstdio>
#include <cstring>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <typeinfo>
#include <unistd.h>
#include <vector>

#define private public
#define protected public
#include "G4UrbanMscModel.hh"
#undef private
#undef protected

#include "MscRecord.h"

namespace g5msc {

uint64_t mix(uint64_t x) {  // splitmix64
  x += 0x9e3779b97f4a7c15ULL; x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL; x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL; return x ^ (x >> 31);
}

[[noreturn]] void refuse(const std::string& why) {
  std::printf("G5_MSC REFUSED: %s\n", why.c_str()); std::fflush(stdout);
  G4Exception("G5Msc", "g5m001", FatalException, why.c_str());
  std::_Exit(1);
}

struct Config {
  double fraction = 0;   // fraction of windows recorded
  uint32_t window = 2048;
  uint64_t maxRecords = 0;
  uint64_t runSeed = 0;
  std::string dir;
};

struct Counts { uint64_t limit = 0, scatter = 0, fluct = 0, glandz = 0, limitOther = 0, scatterOther = 0, fluctOther = 0, recorded = 0; };

struct ThreadState {
  int thread = -1;
  int event = -1;
  Counts c;
  std::vector<std::pair<int, Counts>> done;
  std::FILE* rec = nullptr;
  uint64_t written = 0;
  bool windowOn = false;
  uint32_t windowNo = ~0u;
  Config cfg;
};
thread_local ThreadState ts;
std::atomic<int> threadCounter{0};
std::mutex gmutex;

inline void onEvent() {
  const G4Event* ev = G4EventManager::GetEventManager()->GetConstCurrentEvent();
  const int e = ev ? ev->GetEventID() : -1;
  if (e != ts.event) {
    if (ts.event >= 0 || ts.c.limit || ts.c.scatter || ts.c.fluct) ts.done.emplace_back(ts.event, ts.c);
    ts.event = e; ts.c = Counts(); ts.windowNo = ~0u; ts.windowOn = false;
  }
}

bool isElectron(const G4ParticleDefinition* p) { return p == G4Electron::Electron() || p == G4Positron::Positron(); }

void putEngine(uint32_t* w) {
  const std::vector<unsigned long> v = G4Random::getTheEngine()->put();
  if (v.size() != size_t(kEngineWords)) refuse("engine state of " + std::to_string(v.size()) + " words");
  for (int k = 0; k < kEngineWords; ++k) {
    if (v[k] >> 32) refuse("engine word above 32 bits");
    w[k] = uint32_t(v[k]);
  }
}

class G5UrbanRec : public G4UrbanMscModel {
public:
  using G4UrbanMscModel::G4UrbanMscModel;
  G4ThreeVector& SampleScattering(const G4ThreeVector& oldDirection, G4double safety) override;
  G4double ComputeTruePathLengthLimit(const G4Track& track, G4double& currentMinimalStep) override;
};

class G5UrbanFlucRec : public G4UrbanFluctuation {
public:
  using G4UrbanFluctuation::G4UrbanFluctuation;
  G4double SampleFluctuations(const G4MaterialCutsCouple* couple, const G4DynamicParticle* dp, const G4double tcut, const G4double tmax,
                              const G4double length, const G4double meanEloss) override;
  G4double SampleGlandz(CLHEP::HepRandomEngine* rndm, const G4Material* mat, const G4double tcut) override;
};

G4double G5UrbanRec::ComputeTruePathLengthLimit(const G4Track& track, G4double& currentMinimalStep) {
  onEvent();
  if (isElectron(track.GetDefinition())) ++ts.c.limit; else ++ts.c.limitOther;
  return G4UrbanMscModel::ComputeTruePathLengthLimit(track, currentMinimalStep);
}

G4ThreeVector& G5UrbanRec::SampleScattering(const G4ThreeVector& oldDirection, G4double safety) {
  onEvent();
  if (!isElectron(particle)) { ++ts.c.scatterOther; return G4UrbanMscModel::SampleScattering(oldDirection, safety); }
  const uint64_t ordinal = ts.c.scatter++;
  bool record = false;
  if (ts.rec) {
    const uint32_t w = uint32_t(ordinal / ts.cfg.window);
    if (w != ts.windowNo) {
      ts.windowNo = w;
      const uint64_t prio = mix(ts.cfg.runSeed ^ mix(uint64_t(uint32_t(ts.event)) ^ mix(w)));
      ts.windowOn = double(prio) < ts.cfg.fraction * 18446744073709551616.0 && ts.written + ts.cfg.window <= ts.cfg.maxRecords;
    }
    record = ts.windowOn;
  }
  if (!record) return G4UrbanMscModel::SampleScattering(oldDirection, safety);

  if (rndmEngineMod != G4Random::getTheEngine()) refuse("the model engine is not the thread engine");
  Record R;
  std::memset(&R, 0, sizeof R);
  R.runSeed = ts.cfg.runSeed; R.event = ts.event; R.thread = ts.thread; R.ordinal = ordinal; R.window = uint32_t(ordinal / ts.cfg.window); R.pid = uint32_t(getpid());
  G4UrbanMscLanes::Params& p = R.in;
  p.tPath = tPathLength; p.zPath = zPathLength; p.range = currentRange; p.ekin0 = currentKinEnergy;
  // The energy at the end of the step and the mean free path there, by the calls SampleScattering makes, with the same arguments.
  G4double kin = currentKinEnergy;
  if (tPathLength < currentRange) {
    if (tPathLength > currentRange * dtrl) {
      kin = GetEnergy(particle, currentRange - tPathLength, couple);
    } else if (tPathLength > currentRange * 0.01) {
      kin -= tPathLength * GetDEDX(particle, currentKinEnergy, couple, currentLogKinEnergy);
    }
  }
  p.ekin = kin;
  p.lambda1 = (tPathLength < currentRange && currentKinEnergy != kin) ? GetTransportMeanFreePath(particle, kin) : 0.0;
  p.lambda0 = lambda0;
  p.tlimitminfix = tlimitminfix; p.tausmall = tausmall; p.taubig = taubig; p.tlimitmin = tlimitmin; p.lambdalimit = lambdalimit;
  p.mass = mass; p.charge = charge; p.radlen = couple->GetMaterial()->GetRadlen();
  const mscData* m = msc[idx];
  p.coeffth1 = m->coeffth1; p.coeffth2 = m->coeffth2;
  p.coeffc1 = m->coeffc1; p.coeffc2 = m->coeffc2; p.coeffc3 = m->coeffc3; p.coeffc4 = m->coeffc4;
  p.posa = m->posa; p.posb = m->posb; p.posc = m->posc; p.posd = m->posd; p.pose = m->pose;
  p.dir[0] = oldDirection.x(); p.dir[1] = oldDirection.y(); p.dir[2] = oldDirection.z();
  p.currentTau = currentTau; p.lambdaeff = lambdaeff; p.currentRadLength = currentRadLength; p.xmeanth = xmeanth; p.x2meanth = x2meanth;
  const G4ThreeVector& pd0 = *fParticleChange->GetProposedMomentumDirection();
  p.propDir[0] = pd0.x(); p.propDir[1] = pd0.y(); p.propDir[2] = pd0.z();
  p.flags = ((fPosiCorrection && particle == positron) ? G4UrbanMscLanes::kPositronCorrection : 0u)
          | (latDisplasment ? G4UrbanMscLanes::kLateral : 0u) | (dispAlg96 ? G4UrbanMscLanes::kAlg96 : 0u);
  putEngine(R.engIn);

  G4ThreeVector& d = G4UrbanMscModel::SampleScattering(oldDirection, safety);

  G4UrbanMscLanes::Result& o = R.out;
  o.disp[0] = d.x(); o.disp[1] = d.y(); o.disp[2] = d.z();
  const G4ThreeVector& pd1 = *fParticleChange->GetProposedMomentumDirection();
  o.propDir[0] = pd1.x(); o.propDir[1] = pd1.y(); o.propDir[2] = pd1.z();
  o.currentTau = currentTau; o.lambdaeff = lambdaeff; o.currentRadLength = currentRadLength; o.xmeanth = xmeanth; o.x2meanth = x2meanth;
  putEngine(R.engOut);
  std::fwrite(&R, sizeof R, 1, ts.rec);
  ++ts.written; ++ts.c.recorded;
  return d;
}

G4double G5UrbanFlucRec::SampleFluctuations(const G4MaterialCutsCouple* couple, const G4DynamicParticle* dp, const G4double tcut,
                                            const G4double tmax, const G4double length, const G4double meanEloss) {
  onEvent();
  if (isElectron(dp->GetDefinition())) ++ts.c.fluct; else ++ts.c.fluctOther;
  return G4UrbanFluctuation::SampleFluctuations(couple, dp, tcut, tmax, length, meanEloss);
}

G4double G5UrbanFlucRec::SampleGlandz(CLHEP::HepRandomEngine* rndm, const G4Material* mat, const G4double tcut) {
  ++ts.c.glandz;
  return G4UrbanFluctuation::SampleGlandz(rndm, mat, tcut);
}

// Virtual tables of the derived classes; the vptr of an object points two words past the start of its table.
extern const char vtUrban[] asm("_ZTVN5g5msc10G5UrbanRecE");
extern const char vtFluc[] asm("_ZTVN5g5msc14G5UrbanFlucRecE");
static_assert(sizeof(G5UrbanRec) == sizeof(G4UrbanMscModel), "no data members in the derived class");
static_assert(sizeof(G5UrbanFlucRec) == sizeof(G4UrbanFluctuation), "no data members in the derived class");

// Returns 1 if swapped now, 2 if swapped in an earlier run, 0 for another class.
template <class Derived, class Base, class Poly>
int swapTable(Poly* obj, const char* table) {
  if (typeid(*obj) == typeid(Derived)) return 2;
  if (typeid(*obj) != typeid(Base)) return 0;
  Base* b = static_cast<Base*>(obj);
  const void* vp = table + 2 * sizeof(void*);
  std::memcpy(static_cast<void*>(b), &vp, sizeof vp);
  if (typeid(*b) != typeid(Derived)) refuse(std::string("the swapped table does not give ") + typeid(Derived).name());
  return 1;
}

bool skipThread() { return G4Threading::IsMultithreadedApplication() && !G4Threading::IsWorkerThread(); }

}  // namespace g5msc

namespace dd4hep::sim {
class G5MscRunAction : public Geant4RunAction {
  std::string m_dir;
  double m_fraction = 0;
  int m_window = 2048, m_max = 0, m_seed = 0;

public:
  G5MscRunAction(Geant4Context* c, const std::string& n) : Geant4RunAction(c, n) {
    declareProperty("Dir", m_dir); declareProperty("Fraction", m_fraction); declareProperty("Window", m_window);
    declareProperty("MaxRecords", m_max); declareProperty("RunSeed", m_seed);
  }

  void begin(const G4Run*) override {
    using namespace g5msc;
    if (skipThread()) return;
    if (m_dir.empty()) refuse("no Dir");
    ts.cfg.dir = m_dir; ts.cfg.fraction = m_fraction; ts.cfg.window = uint32_t(m_window); ts.cfg.maxRecords = uint64_t(m_max);
    ts.cfg.runSeed = uint64_t(m_seed);
    if (ts.thread < 0) ts.thread = threadCounter++;
    std::set<const void*> urban, fluc;
    std::map<std::string, int> others;  // msc and fluctuation models of other classes, by class
    auto* it = G4ParticleTable::GetParticleTable()->GetIterator();
    it->reset();
    while ((*it)()) {
      G4ProcessManager* pm = it->value()->GetProcessManager();
      if (!pm) continue;
      G4ProcessVector* pv = pm->GetProcessList();
      for (size_t k = 0; k < pv->size(); ++k) {
        G4VProcess* proc = (*pv)[k];
        if (auto* ms = dynamic_cast<G4VMultipleScattering*>(proc)) {
          for (G4int i = 0; i < ms->NumberOfModels(); ++i) {
            for (G4VMscModel* m : {ms->EmModel(size_t(i)), ms->GetModelByIndex(i, false)}) {
              if (!m) continue;
              if (swapTable<G5UrbanRec, G4UrbanMscModel>(m, vtUrban)) urban.insert(m);
              else ++others[typeid(*m).name()];
            }
          }
        }
        if (auto* el = dynamic_cast<G4VEnergyLossProcess*>(proc)) {
          std::vector<G4VEmFluctuationModel*> fl{el->FluctModel()};
          for (size_t i = 0; i < el->NumberOfModels(); ++i)
            if (G4VEmModel* m = el->EmModel(i)) fl.push_back(m->GetModelOfFluctuations());
          for (G4VEmFluctuationModel* f : fl) {
            if (!f) continue;
            if (swapTable<G5UrbanFlucRec, G4UrbanFluctuation>(f, vtFluc)) fluc.insert(f);
            else ++others[typeid(*f).name()];
          }
        }
      }
    }
    if (urban.empty()) refuse("no G4UrbanMscModel found");
    char name[512];
    if (m_fraction > 0 && !ts.rec) {
      std::snprintf(name, sizeof name, "%s/rec_%d_%d.bin", m_dir.c_str(), int(getpid()), ts.thread);
      ts.rec = std::fopen(name, "wb");
      if (!ts.rec) refuse(std::string("cannot write ") + name);
    }
    std::lock_guard<std::mutex> lk(gmutex);
    std::string oth;
    for (const auto& [k, v] : others) oth += " " + k + "=" + std::to_string(v);
    std::printf("G5_MSC installed: thread=%d urban=%zu fluct=%zu fraction=%g window=%d max=%d others:%s\n", ts.thread, urban.size(),
                fluc.size(), m_fraction, m_window, m_max, oth.c_str());
    std::fflush(stdout);
  }

  void end(const G4Run*) override {
    using namespace g5msc;
    if (skipThread()) return;
    onEvent();
    if (ts.event >= 0 || ts.c.limit || ts.c.scatter) { ts.done.emplace_back(ts.event, ts.c); ts.c = Counts(); ts.event = -2; }
    char name[512];
    std::snprintf(name, sizeof name, "%s/counts_%d_%d.txt", m_dir.c_str(), int(getpid()), ts.thread);
    if (std::FILE* f = std::fopen(name, "w")) {
      std::fprintf(f, "# event limit scatter fluct glandz limit_other scatter_other fluct_other recorded (e+- unless other)\n");
      for (const auto& [e, c] : ts.done)
        std::fprintf(f, "%d %lu %lu %lu %lu %lu %lu %lu %lu\n", e, (unsigned long)c.limit, (unsigned long)c.scatter, (unsigned long)c.fluct,
                     (unsigned long)c.glandz, (unsigned long)c.limitOther, (unsigned long)c.scatterOther, (unsigned long)c.fluctOther,
                     (unsigned long)c.recorded);
      std::fclose(f);
    }
    ts.done.clear();
    if (ts.rec) std::fflush(ts.rec);
  }
};
}  // namespace dd4hep::sim

DECLARE_GEANT4ACTION(G5MscRunAction)
