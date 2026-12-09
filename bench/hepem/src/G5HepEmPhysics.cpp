// Physics constructor that hands e-, e+ and gamma to the G4HepEm tracking manager.
//
// Registered after the constructors of the reference physics list, so the Geant4 EM
// processes are built as usual (G4HepEm takes the lepto- and photo-nuclear processes from
// them) and the tracking manager then takes over the particles.
//
// Settings, all given before the run is initialised through the C functions below
// (stack/ddsim_golden.py calls them):
//   particles         e-/e+ only, gamma only, or all three (default)
//   Woodcock regions  Woodcock tracking of photons in these detector regions (default none)
//   G4HepEm regions   if any are named, G4HepEm tracks a particle only while it is inside
//                     them and the Geant4 processes track it elsewhere (see G5RegionalManager)
//   multiple steps    G4HepEm's combined multiple-scattering and transportation step (default on)
#include "DDG4/Factories.h"
#include "DDG4/Geant4SteppingAction.h"

#include "G4Electron.hh"
#include "G4EventManager.hh"
#include "G4Gamma.hh"
#include "G4HepEmConfig.hh"
#include "G4HepEmTrackingManager.hh"
#include "G4LogicalVolume.hh"
#include "G4Positron.hh"
#include "G4ProcessManager.hh"
#include "G4ProcessVector.hh"
#include "G4VProcess.hh"
#include "G4Region.hh"
#include "G4RegionStore.hh"
#include "G4StackManager.hh"
#include "G4Step.hh"
#include "G4Track.hh"
#include "G4TrackingManager.hh"
#include "G4UserTrackingAction.hh"
#include "G4VPhysicalVolume.hh"
#include "G4VPhysicsConstructor.hh"
#include "G4VSolid.hh"

#include <iostream>
#include <mutex>
#include <set>
#include <string>
#include <vector>

#ifndef G4HepEm_EARLY_TRACKING_EXIT
#error "build G4HepEm with -DG4HepEm_EARLY_TRACKING_EXIT=ON (bench/hepem/build.sh)"
#endif

namespace {
  struct Settings {
    std::vector<std::string> woodcockRegions;
    std::vector<std::string> hepemRegionNames;
    std::set<const G4Region*> hepemRegions;  // filled once, read by all threads afterwards
    double woodcockEnergyLimit = -1.0;       // MeV; negative keeps the G4HepEm default
    int verbosity = 0;
    bool electrons = true, gammas = true;
    bool multipleSteps = true;
  };
  Settings& settings() {
    static Settings s;
    return s;
  }
  thread_local bool t_inHepEm = false;

  inline bool inHepEmRegions(const G4VPhysicalVolume* pv) {
    return pv != nullptr && settings().hepemRegions.count(pv->GetLogicalVolume()->GetRegion()) != 0;
  }

  void collectDescendants(const G4LogicalVolume* lv, std::set<const G4LogicalVolume*>& out) {
    for (std::size_t i = 0; i < lv->GetNoDaughters(); ++i) {
      const G4LogicalVolume* d = lv->GetDaughter(i)->GetLogicalVolume();
      if (out.insert(d).second) collectDescendants(d, out);
    }
  }

  // DD4hep registers every volume that names a region as a root volume of it, so in the ODD
  // calorimeters each slice is a root volume and a Woodcock envelope would be one slice.
  // Keep as root volumes only those that are not inside another root volume of the same
  // region. Which volumes belong to the region does not change.
  void keepOutermostRoots(G4Region* region) {
    std::vector<G4LogicalVolume*> roots;
    auto it = region->GetRootLogicalVolumeIterator();
    for (std::size_t i = 0; i < region->GetNumberOfRootVolumes(); ++i, ++it) roots.push_back(*it);
    std::set<const G4LogicalVolume*> inside;
    for (const G4LogicalVolume* root : roots) collectDescendants(root, inside);
    for (G4LogicalVolume* root : roots) {
      if (inside.count(root) == 0) continue;
      if (root->GetRegion() != region) continue;  // never expected; leave such a volume alone
      region->RemoveRootLogicalVolume(root, false);
    }
    region->UpdateMaterialList();
  }

  // G4HepEm inside the named regions, the Geant4 processes elsewhere.
  //
  // A track is given to G4HepEm if it starts or resumes inside a G4HepEm region, and to the
  // Geant4 tracking manager otherwise. A track that crosses the border is suspended and put
  // back on the stack, as Geant4 does for any suspended track, and resumes with the other
  // engine: G4HepEm stops through its early-exit hook when the next volume is outside, and
  // G5HepEmRegionAction suspends a Geant4-tracked e-, e+ or gamma that enters. The user
  // tracking action sees the end of each part (status fSuspend) and the start of the next.
  // A new track without a touchable (a primary) starts with Geant4.
  class G5RegionalManager : public G4HepEmTrackingManager {
  public:
    using G4HepEmTrackingManager::G4HepEmTrackingManager;

    void HandOverOneTrack(G4Track* track) override {
      if (settings().hepemRegions.empty()) {
        G4HepEmTrackingManager::HandOverOneTrack(track);
        return;
      }
      G4EventManager* em = G4EventManager::GetEventManager();
      // A track suspended at the border by G5HepEmRegionAction still has the volume it came from
      // as its touchable; the volume it enters is the next touchable (Geant4 makes it the current
      // one at the start of the next step).
      if (track->GetTrackStatus() == fSuspend && track->GetNextTouchableHandle())
        track->SetTouchableHandle(track->GetNextTouchableHandle());
      const G4TouchableHandle touchable = track->GetTouchableHandle();
      if (!touchable || !inHepEmRegions(touchable->GetVolume())) {
        native(em, track);
        return;
      }
      if (track->GetTrackStatus() == fSuspend) track->SetTrackStatus(fAlive);
      // G4HepEm calls the pre-tracking action for a new track only.
      if (track->GetCurrentStepNumber() > 0)
        if (G4UserTrackingAction* action = em->GetUserTrackingAction()) action->PreUserTrackingAction(track);
      t_inHepEm = true;
      const bool ended = (track->GetParticleDefinition() == G4Gamma::Definition()) ? TrackGamma(track) : TrackElectron(track);
      t_inHepEm = false;
      if (ended) {
        track->SetTrackStatus(fStopAndKill);
        delete track;
      } else {
        em->GetStackManager()->PushOneTrack(track);  // left the regions: status fSuspend
      }
    }

    // Geant4 builds the tables of a particle's processes only if it has no tracking manager.
    // With G4HepEm regions the Geant4 processes track the particle outside them, so their
    // tables are prepared and built here, as G4VUserPhysicsList does.
    void PreparePhysicsTable(const G4ParticleDefinition& part) override {
      if (!settings().hepemRegionNames.empty()) forProcesses(part, true);
      G4HepEmTrackingManager::PreparePhysicsTable(part);
    }
    void BuildPhysicsTable(const G4ParticleDefinition& part) override {
      if (!settings().hepemRegionNames.empty()) forProcesses(part, false);
      G4HepEmTrackingManager::BuildPhysicsTable(part);
    }

  private:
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

    bool CheckEarlyTrackingExit(G4Track* track, G4EventManager* em, G4UserTrackingAction* action,
                                G4TrackVector& secondaries) const override {
      if (settings().hepemRegions.empty()) return false;
      const G4TouchableHandle& next = track->GetNextTouchableHandle();
      if (!next || inHepEmRegions(next->GetVolume())) return false;
      em->StackTracks(&secondaries);
      track->SetTouchableHandle(next);
      track->SetTrackStatus(fSuspend);
      if (action != nullptr) action->PostUserTrackingAction(track);
      return true;
    }

    // What G4EventManager::DoProcessing does for a particle without a tracking manager.
    static void native(G4EventManager* em, G4Track* track) {
      G4TrackingManager* tm = em->GetTrackingManager();
      tm->ProcessOneTrack(track);
      G4TrackVector* secondaries = tm->GimmeSecondaries();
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
  };
}

extern "C" void g5_hepem_woodcock_region(const char* name) { settings().woodcockRegions.emplace_back(name); }
extern "C" void g5_hepem_woodcock_energy_limit(double mev) { settings().woodcockEnergyLimit = mev; }
extern "C" void g5_hepem_region(const char* name) { settings().hepemRegionNames.emplace_back(name); }
extern "C" void g5_hepem_particles(int electrons, int gammas) {
  settings().electrons = electrons != 0;
  settings().gammas = gammas != 0;
}
extern "C" void g5_hepem_multiple_steps(int on) { settings().multipleSteps = on != 0; }
extern "C" void g5_hepem_verbose(int level) { settings().verbosity = level; }

class G5HepEmTrackingPhysics : public G4VPhysicsConstructor {
public:
  G5HepEmTrackingPhysics() : G4VPhysicsConstructor("G5HepEmTracking") {}
  void ConstructParticle() override {}
  void ConstructProcess() override {
    Settings& s = settings();
    static std::once_flag once;
    std::call_once(once, [&s] {
      for (const auto& name : s.woodcockRegions)
        if (G4Region* region = G4RegionStore::GetInstance()->GetRegion(name, false)) {
          keepOutermostRoots(region);
        } else {
          std::cerr << "G5HepEmTrackingPhysics: no Woodcock region " << name << std::endl;
          std::abort();
        }
      for (const auto& name : s.hepemRegionNames) {
        const G4Region* region = G4RegionStore::GetInstance()->GetRegion(name, false);
        if (region == nullptr) {
          std::cerr << "G5HepEmTrackingPhysics: no region " << name << std::endl;
          std::abort();
        }
        s.hepemRegions.insert(region);
      }
      std::cout << "G5HepEmTrackingPhysics: G4HepEm for" << (s.electrons ? " e- e+" : "") << (s.gammas ? " gamma" : "")
                << "; regions:";
      if (s.hepemRegionNames.empty()) std::cout << " all";
      for (const auto& name : s.hepemRegionNames) std::cout << " " << name;
      std::cout << "; Woodcock regions:";
      if (s.woodcockRegions.empty()) std::cout << " none";
      for (const auto& name : s.woodcockRegions) {
        G4Region* region = G4RegionStore::GetInstance()->GetRegion(name, false);
        std::cout << " " << name << (region ? "" : " (not found)");
        if (region == nullptr) continue;
        auto it = region->GetRootLogicalVolumeIterator();
        for (std::size_t i = 0; i < region->GetNumberOfRootVolumes(); ++i, ++it)
          std::cout << " [" << (*it)->GetName() << " " << (*it)->GetSolid()->GetEntityType() << "]";
      }
      std::cout << "; multiple steps in MSC with transportation: " << (s.multipleSteps ? "on" : "off") << std::endl;
    });
    // One tracking manager per thread, as in the G4HepEm examples.
    auto* manager = new G5RegionalManager(s.verbosity);
    G4HepEmConfig* config = manager->GetConfig();
    for (const auto& region : s.woodcockRegions) config->SetWoodcockTrackingRegion(region);
    if (s.woodcockEnergyLimit >= 0.0) config->SetWDTEnergyLimit(s.woodcockEnergyLimit);
    if (!s.multipleSteps) config->SetMultipleStepsInMSCWithTransportation(false);
    if (s.electrons) {
      G4Electron::Definition()->SetTrackingManager(manager);
      G4Positron::Definition()->SetTrackingManager(manager);
    }
    if (s.gammas) G4Gamma::Definition()->SetTrackingManager(manager);
  }
};

DECLARE_GEANT4_PHYSICS(G5HepEmTrackingPhysics)


namespace dd4hep {
  namespace sim {
    // Suspends an e-, e+ or gamma tracked by the Geant4 processes when it enters a G4HepEm
    // region, so that it resumes with G4HepEm (G5RegionalManager). Only needed, and only
    // added by the steering, when G4HepEm regions are named.
    class G5HepEmRegionAction : public Geant4SteppingAction {
    public:
      G5HepEmRegionAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {}
      void operator()(const G4Step* step, G4SteppingManager*) override {
        if (t_inHepEm) return;
        G4Track* track = step->GetTrack();
        if (track->GetTrackStatus() != fAlive) return;
        const G4StepPoint* post = step->GetPostStepPoint();
        if (post->GetStepStatus() != fGeomBoundary) return;
        const G4ParticleDefinition* def = track->GetParticleDefinition();
        const Settings& s = settings();
        const bool taken = (s.gammas && def == G4Gamma::Definition()) ||
                           (s.electrons && (def == G4Electron::Definition() || def == G4Positron::Definition()));
        if (!taken) return;
        if (inHepEmRegions(post->GetPhysicalVolume()) && !inHepEmRegions(step->GetPreStepPoint()->GetPhysicalVolume()))
          track->SetTrackStatus(fSuspend);
      }
    };
  }
}
using dd4hep::sim::G5HepEmRegionAction;
DECLARE_GEANT4ACTION(G5HepEmRegionAction)
