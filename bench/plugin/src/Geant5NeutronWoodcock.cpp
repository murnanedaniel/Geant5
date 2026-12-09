// Neutron study (docs/benchmarks/neutrons.md): Woodcock (delta) tracking of neutrons in named detector regions.
//
// In the ECal a neutron crosses a layer boundary every millimetre or so, and every crossing is a Geant4 step:
// navigation, a cross-section lookup, the stepping actions. Woodcock tracking ignores the boundaries inside a
// region. With S(E) the largest macroscopic cross section (elastic + inelastic + capture) over all materials of
// the region at the neutron's energy E, the neutron flies a distance drawn from exp(-S s); at the end point the
// material m is located and a real collision happens with probability S_m(E) / S(E), otherwise the flight goes on
// (a null collision). The energy is constant between real collisions, so S(E) is computed exactly at each real
// collision over the materials of the envelope, and the sampled collision points have the same distribution as
// with boundary-by-boundary tracking.
//
//   G5NeutronWoodcockPhysics  physics constructor, added after the reference list; gives the neutron a tracking
//                             manager. Regions: g5_neutron_woodcock_region() before the run.
//   G5NeutronWoodcockManager  tracks a neutron with the Geant4 stepping manager outside the regions and with the
//                             Woodcock loop inside the outermost volume of a region (the envelope) that holds it.
//                             The user tracking action sees one begin and one end per track, as without it.
//
// At a real collision the chosen Geant4 process (the list's own elastic, inelastic or capture process, with its
// models and data sets) does the interaction through its PostStepDoIt. Its energy deposit goes to the sensitive
// detector of the volume at the collision point, the user stepping action sees the collision step, and the
// secondaries are given the parent id and creator process as G4SteppingManager gives them. Null collisions and
// the flight between collisions are not steps: no stepping action sees them. The neutron time limit of the
// reference list (G4NeutronKiller, 10 microseconds) is applied in the flight.
//
// Only the public Geant4 API is used.

#include <DDG4/Factories.h>

#include <G4CrossSectionDataStore.hh>
#include <G4DynamicParticle.hh>
#include <G4EventManager.hh>
#include <G4HadronicProcess.hh>
#include <G4LogicalVolume.hh>
#include <G4Material.hh>
#include <G4NavigationHistory.hh>
#include <G4Navigator.hh>
#include <G4Neutron.hh>
#include <G4PhysListUtil.hh>
#include <G4ProcessManager.hh>
#include <G4ProcessVector.hh>
#include <G4Region.hh>
#include <G4RegionStore.hh>
#include <G4StackManager.hh>
#include <G4Step.hh>
#include <G4SteppingManager.hh>
#include <G4Threading.hh>
#include <G4TouchableHistory.hh>
#include <G4Track.hh>
#include <G4TrackingManager.hh>
#include <G4TransportationManager.hh>
#include <G4UserSteppingAction.hh>
#include <G4UserTrackingAction.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VPhysicsConstructor.hh>
#include <G4VSensitiveDetector.hh>
#include <G4VSolid.hh>
#include <G4VTrackingManager.hh>
#include <Randomize.hh>

#include <atomic>
#include <cmath>
#include <cstdio>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <vector>

namespace {
  struct WoodcockSettings {
    std::vector<std::string> regionNames;
    std::set<const G4Region*> regions;  // filled once, read by all threads afterwards
    double timeLimit = 10.0 * CLHEP::microsecond;
  };
  WoodcockSettings& wsettings() {
    static WoodcockSettings s;
    return s;
  }
  struct Counters {
    std::atomic<long> segments{0}, real{0}, null{0}, exits{0}, killedTime{0}, nativeSteps{0}, boundary{0};
    bool used = false;
    ~Counters() {
      if (used)
        std::printf("G5_NEUTRON_WOODCOCK segments=%ld real=%ld null=%ld exits=%ld killed_time=%ld native_steps=%ld "
                    "boundary_retries=%ld\n", segments.load(), real.load(), null.load(), exits.load(), killedTime.load(),
                    nativeSteps.load(), boundary.load());
    }
  };
  Counters& counters() {
    static Counters c;
    return c;
  }

  inline bool inRegions(const G4VPhysicalVolume* pv) {
    return pv != nullptr && wsettings().regions.count(pv->GetLogicalVolume()->GetRegion()) != 0;
  }

  void collectMaterials(const G4LogicalVolume* lv, std::set<const G4LogicalVolume*>& seen,
                        std::vector<const G4Material*>& out) {
    if (!seen.insert(lv).second) return;
    const G4Material* m = lv->GetMaterial();
    bool have = false;
    for (const G4Material* x : out) have = have || x == m;
    if (!have) out.push_back(m);
    for (std::size_t i = 0; i < lv->GetNoDaughters(); ++i) collectMaterials(lv->GetDaughter(i)->GetLogicalVolume(), seen, out);
  }

  class G5NeutronWoodcockManager : public G4VTrackingManager {
    G4HadronicProcess* m_proc[3]{nullptr, nullptr, nullptr};  // elastic, inelastic, capture
    std::map<const G4LogicalVolume*, std::vector<const G4Material*>> m_materials;  // per envelope
    G4DynamicParticle* m_dp{nullptr};
    G4Step* m_step{nullptr};
    G4TrackVector m_secondaries;
    bool m_forceNative{false};

    struct XS { const G4Material* mat; double part[3]; double sum; };
    std::vector<XS> m_xs;

  public:
    ~G5NeutronWoodcockManager() override { delete m_dp; delete m_step; }

    void PreparePhysicsTable(const G4ParticleDefinition& part) override { forProcesses(part, true); }
    void BuildPhysicsTable(const G4ParticleDefinition& part) override { forProcesses(part, false); }

    void HandOverOneTrack(G4Track* track) override {
      G4EventManager* em = G4EventManager::GetEventManager();
      G4TrackingManager* tm = em->GetTrackingManager();
      if (!m_proc[0]) setup();
      for (G4Track* s : *tm->GimmeSecondaries()) delete s;
      tm->GimmeSecondaries()->clear();
      m_secondaries.clear();
      G4SteppingManager* sm = tm->GetSteppingManager();
      if (track->GetTrackStatus() == fSuspend) track->SetTrackStatus(fAlive);
      // The stepping manager sets the touchable of a new track; the user tracking action needs the track ready.
      sm->SetInitialStep(track);
      G4UserTrackingAction* ta = em->GetUserTrackingAction();
      if (ta) ta->PreUserTrackingAction(track);
      bool first = true;
      while (track->GetTrackStatus() == fAlive) {
        if (!m_forceNative && inRegions(track->GetVolume())) {
          woodcock(track, em);
        } else {
          native(track, sm, first);  // at least one Geant4 step
          m_forceNative = false;
        }
        first = false;
      }
      if (ta) ta->PostUserTrackingAction(track);
      em->StackTracks(&m_secondaries);
      m_secondaries.clear();
      switch (track->GetTrackStatus()) {
      case fSuspend:
      case fSuspendAndWait:
      case fPostponeToNextEvent:
      case fStopButAlive:
        em->GetStackManager()->PushOneTrack(track);
        break;
      default:
        delete track;
        break;
      }
    }

  private:
    void setup() {
      const G4ParticleDefinition* n = G4Neutron::Neutron();
      m_proc[0] = G4PhysListUtil::FindElasticProcess(n);
      m_proc[1] = G4PhysListUtil::FindInelasticProcess(n);
      m_proc[2] = G4PhysListUtil::FindCaptureProcess(n);
      if (!m_proc[0] || !m_proc[1] || !m_proc[2])
        G4Exception("G5NeutronWoodcockManager", "g5w001", FatalException, "neutron elastic, inelastic or capture process missing");
      for (auto* p : m_proc)
        if (p->CrossSectionType() != fHadNoIntegral)
          G4Exception("G5NeutronWoodcockManager", "g5w002", FatalException, "integral cross-section method on a neutron process");
      m_dp = new G4DynamicParticle(n, G4ThreeVector(0, 0, 1), 1.0);
      m_step = new G4Step();
      m_step->NewSecondaryVector();
    }

    static void forProcesses(const G4ParticleDefinition& part, bool prepare) {
      G4ProcessManager* pm = part.GetProcessManager();
      if (pm == nullptr || part.GetMasterProcessManager() == nullptr) return;
      const bool master = part.GetMasterProcessManager() == pm;
      G4ProcessVector* list = pm->GetProcessList();
      for (G4int j = 0; j < G4int(list->size()); ++j) {
        G4VProcess* p = (*list)[j];
        if (prepare) { if (master) p->PreparePhysicsTable(part); else p->PrepareWorkerPhysicsTable(part); }
        else { if (master) p->BuildPhysicsTable(part); else p->BuildWorkerPhysicsTable(part); }
      }
    }

    // Geant4 stepping until the track ends or enters a Woodcock region, as G4TrackingManager::ProcessOneTrack
    // does it but without the user tracking action (called once per track in HandOverOneTrack).
    void native(G4Track* track, G4SteppingManager* sm, bool first) {
      if (!first) sm->SetInitialStep(track);
      sm->GetProcessNumber();
      track->SetStep(sm->GetStep());
      G4ProcessManager* pm = track->GetDefinition()->GetProcessManager();
      pm->StartTracking(track);
      long steps = 0;
      while (track->GetTrackStatus() == fAlive || track->GetTrackStatus() == fStopButAlive) {
        track->IncrementCurrentStepNumber();
        sm->Stepping();
        ++steps;
        if (track->GetTrackStatus() == fAlive && inRegions(track->GetNextVolume())) {
          track->SetTouchableHandle(track->GetNextTouchableHandle());
          break;
        }
      }
      pm->EndTracking();
      counters().nativeSteps.fetch_add(steps, std::memory_order_relaxed);
      G4TrackVector* sec = sm->GetfSecondary();
      for (G4Track* s : *sec) m_secondaries.push_back(s);
      sec->clear();
    }

    void crossSections(double ekin, const std::vector<const G4Material*>& mats, double& smax) {
      m_dp->SetKineticEnergy(ekin);
      m_xs.clear();
      smax = 0;
      for (const G4Material* m : mats) {
        XS x{m, {0, 0, 0}, 0};
        for (int k = 0; k < 3; ++k) {
          x.part[k] = m_proc[k]->GetCrossSectionDataStore()->ComputeCrossSection(m_dp, m);
          x.sum += x.part[k];
        }
        smax = std::max(smax, x.sum);
        m_xs.push_back(x);
      }
    }

    const XS* lookup(const G4Material* m) const {
      for (const XS& x : m_xs)
        if (x.mat == m) return &x;
      return nullptr;
    }

    // Woodcock flight inside the envelope that holds the track; returns when the track is killed or leaves it.
    void woodcock(G4Track* track, G4EventManager* em) {
      counters().segments.fetch_add(1, std::memory_order_relaxed);
      G4Navigator* nav = G4TransportationManager::GetTransportationManager()->GetNavigatorForTracking();
      G4ThreeVector pos = track->GetPosition();
      G4ThreeVector dir = track->GetMomentumDirection();
      nav->LocateGlobalPointAndSetup(pos, &dir, false, false);
      G4TouchableHistory* th = nav->CreateTouchableHistory();
      // The envelope: the outermost volume of the history whose logical volume is in a Woodcock region.
      const int depth = th->GetHistoryDepth();
      int env = -1;
      for (int d = 0; d <= depth; ++d)
        if (inRegions(th->GetVolume(d))) env = d;
      if (env < 0) {  // located outside after all (a point on a boundary): one Geant4 step decides
        delete th;
        track->SetTouchableHandle(G4TouchableHandle(nav->CreateTouchableHistory()));
        m_forceNative = true;
        counters().boundary.fetch_add(1, std::memory_order_relaxed);
        return;
      }
      const G4VPhysicalVolume* envPV = th->GetVolume(env);
      const G4VSolid* envSolid = envPV->GetLogicalVolume()->GetSolid();
      const G4AffineTransform toLocal = th->GetHistory()->GetTransform(th->GetHistory()->GetDepth() - env);
      delete th;
      auto it = m_materials.find(envPV->GetLogicalVolume());
      if (it == m_materials.end()) {
        std::set<const G4LogicalVolume*> seen;
        std::vector<const G4Material*> mats;
        collectMaterials(envPV->GetLogicalVolume(), seen, mats);
        it = m_materials.emplace(envPV->GetLogicalVolume(), mats).first;
      }
      const std::vector<const G4Material*>& mats = it->second;
      const double tlimit = wsettings().timeLimit;

      double smax = 0;
      crossSections(track->GetKineticEnergy(), mats, smax);
      double flight = 0;
      while (true) {
        const double v = track->CalculateVelocity();
        const G4ThreeVector lp = toLocal.TransformPoint(pos), ld = toLocal.TransformAxis(dir);
        const double dexit = envSolid->DistanceToOut(lp, ld);
        const double s = smax > 0 ? -std::log(G4UniformRand()) / smax : DBL_MAX;
        const double move = std::min(s, dexit);
        const double dt = move / v;
        if (dexit <= 0) {  // on the surface, pointing out: one Geant4 step decides
          m_forceNative = true;
          counters().boundary.fetch_add(1, std::memory_order_relaxed);
          return;
        }
        if (track->GetGlobalTime() + dt >= tlimit) {  // G4NeutronKiller of the reference list
          track->SetTrackStatus(fStopAndKill);
          counters().killedTime.fetch_add(1, std::memory_order_relaxed);
          return;
        }
        pos += move * dir;
        flight += move;
        track->SetPosition(pos);
        track->SetGlobalTime(track->GetGlobalTime() + dt);
        track->SetLocalTime(track->GetLocalTime() + dt);
        track->AddTrackLength(move);
        if (s >= dexit) {  // leaves the envelope: 1 nm past the surface, so that the point is outside
          pos += 1e-6 * CLHEP::mm * dir;
          track->SetPosition(pos);
          const G4VPhysicalVolume* pv = nav->LocateGlobalPointAndSetup(pos, &dir, false, false);
          track->SetTouchableHandle(G4TouchableHandle(nav->CreateTouchableHistory()));
          track->SetNextTouchableHandle(track->GetTouchableHandle());
          counters().exits.fetch_add(1, std::memory_order_relaxed);
          if (pv == nullptr) track->SetTrackStatus(fStopAndKill);  // left the world
          return;
        }
        const G4VPhysicalVolume* pv = nav->LocateGlobalPointAndSetup(pos, &dir, true, false);
        const XS* x = pv ? lookup(pv->GetLogicalVolume()->GetMaterial()) : nullptr;
        if (x == nullptr) {
          G4Exception("G5NeutronWoodcockManager", "g5w003", FatalException, "material outside the envelope's list");
          return;
        }
        const double r = G4UniformRand() * smax;
        if (r >= x->sum) {
          counters().null.fetch_add(1, std::memory_order_relaxed);
          continue;
        }
        counters().real.fetch_add(1, std::memory_order_relaxed);
        const int k = r < x->part[0] ? 0 : (r < x->part[0] + x->part[1] ? 1 : 2);
        track->SetTouchableHandle(G4TouchableHandle(nav->CreateTouchableHistory()));
        track->SetNextTouchableHandle(track->GetTouchableHandle());
        track->SetStepLength(flight);
        flight = 0;
        collide(track, em, m_proc[k]);
        if (track->GetTrackStatus() != fAlive) return;
        dir = track->GetMomentumDirection();
        crossSections(track->GetKineticEnergy(), mats, smax);
      }
    }

    // A real collision at the track's position, as G4SteppingManager does a post-step interaction.
    void collide(G4Track* track, G4EventManager* em, G4HadronicProcess* proc) {
      G4Step& step = *m_step;
      track->IncrementCurrentStepNumber();
      const double len = track->GetStepLength();
      step.InitializeStep(track);
      track->SetStepLength(len);
      step.SetStepLength(len);
      track->SetStep(&step);
      *step.GetPostStepPoint() = *step.GetPreStepPoint();
      step.GetPostStepPoint()->SetStepStatus(fPostStepDoItProc);
      step.GetPostStepPoint()->SetProcessDefinedStep(proc);
      step.GetfSecondary()->clear();
      G4VParticleChange* change = proc->PostStepDoIt(*track, step);
      change->UpdateStepForPostStep(&step);
      step.UpdateTrack();
      track->SetTrackStatus(change->GetTrackStatus());
      const G4int n = change->GetNumberOfSecondaries();
      for (G4int i = 0; i < n; ++i) {
        G4Track* s = change->GetSecondary(i);
        s->SetParentID(track->GetTrackID());
        s->SetCreatorProcess(proc);
        if (!s->GetTouchableHandle()) s->SetTouchableHandle(track->GetTouchableHandle());
        if (s->GetKineticEnergy() <= DBL_MIN) {
          G4ProcessManager* spm = s->GetDefinition()->GetProcessManager();
          if (spm && spm->GetAtRestProcessVector()->entries() > 0) s->SetTrackStatus(fStopButAlive);
          else { delete s; continue; }
        }
        step.GetfSecondary()->push_back(s);
      }
      change->Clear();
      if (step.GetTotalEnergyDeposit() > 0)
        if (G4VSensitiveDetector* sd = step.GetPreStepPoint()->GetSensitiveDetector()) sd->Hit(&step);
      if (G4UserSteppingAction* sa = em->GetUserSteppingAction()) sa->UserSteppingAction(&step);
      for (G4Track* s : *step.GetfSecondary()) m_secondaries.push_back(s);
      step.GetfSecondary()->clear();
    }
  };
}

extern "C" void g5_neutron_woodcock_region(const char* name) { wsettings().regionNames.emplace_back(name); }

class G5NeutronWoodcockPhysics : public G4VPhysicsConstructor {
public:
  G5NeutronWoodcockPhysics() : G4VPhysicsConstructor("G5NeutronWoodcock") {}
  void ConstructParticle() override { G4Neutron::NeutronDefinition(); }
  void ConstructProcess() override {
    static std::once_flag once;
    std::call_once(once, [] {
      WoodcockSettings& s = wsettings();
      for (const auto& name : s.regionNames) {
        const G4Region* region = G4RegionStore::GetInstance()->GetRegion(name, false);
        if (region == nullptr) G4Exception("G5NeutronWoodcockPhysics", "g5w004", FatalException, ("no region " + name).c_str());
        s.regions.insert(region);
      }
      counters().used = true;
      std::printf("G5_NEUTRON_WOODCOCK regions=%zu\n", s.regions.size());
    });
    G4Neutron::Definition()->SetTrackingManager(new G5NeutronWoodcockManager());
  }
};

DECLARE_GEANT4_PHYSICS(G5NeutronWoodcockPhysics)
