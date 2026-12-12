// Tracking manager for e- and e+ with a leaner step loop (docs/ideas.md, X25). Stage one: the navigator is the stock one.
//
// The loop does what G4TrackingManager and G4SteppingManager do: the same calls that change a state or draw a random
// number, in the same order, so that the output is equal bit for bit. Left out per step are only calls whose result is
// known beforehand:
//   - the step length of multiple scattering and of Transportation as discrete processes: always DBL_MAX, the second forced;
//   - G4StepLimiter and G4UserSpecialCuts in a volume without user limits: both return DBL_MAX;
//   - the electro-nuclear process below kNuclear, where G4ElectroNuclearCrossSection is exactly zero (the set-up checks this for
//     every material), but only once the process itself has found zero. G4HadronicProcess computes the cross section again
//     only after a loss of energy of some size: a track that comes from above kNuclear keeps a positive value for a while
//     below it and can still interact. A track that starts below kNuclear computes it at its first step and gets zero;
//   - an electromagnetic process (single Coulomb scattering) below the activation limit of all its models: the same;
//   - the second of two G4Step::UpdateTrack calls without a change in between, and the verbose and regional hooks.
// For both processes the condition is the same: the track started below the limit, or the process has returned DBL_MAX below it.
// The energy of an e- or e+ never rises along the track, so a process that is left out once stays out until the track ends;
// the run stops with an error if it does not. The next track starts with fresh counters (StartTracking).
// Steps at rest are made by the stock G4SteppingManager. The set-up stops the run with an error for a process list of another shape.
//
// Mode Shadow is Lean plus a comparison that changes nothing (docs/ideas.md, X23): for every step that starts in an ECal slab it
// computes the safety and the distance to the boundary from the solid of the slab alone, and the next volume from the slab table,
// and counts how often Transportation got the same bits from the navigator. Classes: 1 first step of the track, 2 the step
// before ended on a boundary, 4 start within 1e-9 mm of the surface.
//
// Mode Stock is the same manager with the stock step, for comparison. With a trace directory every step writes its
// length, its safety, the next volume and a hash of the track, the step and the random engine.

#include <DDG4/Factories.h>

#include <CLHEP/Units/SystemOfUnits.h>
#include <G4DynamicParticle.hh>
#include <G4AffineTransform.hh>
#include <G4Electron.hh>
#include <G4Event.hh>
#include <G4EventManager.hh>
#include <G4GeometryTolerance.hh>
#include <G4HadronicProcess.hh>
#include <G4LogicalVolume.hh>
#include <G4Material.hh>
#include <G4Positron.hh>
#include <G4ProcessManager.hh>
#include <G4ProcessVector.hh>
#include <G4Region.hh>
#include <G4RegionStore.hh>
#include <G4StackManager.hh>
#include <G4Step.hh>
#include <G4StepLimiter.hh>
#include <G4SteppingManager.hh>
#include <G4Track.hh>
#include <G4TrackingManager.hh>
#include <G4Transportation.hh>
#include <G4NavigationHistory.hh>
#include <G4VSolid.hh>
#include <G4VTouchable.hh>
#include <G4UserLimits.hh>
#include <G4UserSpecialCuts.hh>
#include <G4UserSteppingAction.hh>
#include <G4UserTrackingAction.hh>
#include <G4VEmModel.hh>
#include <G4VEmProcess.hh>
#include <G4VMultipleScattering.hh>
#include <G4VParticleChange.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VPhysicsConstructor.hh>
#include <G4VSensitiveDetector.hh>
#include <G4VTrackingManager.hh>
#include <Randomize.hh>

#include <atomic>
#include <cfloat>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>
#include <vector>

struct G5SlabInfo { int axis, u, w; double half, a, b, h; const G4LogicalVolume *below, *above; };
bool g5_slab_info(const G4LogicalVolume* lv, G5SlabInfo& info);   // Geant5SlabWalk.cpp

namespace {
  enum Mode { Stock = 0, Lean = 1, Shadow = 2 };
  struct Settings { int mode = Lean; std::string trace; };
  Settings& settings() { static Settings s; return s; }

  constexpr double kNuclear = 100 * CLHEP::MeV;   // G4ElectroNuclearCrossSection: zero up to here

  void fail(const char* code, const std::string& what) { G4Exception("G5ElectronManager", code, FatalException, what.c_str()); }

  // Shadow: per class the number of steps and of equal and unequal answers
  enum Metric { Steps = 0, SafetyOk, SafetyBad, Limited, DistanceOk, DistanceBad, EndOk, EndBad, PlaneExit, NextOk, NextBad, NoNeighbour, SafetyAbove, NoCrossing, AlsoCrossing, NextNoCrossing, NMetric };
  struct ShadowCounts {
    std::atomic<long> n[8][NMetric]{}, ecal{0}, slab{0}, printed[3]{};
    std::atomic<double> worst[3]{};
    void miss(int which, int cls, double got, double want, double extra) {
      double d = std::abs(got - want), w = worst[which].load();
      while (d > w && !worst[which].compare_exchange_weak(w, d)) {}
      if (printed[which].fetch_add(1) < 12)
        std::printf("G5_SLAB_SHADOW_MISS %s class=%d navigator=%.17g slab=%.17g difference=%.3g other=%.17g\n", which == 0 ? "safety" : which == 1 ? "distance" : "end", cls, got, want, got - want, extra);
    }
    void report() const {
      static const char* const name[NMetric] = {"steps", "safety_equal", "safety_differs", "limited_by_geometry", "distance_equal", "distance_differs", "end_equal", "end_differs",
                                                "plane_exits", "next_equal", "next_differs", "no_neighbour",
                                                "safety_navigator_larger", "limited_without_crossing", "crossing_not_limited", "next_differs_without_crossing"};
      std::printf("G5_SLAB_SHADOW steps_in_ecal=%ld in_slab=%ld worst_safety=%.3g worst_distance=%.3g worst_end=%.3g\n", ecal.load(), slab.load(), worst[0].load(), worst[1].load(), worst[2].load());
      for (int c = 0; c < 8; ++c) {
        if (!n[c][Steps]) continue;
        std::printf("G5_SLAB_SHADOW class=%d", c);
        for (int m = 0; m < NMetric; ++m) std::printf(" %s=%ld", name[m], n[c][m].load());
        std::printf("\n");
      }
    }
  };
  ShadowCounts& shadowCounts() { static ShadowCounts s; return s; }

  struct Counters {
    std::atomic<long> tracks[2]{}, steps[2]{}, rest[2]{}, asked[2]{}, left[2]{};
    std::atomic<bool> used{false};
    Counters() { shadowCounts(); }   // made first, so that it still exists in the destructor
    ~Counters() {
      if (!used) return;
      const char* name[2] = {"e-", "e+"};
      for (int i = 0; i < 2; ++i)
        std::printf("G5_ELECTRON_MANAGER %s mode=%s tracks=%ld steps=%ld steps_at_rest=%ld step_lengths_asked=%ld left_out=%ld\n", name[i],
                    settings().mode == Lean ? "lean" : settings().mode == Shadow ? "shadow" : "stock", tracks[i].load(), steps[i].load(), rest[i].load(), asked[i].load(), left[i].load());
      if (settings().mode == Shadow) shadowCounts().report();
    }
  };
  Counters& counters() { static Counters c; return c; }

  struct Record { std::uint64_t track; double length, safety; std::uint32_t step; std::int32_t volume; std::uint64_t hash; };
  struct Hash {
    std::uint64_t h = 1469598103934665603UL;
    void word(std::uint64_t x) { h = (h ^ x) * 1099511628211UL; h ^= h >> 29; }
    void add(double x) { std::uint64_t u; std::memcpy(&u, &x, 8); word(u); }
    void add(const G4ThreeVector& v) { add(v.x()); add(v.y()); add(v.z()); }
  };

  class G5ElectronManager : public G4VTrackingManager {
    struct Discrete {
      G4VProcess* process;
      double from;        // left out below this energy
      bool limits;        // acts only in a volume with user limits
      bool out;           // left out in this track because of the energy
    };
    const int m_kind;     // 0 e-, 1 e+
    bool m_ready = false, m_atRest = false;
    double m_tolerance = 0;
    std::vector<Discrete> m_discrete;     // in the order of the step-length calls, without those that never propose one
    std::vector<G4VProcess*> m_lengthAlong, m_doAlong;
    G4VProcess* m_transport = nullptr;
    FILE* m_trace = nullptr;
    long m_asked = 0, m_left = 0;

  public:
    explicit G5ElectronManager(int kind) : m_kind(kind) {}
    ~G5ElectronManager() override { if (m_trace) std::fclose(m_trace); }

    void PreparePhysicsTable(const G4ParticleDefinition& part) override { tables(part, true); }
    void BuildPhysicsTable(const G4ParticleDefinition& part) override { tables(part, false); }

    // G4EventManager::DoProcessing and G4TrackingManager::ProcessOneTrack.
    void HandOverOneTrack(G4Track* track) override {
      G4EventManager* em = G4EventManager::GetEventManager();
      G4TrackingManager* tm = em->GetTrackingManager();
      G4SteppingManager* sm = tm->GetSteppingManager();
      G4ProcessManager* pm = track->GetDefinition()->GetProcessManager();
      if (!m_ready) setup(pm);
      G4TrackVector* secondaries = tm->GimmeSecondaries();
      for (G4Track* s : *secondaries) delete s;
      secondaries->clear();
      sm->SetInitialStep(track);
      G4UserTrackingAction* ta = em->GetUserTrackingAction();
      if (ta) ta->PreUserTrackingAction(track);
      sm->GetProcessNumber();
      G4Step* step = sm->GetStep();
      track->SetStep(step);
      pm->StartTracking(track);
      const double start = track->GetKineticEnergy();
      for (Discrete& d : m_discrete) d.out = start < d.from;
      const bool lean = settings().mode != Stock, shadow = settings().mode == Shadow;
      G4UserSteppingAction* action = sm->GetUserAction();
      double previous = 0;
      long steps = 0, rest = 0;
      m_asked = m_left = 0;
      while (true) {
        const G4TrackStatus status = track->GetTrackStatus();
        if (status != fAlive && status != fStopButAlive) break;
        track->IncrementCurrentStepNumber();
        ++steps;
        if (lean && status == fAlive) {
          previous = shadow ? make<true>(track, step, secondaries, action, previous) : make<false>(track, step, secondaries, action, previous);
        } else {
          sm->Stepping();
          rest += status == fStopButAlive;
        }
        if (m_trace) trace(em, track, step);
      }
      pm->EndTracking();
      if (ta) ta->PostUserTrackingAction(track);
      Counters& c = counters();
      c.tracks[m_kind].fetch_add(1, std::memory_order_relaxed);
      c.steps[m_kind].fetch_add(steps, std::memory_order_relaxed);
      c.rest[m_kind].fetch_add(rest, std::memory_order_relaxed);
      c.asked[m_kind].fetch_add(m_asked, std::memory_order_relaxed);
      c.left[m_kind].fetch_add(m_left, std::memory_order_relaxed);
      switch (track->GetTrackStatus()) {
      case fStopButAlive:
      case fSuspend:
      case fSuspendAndWait:
      case fPostponeToNextEvent:
        em->GetStackManager()->PushOneTrack(track);
        em->StackTracks(secondaries);
        break;
      case fKillTrackAndSecondaries:
        for (G4Track* s : *secondaries) delete s;
        secondaries->clear();
        delete track;
        break;
      default:
        em->StackTracks(secondaries);
        delete track;
        break;
      }
    }

  private:
    static void tables(const G4ParticleDefinition& part, bool prepare) {
      G4ProcessManager* pm = part.GetProcessManager();
      G4ProcessManager* mpm = part.GetMasterProcessManager();
      if (pm == nullptr || mpm == nullptr) return;
      G4ProcessVector* list = pm->GetProcessList();
      for (G4int j = 0; j < G4int(list->size()); ++j) {
        G4VProcess* p = (*list)[j];
        if (prepare) { if (mpm == pm) p->PreparePhysicsTable(part); else p->PrepareWorkerPhysicsTable(part); }
        else { if (mpm == pm) p->BuildPhysicsTable(part); else p->BuildWorkerPhysicsTable(part); }
      }
    }

    void setup(G4ProcessManager* pm) {
      m_ready = true;
      static std::mutex mtx;
      std::lock_guard<std::mutex> lk(mtx);
      static bool printed[2] = {false, false};
      m_tolerance = 0.5 * G4GeometryTolerance::GetInstance()->GetSurfaceTolerance();
      m_atRest = pm->GetAtRestProcessVector()->entries() > 0;
      const G4ProcessVector &length = *pm->GetPostStepProcessVector(typeGPIL), &act = *pm->GetPostStepProcessVector(typeDoIt);
      const G4int n = G4int(length.size());
      if (n < 2 || G4int(act.size()) != n) fail("g5e001", "unexpected list of discrete processes");
      std::string text;
      for (G4int i = 0; i < n; ++i) {
        G4VProcess* p = length[i];
        if (p == nullptr || act[n - 1 - i] != p) fail("g5e001", "a discrete process is inactive or out of order");
        if (p->GetProcessType() == fParallel) fail("g5e001", "parallel worlds are not supported");
        if (i == n - 1) {
          m_transport = dynamic_cast<G4Transportation*>(p);
          if (m_transport == nullptr) fail("g5e001", "Transportation is not the first discrete process to act");
          break;
        }
        if (dynamic_cast<G4VMultipleScattering*>(p)) continue;
        Discrete d{p, 0., dynamic_cast<G4StepLimiter*>(p) != nullptr || dynamic_cast<G4UserSpecialCuts*>(p) != nullptr, false};
        if (auto* h = dynamic_cast<G4HadronicProcess*>(p)) {
          if (p->GetProcessName() == "electronNuclear" || p->GetProcessName() == "positronNuclear") {
            checkNuclear(*h);
            d.from = kNuclear;
          }
        } else if (auto* e = dynamic_cast<G4VEmProcess*>(p)) {
          double low = DBL_MAX;
          for (G4int k = 0; const G4VEmModel* m = e->GetModelByIndex(k); ++k) low = std::min(low, m->LowEnergyActivationLimit());
          d.from = low < DBL_MAX ? low : 0.;
        }
        m_discrete.push_back(d);
        char s[160];
        std::snprintf(s, sizeof s, " %s(%s%.6g MeV)", p->GetProcessName().c_str(), d.limits ? "with limits, " : "from ", d.from / CLHEP::MeV);
        text += s;
      }
      const G4ProcessVector &la = *pm->GetAlongStepProcessVector(typeGPIL), &da = *pm->GetAlongStepProcessVector(typeDoIt);
      for (G4int i = 0; i < G4int(la.size()); ++i) {
        if (la[i] == nullptr || da[i] == nullptr) fail("g5e002", "a continuous process is inactive");
        m_lengthAlong.push_back(la[i]);
        m_doAlong.push_back(da[i]);
      }
      if (m_lengthAlong.empty() || m_lengthAlong.back() != m_transport) fail("g5e002", "Transportation is not the last to limit the step");
      for (G4Region* r : *G4RegionStore::GetInstance())
        if (r->GetRegionalSteppingAction()) fail("g5e003", "regional stepping actions are not supported");
      if (!printed[m_kind]) std::printf("G5_ELECTRON_MANAGER %s discrete:%s\n", m_kind ? "e+" : "e-", text.c_str());
      printed[m_kind] = true;
      if (!settings().trace.empty()) {
        static std::atomic<int> threads[2]{};
        const std::string f = settings().trace + (m_kind ? "/positron_" : "/electron_") + std::to_string(threads[m_kind]++) + ".bin";
        m_trace = std::fopen(f.c_str(), "wb");
        if (m_trace == nullptr) fail("g5e004", "cannot write " + f);
      }
    }

    // The cross section has to be exactly zero for every material at the limit and below it.
    void checkNuclear(G4HadronicProcess& p) const {
      const G4ParticleDefinition* part = m_kind ? static_cast<G4ParticleDefinition*>(G4Positron::Definition()) : G4Electron::Definition();
      for (const G4Material* mat : *G4Material::GetMaterialTable())
        for (double e : {kNuclear, 0.999999 * kNuclear, 0.5 * kNuclear, 20 * CLHEP::MeV, 5 * CLHEP::MeV, 0.1 * CLHEP::MeV})
          if (p.ComputeCrossSection(part, mat, e) != 0.) fail("g5e005", "electro-nuclear cross section above zero below the limit in " + mat->GetName());
    }

    // G4SteppingManager::ProcessSecondariesFromParticleChange
    void collect(G4VParticleChange* change, const G4Track* track, const G4VProcess* process, G4TrackVector* secondaries) const {
      const G4int n = change->GetNumberOfSecondaries();
      if (n == 0) return;
      const G4VProcess* creator = process->GetCreatorProcess();
      for (G4int i = 0; i < n; ++i) {
        G4Track* s = change->GetSecondary(i);
        s->SetParentID(track->GetTrackID());
        s->SetCreatorProcess(creator);
        if (s->GetKineticEnergy() <= DBL_MIN) {
          if (s->GetDefinition()->GetProcessManager()->GetAtRestProcessVector()->entries() == 0) { delete s; continue; }
          s->SetTrackStatus(fStopButAlive);
        }
        secondaries->push_back(s);
      }
    }

    // G4SteppingManager::InvokePSDIP
    void act(G4VProcess* process, G4Track* track, G4Step* step, G4TrackVector* secondaries, double endSafety, const G4ThreeVector& end) const {
      G4VParticleChange* change = process->PostStepDoIt(*track, *step);
      change->UpdateStepForPostStep(step);
      step->UpdateTrack();
      G4StepPoint* post = step->GetPostStepPoint();
      post->SetSafety(std::max(endSafety - (end - post->GetPosition()).mag(), m_tolerance));
      collect(change, track, process, secondaries);
      track->SetTrackStatus(change->GetTrackStatus());
      change->Clear();
    }

    // G4SteppingManager::Stepping for a moving track. Returns the length of the step, which is the previous step of the next.
    // kShadow adds the counts of mode Shadow; without it none of that code is compiled in.
    template <bool kShadow> double make(G4Track* track, G4Step* step, G4TrackVector* secondaries, G4UserSteppingAction* action, double previous) {
      G4StepPoint *pre = step->GetPreStepPoint(), *post = step->GetPostStepPoint();
      step->CopyPostToPreStepPoint();
      step->ResetTotalEnergyDeposit();
      track->SetTouchableHandle(track->GetNextTouchableHandle());
      G4VPhysicalVolume* volume = pre->GetPhysicalVolume();
      step->SetPointerToVectorOfAuxiliaryPoints(nullptr);

      // Shadow: what the solid of the slab gives at the start of the step
      G5SlabInfo slab{};
      bool inSlab = false;
      int cls = 0;
      G4ThreeVector p0, v0, lp, ld;
      G4AffineTransform tf;
      const G4VSolid* solid = nullptr;
      double s0 = 0, d0 = 0, fromTransport = DBL_MAX, before = DBL_MAX, safetyT = 0;
      if constexpr (kShadow) {
        const G4LogicalVolume* lv = volume->GetLogicalVolume();
        const G4Region* region = lv->GetRegion();
        const bool ecal = region && region->GetName().rfind("ECal", 0) == 0;
        if (ecal) shadowCounts().ecal.fetch_add(1, std::memory_order_relaxed);
        inSlab = ecal && g5_slab_info(lv, slab);
        if (inSlab) {
          shadowCounts().slab.fetch_add(1, std::memory_order_relaxed);
          p0 = track->GetPosition(); v0 = track->GetMomentumDirection();
          tf = track->GetTouchable()->GetHistory()->GetTopTransform();
          lp = tf.TransformPoint(p0); ld = tf.TransformAxis(v0);
          solid = lv->GetSolid();
          s0 = solid->DistanceToOut(lp);
          d0 = solid->DistanceToOut(lp, ld);
          cls = (track->GetCurrentStepNumber() == 1 ? 1 : 0) | (pre->GetStepStatus() == fGeomBoundary ? 2 : 0) | (s0 < 1e-9 ? 4 : 0);
        }
      }

      // Step length of the discrete processes
      double length = DBL_MAX;
      G4VProcess* chosen = nullptr;
      G4StepStatus status = fUndefined;
      const double energy = track->GetKineticEnergy();
      const bool limits = volume->GetLogicalVolume()->GetUserLimits() != nullptr;
      for (Discrete& d : m_discrete) {
        if (d.limits && !limits) { ++m_left; continue; }
        if (d.out) {
          if (energy >= d.from) fail("g5e006", "the energy of the track has increased");
          ++m_left;
          continue;
        }
        ++m_asked;
        G4ForceCondition condition = NotForced;
        const double x = d.process->PostStepGPIL(*track, previous, &condition);
        if (condition != NotForced) fail("g5e007", "forced discrete process " + d.process->GetProcessName());
        if (x < length) { length = x; chosen = d.process; status = fPostStepDoItProc; }
        else if (energy < d.from && x == DBL_MAX) d.out = true;
      }
      if (chosen) post->SetProcessDefinedStep(chosen);

      // Step length of the continuous processes, Transportation last
      double safety = DBL_MAX, proposed = DBL_MAX;
      const std::size_t na = m_lengthAlong.size();
      for (std::size_t i = 0; i < na; ++i) {
        G4GPILSelection selection = NotCandidateForSelection;
        G4VProcess* p = m_lengthAlong[i];
        if constexpr (kShadow) if (p == m_transport) before = length;
        const double x = p->AlongStepGPIL(*track, previous, length, proposed, &selection);
        if constexpr (kShadow) if (p == m_transport) { fromTransport = x; safetyT = proposed; }
        if (x < length) {
          length = x;
          if (selection == CandidateForSelection) { status = fAlongStepDoItProc; post->SetProcessDefinedStep(p); }
        }
        if (proposed < safety) safety = proposed; else proposed = safety;
      }
      step->SetStepLength(length);
      track->SetStepLength(length);
      post->SetStepStatus(status);

      for (G4VProcess* p : m_doAlong) {
        G4VParticleChange* change = p->AlongStepDoIt(*track, *step);
        change->UpdateStepForAlongStep(step);
        if constexpr (kShadow) if (inSlab && p == m_transport) compare(slab, cls, solid, tf, p0, v0, lp, ld, s0, d0, fromTransport, before, safetyT, post->GetPosition());
        collect(change, track, p, secondaries);
        track->SetTrackStatus(change->GetTrackStatus());
        change->Clear();
      }
      step->UpdateTrack();
      if (track->GetTrackStatus() == fAlive && track->GetKineticEnergy() <= DBL_MIN) track->SetTrackStatus(m_atRest ? fStopButAlive : fStopAndKill);
      status = post->GetStepStatus();
      const G4ThreeVector end = post->GetPosition();
      const double endSafety = std::max(safety - length, m_tolerance);
      post->SetSafety(endSafety);

      // Transportation acts after every step, then the process that has limited it
      act(m_transport, track, step, secondaries, endSafety, end);
      if constexpr (kShadow) if (inSlab) {   // what Transportation did: it calls a step that ended on a boundary the last in its volume
        const bool crossed = step->IsLastStepInVolume();
        if (m_limited != crossed) shadowCounts().n[cls][crossed ? AlsoCrossing : NoCrossing].fetch_add(1, std::memory_order_relaxed);
      }
      if constexpr (kShadow) if (inSlab && m_exit) {
        std::atomic<long>* n = shadowCounts().n[cls];
        const G4LogicalVolume* want = m_exit > 0 ? slab.above : slab.below;
        const G4VPhysicalVolume* next = track->GetNextVolume();
        if (want == nullptr) n[NoNeighbour].fetch_add(1, std::memory_order_relaxed);
        else if (next && next->GetLogicalVolume() == want) n[NextOk].fetch_add(1, std::memory_order_relaxed);
        else { n[NextBad].fetch_add(1, std::memory_order_relaxed); if (!step->IsLastStepInVolume()) n[NextNoCrossing].fetch_add(1, std::memory_order_relaxed); }
        static std::atomic<long> seen{0};
        const bool bad = want != nullptr && !(next && next->GetLogicalVolume() == want);
        if (want != nullptr && (bad || seen.fetch_add(1, std::memory_order_relaxed) % kSampleEvery == 0)) logExit(bad, want, next, track, step);
      }
      if (track->GetNextVolume() == nullptr) { status = fWorldBoundary; post->SetStepStatus(status); }
      if (track->GetTrackStatus() != fStopAndKill && chosen && status == fPostStepDoItProc) act(chosen, track, step, secondaries, endSafety, end);

      track->AddTrackLength(step->GetStepLength());
      const double made = step->GetStepLength();
      step->SetTrack(track);
      volume = pre->GetPhysicalVolume();
      if (volume != nullptr && step->GetControlFlag() != AvoidHitInvocation)
        if (G4VSensitiveDetector* sd = pre->GetSensitiveDetector()) sd->Hit(step);
      if (action) action->UserSteppingAction(step);
      return made;
    }

    // Shadow: the answers of Transportation against those of the solid of the slab. Sets m_exit to +1 or -1 if the step ends on a
    // plane of the slab, away from its sides, so that the next volume can be checked after the relocation. The exit is the one the slab
    // predicts. limited_by_geometry counts the steps that Transportation made shorter than the proposal of the other processes.
    int m_exit = 0;
    bool m_limited = false;
    // Miss log (WP6): the state of the step at a plane exit, printed for every exit whose next volume is not the neighbour and for one
    // exit in kSampleEvery of the others.
    G4ThreeVector m_le, m_lend, m_ld;
    G4AffineTransform m_tf;
    G5SlabInfo m_slab{};
    double m_d0 = 0, m_s0 = 0;
    int m_cls = 0;
    static constexpr long kSampleEvery = 20000;
    static bool same(double a, double b) { return std::memcmp(&a, &b, 8) == 0; }
    void logExit(bool bad, const G4LogicalVolume* want, const G4VPhysicalVolume* next, const G4Track* track, const G4Step* step) const {
      const G5SlabInfo& s = m_slab;
      G5SlabInfo ni{};
      const bool haveNeighbour = g5_slab_info(want, ni);
      const G4ThreeVector fd = m_tf.TransformAxis(track->GetMomentumDirection());   // direction after all along-step processes, local frame
      const G4LogicalVolume* cur = step->GetPreStepPoint()->GetPhysicalVolume()->GetLogicalVolume();
      const G4LogicalVolume* nlv = next ? next->GetLogicalVolume() : nullptr;
      const char* rel = nlv == nullptr ? "none" : nlv == cur ? "same_slab" : nlv == want ? "neighbour" : "other";
      const double u = m_lend[s.u], w = m_lend[s.w];
      const double sideU = s.a + s.b * w - std::abs(u), sideW = s.h - std::abs(w);
      const double nSideU = haveNeighbour ? ni.a + ni.b * w - std::abs(u) : -1, nSideW = haveNeighbour ? ni.h - std::abs(w) : -1;
      std::printf("G5_NAV_EXIT %s class=%d rel=%s exit=%d next=%s want=%s cur=%s ekin=%.6g len=%.17g d0=%.17g s0=%.6g "
                  "dn_start=%.17g dn_final=%.17g plane_pred=%.17g plane_real=%.17g sideU=%.6g sideW=%.6g nSideU=%.6g nSideW=%.6g "
                  "sep=%.6g na=%.6g nb=%.6g nh=%.6g a=%.6g b=%.6g h=%.6g\n",
                  bad ? "miss" : "ok", m_cls, rel, m_exit, nlv ? nlv->GetName().c_str() : "none", want->GetName().c_str(), cur->GetName().c_str(),
                  track->GetKineticEnergy(), step->GetStepLength(), m_d0, m_s0, m_ld[s.axis] * m_exit, fd[s.axis] * m_exit,
                  std::abs(m_le[s.axis]) - s.half, std::abs(m_lend[s.axis]) - s.half, sideU, sideW, nSideU, nSideW, (m_lend - m_le).mag(),
                  ni.a, ni.b, ni.h, s.a, s.b, s.h);
    }
    void compare(const G5SlabInfo& slab, int cls, const G4VSolid* solid, const G4AffineTransform& tf, const G4ThreeVector& p0, const G4ThreeVector& v0,
                 const G4ThreeVector& lp, const G4ThreeVector& ld, double s0, double d0, double fromTransport, double before, double safetyT, const G4ThreeVector& end) {
      ShadowCounts& c = shadowCounts();
      std::atomic<long>* n = c.n[cls];
      m_exit = 0; m_limited = fromTransport < before;
      m_tf = tf; m_slab = slab; m_d0 = d0; m_s0 = s0; m_cls = cls; m_ld = ld; m_le = lp + d0 * ld; m_lend = tf.TransformPoint(end);
      n[Steps].fetch_add(1, std::memory_order_relaxed);
      // G4Transportation returns the safety of the start, or that of the end plus the distance if the start safety is shorter.
      const double moved = (end - p0).mag();
      const double want = s0 < moved ? solid->DistanceToOut(tf.TransformPoint(end)) + moved : s0;
      if (same(safetyT, want)) n[SafetyOk].fetch_add(1, std::memory_order_relaxed);
      else { n[SafetyBad].fetch_add(1, std::memory_order_relaxed); if (safetyT > want) n[SafetyAbove].fetch_add(1, std::memory_order_relaxed); c.miss(0, cls, safetyT, want, s0); }
      if (!m_limited) return;
      n[Limited].fetch_add(1, std::memory_order_relaxed);
      if (same(fromTransport, d0)) n[DistanceOk].fetch_add(1, std::memory_order_relaxed);
      else { n[DistanceBad].fetch_add(1, std::memory_order_relaxed); c.miss(1, cls, fromTransport, d0, before); }
      const G4ThreeVector e = p0 + d0 * v0;
      if (same(e.x(), end.x()) && same(e.y(), end.y()) && same(e.z(), end.z())) n[EndOk].fetch_add(1, std::memory_order_relaxed);
      else { n[EndBad].fetch_add(1, std::memory_order_relaxed); c.miss(2, cls, (end - e).mag(), 0., d0); }   // the distance between the two end points
      const G4ThreeVector le = lp + d0 * ld;
      const double margin = 1e-6;
      if (std::abs(std::abs(le[slab.axis]) - slab.half) < 1e-9 && std::abs(le[slab.w]) < slab.h - margin && std::abs(le[slab.u]) < slab.a + slab.b * le[slab.w] - margin) {
        m_exit = le[slab.axis] > 0 ? 1 : -1;
        n[PlaneExit].fetch_add(1, std::memory_order_relaxed);
      }
    }

    void trace(G4EventManager* em, const G4Track* track, const G4Step* step) {
      const G4StepPoint* post = step->GetPostStepPoint();
      const G4VPhysicalVolume* next = track->GetNextVolume();
      Record r{(std::uint64_t(em->GetConstCurrentEvent()->GetEventID()) << 32) | std::uint32_t(track->GetTrackID()), step->GetStepLength(),
               post->GetSafety(), std::uint32_t(track->GetCurrentStepNumber()), next ? next->GetInstanceID() : -1, 0};
      Hash h;
      h.add(track->GetPosition()); h.add(track->GetMomentumDirection()); h.add(track->GetPolarization());
      h.add(track->GetKineticEnergy()); h.add(track->GetGlobalTime()); h.add(track->GetLocalTime()); h.add(track->GetProperTime());
      h.add(track->GetTrackLength()); h.add(track->GetStepLength()); h.add(track->GetVelocity()); h.add(track->GetWeight());
      h.word(track->GetTrackStatus());
      for (const G4StepPoint* p : {static_cast<const G4StepPoint*>(step->GetPreStepPoint()), post}) {
        h.add(p->GetPosition()); h.add(p->GetMomentumDirection()); h.add(p->GetKineticEnergy()); h.add(p->GetGlobalTime()); h.add(p->GetSafety());
        h.add(p->GetVelocity()); h.word(p->GetStepStatus()); h.word(p->GetMaterial() ? p->GetMaterial()->GetIndex() : ~0UL);
        h.word(p->GetProcessDefinedStep() ? std::uint64_t(p->GetProcessDefinedStep()->GetProcessSubType()) : ~0UL);
        h.word(p->GetSensitiveDetector() != nullptr);
      }
      h.add(step->GetTotalEnergyDeposit()); h.add(step->GetNonIonizingEnergyDeposit());
      h.word(step->IsFirstStepInVolume()); h.word(step->IsLastStepInVolume());
      for (const G4Track* s : *step->GetSecondaryInCurrentStep()) {
        h.add(s->GetPosition()); h.add(s->GetMomentumDirection()); h.add(s->GetKineticEnergy()); h.add(s->GetGlobalTime());
        h.word(s->GetTrackStatus()); h.word(std::uint64_t(s->GetDefinition()->GetPDGEncoding()));
        h.word(s->GetCreatorProcess() ? std::uint64_t(s->GetCreatorProcess()->GetProcessSubType()) : ~0UL);
      }
      for (unsigned long x : G4Random::getTheEngine()->put()) h.word(x);
      r.hash = h.h;
      std::fwrite(&r, sizeof r, 1, m_trace);
    }
  };
}

// Set before the run. mode: see Mode above; trace is a directory or nullptr (tests).
extern "C" void g5_electron_manager(int mode, const char* trace) {
  settings().mode = mode;
  settings().trace = trace ? trace : "";
}

class G5ElectronManagerPhysics : public G4VPhysicsConstructor {
public:
  G5ElectronManagerPhysics() : G4VPhysicsConstructor("G5ElectronManager") {}
  void ConstructParticle() override { G4Electron::Definition(); G4Positron::Definition(); }
  void ConstructProcess() override {
    counters().used = true;
    G4Electron::Definition()->SetTrackingManager(new G5ElectronManager(0));
    G4Positron::Definition()->SetTrackingManager(new G5ElectronManager(1));
  }
};

DECLARE_GEANT4_PHYSICS(G5ElectronManagerPhysics)
