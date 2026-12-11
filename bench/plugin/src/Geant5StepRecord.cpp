// Record of the calorimeter steps of e-, e+ and photons for the GPU step ceiling (docs/benchmarks/gpu_step_ceiling.md).
//
// G5StepRecordTrackAction and G5StepRecordStepAction, property Prefix (absolute path of a directory and file prefix) and
// Regions (the calorimeter regions). They read the track and the step and change nothing. Per thread they write, little endian:
//   <prefix>steps_<pid>_<n>.bin    StepRec, one per step of an e-, e+ or photon whose pre-step point is in one of the regions
//   <prefix>secs_<pid>_<n>.bin     SecRec, one per secondary made in such a step, also those that are dropped later
//   <prefix>tracks_<pid>_<n>.bin   TrackRec: the start of the calorimeter part of a track, and its end
//   <prefix>names_<pid>_<n>.txt    "V <id> <volume> <material> <region>" for the volume ids of the records
// Steps are the calls of the stepping action. The slab walk of photons crosses planes without a call and raises the step
// number of the track, so StepRec::planes = step number - step number of the previous call - 1 counts the planes walked.
// Random numbers: if libcount_engine.so (bench/telemetry/count_engine.cpp) is preloaded, StepRec::draws holds the numbers
// drawn on the thread since the previous call of the stepping action, for any track. That is the step itself, the walk before
// it, and for the first step of a track the start of the track. Without the library draws is -1.
// Track start kinds: 0 born in a region from a parent that is a calorimeter e-, e+ or photon; 1 born in a region from another
// parent (a root); 2 entered a region from outside for the first time (a root); 4 came back into a region after leaving it.
// Kind 3 is the end of a track that had a recorded step.
#include <DDG4/Factories.h>
#include <DDG4/Geant4SteppingAction.h>
#include <DDG4/Geant4TrackingAction.h>

#include <CLHEP/Units/SystemOfUnits.h>
#include <G4Electron.hh>
#include <G4Event.hh>
#include <G4EventManager.hh>
#include <G4Gamma.hh>
#include <G4LogicalVolume.hh>
#include <G4Material.hh>
#include <G4MaterialCutsCouple.hh>
#include <G4Positron.hh>
#include <G4Region.hh>
#include <G4Step.hh>
#include <G4Track.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VProcess.hh>

#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <dlfcn.h>
#include <string>
#include <unistd.h>
#include <unordered_map>
#include <unordered_set>
#include <vector>

namespace dd4hep::sim {
  namespace {
    struct StepRec {
      int32_t event, track, pdg, step, call, process, status, couple, volume, nsec, draws, planes;
      double pre[4], post[4];          // x, y, z (mm), global time (ns)
      double e0, e1, edep, length, safety;  // MeV, MeV, MeV, mm, mm
      double dir0[3], dir1[3];
    };
    static_assert(sizeof(StepRec) == 48 + 19 * 8);
    struct SecRec {
      int32_t event, parent, step, pdg, process, pad;
      double ekin, x[3], time, dir[3];
    };
    static_assert(sizeof(SecRec) == 24 + 8 * 8);
    struct TrackRec {
      int32_t event, track, parent, pdg, kind, process, couple, volume, steps, status;
      double ekin, x[3], time, dir[3];
    };
    static_assert(sizeof(TrackRec) == 40 + 8 * 8);

    struct Totals {
      std::atomic<long> steps{0}, secs{0}, starts[5]{}, ends{0}, draws{0};
      std::atomic<bool> used{false}, counted{false};
      ~Totals() {
        if (used)
          std::printf("G5_STEP_RECORD steps=%ld secondaries=%ld born_from_calo_em=%ld roots_born=%ld roots_entered=%ld reentered=%ld ends=%ld draws=%ld counter=%d\n",
                      steps.load(), secs.load(), starts[0].load(), starts[1].load(), starts[2].load(), starts[4].load(), ends.load(), draws.load(), int(counted.load()));
      }
    };
    Totals& totals() { static Totals t; return t; }

    using DrawFn = unsigned long (*)();
    DrawFn drawFn() { static DrawFn f = reinterpret_cast<DrawFn>(dlsym(RTLD_DEFAULT, "g5_engine_draws")); return f; }

    struct Out {
      std::FILE *steps{nullptr}, *secs{nullptr}, *tracks{nullptr}, *names{nullptr};
      std::unordered_map<const void*, int> volume;
      ~Out() { for (std::FILE* f : {steps, secs, tracks, names}) if (f && std::fclose(f) != 0) { std::perror("G5StepRecord"); std::abort(); } }
      static std::FILE* open(const std::string& name, const char* mode) {
        std::FILE* f = std::fopen(name.c_str(), mode);
        if (!f) { std::perror(name.c_str()); std::abort(); }
        std::setvbuf(f, nullptr, _IOFBF, 8 << 20);
        return f;
      }
      void start(const std::string& prefix) {
        if (steps) return;
        static std::atomic<int> serial{0};
        const std::string n = std::to_string(::getpid()) + "_" + std::to_string(serial++);
        steps = open(prefix + "steps_" + n + ".bin", "wb");
        secs = open(prefix + "secs_" + n + ".bin", "wb");
        tracks = open(prefix + "tracks_" + n + ".bin", "wb");
        names = open(prefix + "names_" + n + ".txt", "w");
      }
      int id(const G4LogicalVolume* v) {
        const auto [it, fresh] = volume.try_emplace(v, int(volume.size()));
        if (fresh) std::fprintf(names, "V %d %s %s %s\n", it->second, v->GetName().c_str(), v->GetMaterial()->GetName().c_str(),
                                v->GetRegion() ? v->GetRegion()->GetName().c_str() : "none");
        return it->second;
      }
      template <class R> static void put(std::FILE* f, const R& r) {
        if (std::fwrite(&r, sizeof r, 1, f) != 1) { std::perror("G5StepRecord"); std::abort(); }
      }
    };

    // State of the thread, shared by the two actions.
    struct State {
      Out out;
      int event{-1};
      std::unordered_set<int> caloEm;   // tracks of this event that are calorimeter e-, e+ or photons
      unsigned long lastDraws{0};
      int lastStep{0}, calls{0}, recorded{0};
      bool inCalo{false};
      std::vector<std::string> regions;
      const G4Region *lastIn{nullptr}, *lastOut{nullptr};
      void newEvent() {
        const G4Event* ev = G4EventManager::GetEventManager()->GetConstCurrentEvent();
        const int e = ev ? ev->GetEventID() : -1;
        if (e != event) { event = e; caloEm.clear(); }
      }
      bool inside(const G4VPhysicalVolume* pv) {
        const G4Region* r = pv ? pv->GetLogicalVolume()->GetRegion() : nullptr;
        if (!r) return false;
        if (r == lastIn) return true;
        if (r == lastOut) return false;
        for (const auto& n : regions)
          if (r->GetName() == n) { lastIn = r; return true; }
        lastOut = r;
        return false;
      }
    };
    State& state() { static thread_local State s; return s; }

    bool em(const G4Track* t) {
      const G4ParticleDefinition* d = t->GetDefinition();
      return d == G4Electron::Definition() || d == G4Positron::Definition() || d == G4Gamma::Definition();
    }
    int proc(const G4VProcess* p) { return p ? p->GetProcessType() * 1000 + p->GetProcessSubType() : -1; }

    TrackRec trackRec(State& s, const G4Track* t, int kind, const G4ThreeVector& x, const G4ThreeVector& d, double time, double ekin,
                      const G4VPhysicalVolume* pv, const G4MaterialCutsCouple* c) {
      TrackRec r{};
      r.event = s.event; r.track = t->GetTrackID(); r.parent = t->GetParentID(); r.pdg = t->GetDefinition()->GetPDGEncoding();
      r.kind = kind; r.process = proc(t->GetCreatorProcess()); r.couple = c ? c->GetIndex() : -1;
      r.volume = pv ? s.out.id(pv->GetLogicalVolume()) : -1; r.steps = t->GetCurrentStepNumber(); r.status = t->GetTrackStatus();
      r.ekin = ekin / CLHEP::MeV; r.time = time / CLHEP::ns;
      for (int k = 0; k < 3; ++k) { r.x[k] = x[k] / CLHEP::mm; r.dir[k] = d[k]; }
      return r;
    }
  }  // namespace

  class G5StepRecordTrackAction : public Geant4TrackingAction {
    std::string m_prefix;
    std::vector<std::string> m_regions;
  public:
    G5StepRecordTrackAction(Geant4Context* c, const std::string& n) : Geant4TrackingAction(c, n) {
      declareProperty("Prefix", m_prefix);
      declareProperty("Regions", m_regions);
    }
    void begin(const G4Track* t) override {
      State& s = state();
      if (!em(t)) return;
      s.newEvent();
      if (s.regions.empty()) s.regions = m_regions;
      s.out.start(m_prefix);
      totals().used = true;
      s.lastStep = 0; s.calls = 0; s.recorded = 0;
      s.inCalo = t->GetVolume() && s.inside(t->GetVolume());
      if (!s.inCalo) return;
      const int kind = s.caloEm.count(t->GetParentID()) ? 0 : 1;
      s.caloEm.insert(t->GetTrackID());
      totals().starts[kind].fetch_add(1, std::memory_order_relaxed);
      // G4Track::GetMaterialCutsCouple reads the step of the track, which the tracking managers set only after this action.
      Out::put(s.out.tracks, trackRec(s, t, kind, t->GetPosition(), t->GetMomentumDirection(), t->GetGlobalTime(), t->GetKineticEnergy(),
                                      t->GetVolume(), t->GetVolume()->GetLogicalVolume()->GetMaterialCutsCouple()));
    }
    void end(const G4Track* t) override {
      State& s = state();
      if (!em(t) || s.recorded == 0) return;
      totals().ends.fetch_add(1, std::memory_order_relaxed);
      const G4VPhysicalVolume* pv = t->GetVolume();   // none if the track left the world
      Out::put(s.out.tracks, trackRec(s, t, 3, t->GetPosition(), t->GetMomentumDirection(), t->GetGlobalTime(), t->GetKineticEnergy(),
                                      pv, pv ? pv->GetLogicalVolume()->GetMaterialCutsCouple() : nullptr));
    }
  };

  class G5StepRecordStepAction : public Geant4SteppingAction {
    std::string m_prefix;
    std::vector<std::string> m_regions;
  public:
    G5StepRecordStepAction(Geant4Context* c, const std::string& n) : Geant4SteppingAction(c, n) {
      declareProperty("Prefix", m_prefix);
      declareProperty("Regions", m_regions);
    }
    void operator()(const G4Step* step, G4SteppingManager*) override {
      State& s = state();
      const DrawFn f = drawFn();
      const unsigned long now = f ? f() : 0;
      const long draws = f ? long(now - s.lastDraws) : -1;
      s.lastDraws = now;
      const G4Track* t = step->GetTrack();
      if (!em(t)) return;
      if (s.regions.empty()) s.regions = m_regions;
      s.out.start(m_prefix);
      const G4StepPoint *a = step->GetPreStepPoint(), *b = step->GetPostStepPoint();
      const int number = t->GetCurrentStepNumber(), planes = number - s.lastStep - 1;
      s.lastStep = number;
      ++s.calls;
      const bool in = s.inside(a->GetPhysicalVolume());
      if (in && !s.inCalo) {   // entered a region from outside: a root the first time, kind 4 when it comes back
        s.newEvent();
        const int kind = s.caloEm.insert(t->GetTrackID()).second ? 2 : 4;
        totals().starts[kind].fetch_add(1, std::memory_order_relaxed);
        Out::put(s.out.tracks, trackRec(s, t, kind, a->GetPosition(), a->GetMomentumDirection(), a->GetGlobalTime(), a->GetKineticEnergy(),
                                        a->GetPhysicalVolume(), a->GetMaterialCutsCouple()));
      }
      s.inCalo = in;
      if (!in) return;
      ++s.recorded;
      Totals& tot = totals();
      tot.steps.fetch_add(1, std::memory_order_relaxed);
      if (f) { tot.draws.fetch_add(draws, std::memory_order_relaxed); tot.counted = true; }
      StepRec r{};
      r.event = s.event; r.track = t->GetTrackID(); r.pdg = t->GetDefinition()->GetPDGEncoding(); r.step = number; r.call = s.calls;
      r.process = proc(b->GetProcessDefinedStep()); r.status = b->GetStepStatus();
      r.couple = a->GetMaterialCutsCouple() ? a->GetMaterialCutsCouple()->GetIndex() : -1;
      r.volume = s.out.id(a->GetPhysicalVolume()->GetLogicalVolume());
      r.draws = int32_t(draws); r.planes = planes;
      r.pre[3] = a->GetGlobalTime() / CLHEP::ns; r.post[3] = b->GetGlobalTime() / CLHEP::ns;
      for (int k = 0; k < 3; ++k) {
        r.pre[k] = a->GetPosition()[k] / CLHEP::mm; r.post[k] = b->GetPosition()[k] / CLHEP::mm;
        r.dir0[k] = a->GetMomentumDirection()[k]; r.dir1[k] = b->GetMomentumDirection()[k];
      }
      r.e0 = a->GetKineticEnergy() / CLHEP::MeV; r.e1 = b->GetKineticEnergy() / CLHEP::MeV; r.edep = step->GetTotalEnergyDeposit() / CLHEP::MeV;
      r.length = step->GetStepLength() / CLHEP::mm; r.safety = a->GetSafety() / CLHEP::mm;
      const auto* secs = step->GetSecondaryInCurrentStep();
      r.nsec = secs ? int32_t(secs->size()) : 0;
      Out::put(s.out.steps, r);
      if (!secs) return;
      for (const G4Track* x : *secs) {
        SecRec q{};
        q.event = s.event; q.parent = r.track; q.step = number; q.pdg = x->GetDefinition()->GetPDGEncoding(); q.process = proc(x->GetCreatorProcess());
        q.ekin = x->GetKineticEnergy() / CLHEP::MeV; q.time = x->GetGlobalTime() / CLHEP::ns;
        for (int k = 0; k < 3; ++k) { q.x[k] = x->GetPosition()[k] / CLHEP::mm; q.dir[k] = x->GetMomentumDirection()[k]; }
        Out::put(s.out.secs, q);
        tot.secs.fetch_add(1, std::memory_order_relaxed);
      }
    }
  };
}  // namespace dd4hep::sim

using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5StepRecordTrackAction)
DECLARE_GEANT4ACTION(G5StepRecordStepAction)
