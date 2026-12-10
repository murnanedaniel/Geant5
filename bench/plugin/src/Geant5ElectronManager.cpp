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
// Mode Stock is the same manager with the stock step, for comparison. With a trace directory every step writes its
// length, its safety, the next volume and a hash of the track, the step and the random engine.

#include <DDG4/Factories.h>

#include <CLHEP/Units/SystemOfUnits.h>
#include <G4DynamicParticle.hh>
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
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>
#include <vector>

namespace {
  enum Mode { Stock = 0, Lean = 1 };
  struct Settings { int mode = Lean; std::string trace; };
  Settings& settings() { static Settings s; return s; }

  constexpr double kNuclear = 100 * CLHEP::MeV;   // G4ElectroNuclearCrossSection: zero up to here

  void fail(const char* code, const std::string& what) { G4Exception("G5ElectronManager", code, FatalException, what.c_str()); }

  struct Counters {
    std::atomic<long> tracks[2]{}, steps[2]{}, rest[2]{}, asked[2]{}, left[2]{};
    std::atomic<bool> used{false};
    ~Counters() {
      if (!used) return;
      const char* name[2] = {"e-", "e+"};
      for (int i = 0; i < 2; ++i)
        std::printf("G5_ELECTRON_MANAGER %s mode=%s tracks=%ld steps=%ld steps_at_rest=%ld step_lengths_asked=%ld left_out=%ld\n", name[i],
                    settings().mode == Lean ? "lean" : "stock", tracks[i].load(), steps[i].load(), rest[i].load(), asked[i].load(), left[i].load());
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
      const bool lean = settings().mode == Lean;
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
          previous = make(track, step, secondaries, action, previous);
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
    double make(G4Track* track, G4Step* step, G4TrackVector* secondaries, G4UserSteppingAction* action, double previous) {
      G4StepPoint *pre = step->GetPreStepPoint(), *post = step->GetPostStepPoint();
      step->CopyPostToPreStepPoint();
      step->ResetTotalEnergyDeposit();
      track->SetTouchableHandle(track->GetNextTouchableHandle());
      G4VPhysicalVolume* volume = pre->GetPhysicalVolume();
      step->SetPointerToVectorOfAuxiliaryPoints(nullptr);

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
        const double x = p->AlongStepGPIL(*track, previous, length, proposed, &selection);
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
