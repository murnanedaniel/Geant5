// Standard electromagnetic settings of Geant4 that change the number of steps, set in the absorber plates alone (WP9).
// docs/benchmarks/em_settings.md has the plan and the result. These settings change the physics; nothing here is on by default.
//
// The regions of the detector description (ECalBarrelRegion, ...) hold whole calorimeters, silicon and scintillator included.
// So the absorber slices get regions of their own: every logical volume without daughters, made of TungstenDens24 in a region
// ECal* or of Steel235 in a region HCal*, becomes a root volume of G5AbsorberECal or G5AbsorberHCal. All other volumes keep their region.
// With all values left at those of today the output should be bit-identical, which is the control of the job.
//
//   g5_em_settings(apply, ecal_cut, hcal_cut, msc_type, msc_factor, emin, born)
//     apply       1: production cuts also for the secondaries of the photon processes (and annihilation), everywhere
//     *_cut       range cut in mm of e-, e+ and gamma in the plates; the proton cut stays
//     msc_type    step limit of the multiple scattering of e- and e+ in the HCal plates: -1 no own model, 0 minimal, 1 use safety
//     msc_factor  its range factor
//     emin        MeV: an e- below this energy stops in a plate and leaves its energy there. e+ are left out, because they
//                 would not annihilate
//     born        1: the limit emin acts only on secondary electrons when they are made (G5EmSettingsStackAction), so a stopped one costs no
//                 step. G4UserSpecialCuts needs one step for each. The energy is lost either way: the plates are not read out
//
// G5EmSettingsRunAction prints, once per process, the cuts of every region and material in use and the parameters in effect.

#include <DDG4/Factories.h>
#include <DDG4/Geant4RunAction.h>
#include <DDG4/Geant4StackingAction.h>

#include <G4Electron.hh>
#include <G4EmConfigurator.hh>
#include <G4EmParameters.hh>
#include <G4LogicalVolume.hh>
#include <G4LogicalVolumeStore.hh>
#include <G4LossTableManager.hh>
#include <G4Material.hh>
#include <G4MaterialCutsCouple.hh>
#include <G4ProductionCuts.hh>
#include <G4ProductionCutsTable.hh>
#include <G4Region.hh>
#include <G4RegionStore.hh>
#include <G4SystemOfUnits.hh>
#include <G4Track.hh>
#include <G4UrbanMscModel.hh>
#include <G4UserLimits.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VPhysicsConstructor.hh>

#include <atomic>
#include <cstdio>
#include <mutex>
#include <string>
#include <vector>

namespace {
  struct Settings { int apply = 0; double cut[2] = {0.7, 0.7}; int mscType = -1; double mscFactor = 0.04, emin = 0; bool born = false; };
  Settings& settings() { static Settings s; return s; }
  const char* const kRegion[2] = {"G5AbsorberECal", "G5AbsorberHCal"};
  const char* const kPrefix[2] = {"ECal", "HCal"};
  const char* const kMaterial[2] = {"TungstenDens24", "Steel235"};

  // G4UserSpecialCuts asks this for every charged particle in the plate.
  struct ElectronFloor : G4UserLimits {
    double emin;
    explicit ElectronFloor(double e) : emin(e) {}
    G4double GetUserMinEkine(const G4Track& t) override { return t.GetDefinition() == G4Electron::Definition() ? emin : 0.; }
  };

  const G4Region* g_plates[2] = {nullptr, nullptr};   // set once by the master, before the first event
  std::atomic<long> g_killed{0};

  void regions() {
    const Settings& s = settings();
    for (int k = 0; k < 2; ++k) {
      std::vector<G4LogicalVolume*> plates;
      for (G4LogicalVolume* lv : *G4LogicalVolumeStore::GetInstance()) {
        const G4Region* r = lv->GetRegion();
        if (r && r->GetName().rfind(kPrefix[k], 0) == 0 && lv->GetNoDaughters() == 0 && lv->GetMaterial()->GetName() == kMaterial[k]) plates.push_back(lv);
      }
      if (plates.empty()) G4Exception("G5EmSettings", "g5p001", FatalException, "no absorber plate found");
      auto* region = new G4Region(kRegion[k]);
      auto* cuts = new G4ProductionCuts();
      cuts->SetProductionCut(0.7 * mm);
      for (const char* p : {"gamma", "e-", "e+"}) cuts->SetProductionCut(s.cut[k] * mm, p);
      region->SetProductionCuts(cuts);
      g_plates[k] = region;
      auto* floor = s.emin > 0 && !s.born ? new ElectronFloor(s.emin * MeV) : nullptr;
      for (G4LogicalVolume* lv : plates) {
        if (lv->GetUserLimits()) G4Exception("G5EmSettings", "g5p002", FatalException, "an absorber plate has limits already");
        if (floor) lv->SetUserLimits(floor);
        lv->GetRegion()->RemoveRootLogicalVolume(lv, false);   // DD4hep makes every volume a root of its region
        region->AddRootLogicalVolume(lv);
      }
      std::printf("G5_EM_SETTINGS region=%s material=%s plates=%zu\n", kRegion[k], kMaterial[k], plates.size());
    }
  }
}

extern "C" void g5_em_settings(int apply, double ecal_cut, double hcal_cut, int msc_type, double msc_factor, double emin, int born) {
  settings() = Settings{apply, {ecal_cut, hcal_cut}, msc_type, msc_factor, emin, born != 0};
}

class G5EmSettingsPhysics : public G4VPhysicsConstructor {
public:
  G5EmSettingsPhysics() : G4VPhysicsConstructor("G5EmSettings") {}
  void ConstructParticle() override {}
  void ConstructProcess() override {
    // Regions, cuts and limits belong to the shared geometry: once, by the first thread, which is the master.
    static std::once_flag once;
    std::call_once(once, [] { regions(); G4EmParameters::Instance()->SetApplyCuts(settings().apply != 0); });
    const Settings& s = settings();
    if (s.mscType < 0) return;
    for (const char* p : {"e-", "e+"}) {
      auto* m = new G4UrbanMscModel();
      m->SetStepLimitType(s.mscType == 0 ? fMinimal : fUseSafety);
      m->SetRangeFactor(s.mscFactor);
      m->SetLocked(true);   // or the model takes both from the global parameters again
      G4LossTableManager::Instance()->EmConfigurator()->SetExtraEmModel(p, "msc", m, kRegion[1], 0., 100 * MeV);
    }
  }
};

namespace dd4hep::sim {   // mm and keV have other values in here: CLHEP:: is needed
  class G5EmSettingsRunAction : public Geant4RunAction {
  public:
    G5EmSettingsRunAction(Geant4Context* c, const std::string& n) : Geant4RunAction(c, n) {}
    void begin(const G4Run*) override {
      static std::once_flag once;
      std::call_once(once, [] {
        const Settings& s = settings();
        const G4EmParameters* p = G4EmParameters::Instance();
        std::printf("G5_EM_SETTINGS apply_cuts=%d lowest_electron_keV=%g msc_type=%d msc_factor=%g own_cuts_mm=%g,%g hcal_msc=%d,%g electron_floor_MeV=%g,%s\n",
                    int(p->ApplyCuts()), p->LowestElectronEnergy() / CLHEP::keV, int(p->MscStepLimitType()), p->MscRangeFactor(), s.cut[0], s.cut[1],
                    s.mscType, s.mscFactor, s.emin, s.born ? "when made" : "in tracking");
        const G4ProductionCutsTable* t = G4ProductionCutsTable::GetProductionCutsTable();
        for (const G4Region* r : *G4RegionStore::GetInstance()) {
          if (!r->GetProductionCuts()) continue;
          auto it = r->GetMaterialIterator();
          for (std::size_t i = 0; i < r->GetNumberOfMaterials(); ++i, ++it) {
            const G4MaterialCutsCouple* c = t->GetMaterialCutsCouple(*it, r->GetProductionCuts());
            if (!c || !c->IsUsed()) continue;
            const G4ProductionCuts* k = c->GetProductionCuts();
            std::printf("G5_EM_COUPLE region=%s material=%s range_mm=%g,%g,%g energy_keV=%.4g,%.4g,%.4g\n", r->GetName().c_str(), (*it)->GetName().c_str(),
                        k->GetProductionCut(0) / CLHEP::mm, k->GetProductionCut(1) / CLHEP::mm, k->GetProductionCut(2) / CLHEP::mm, (*t->GetEnergyCutsVector(0))[c->GetIndex()] / CLHEP::keV,
                        (*t->GetEnergyCutsVector(1))[c->GetIndex()] / CLHEP::keV, (*t->GetEnergyCutsVector(2))[c->GetIndex()] / CLHEP::keV);
          }
        }
        std::fflush(stdout);
      });
    }
  };

  class G5EmSettingsStackAction : public Geant4StackingAction {
  public:
    G5EmSettingsStackAction(Geant4Context* c, const std::string& n) : Geant4StackingAction(c, n) {}
    TrackClassification classifyNewTrack(G4StackManager*, const G4Track* t) override {
      // A track that was suspended is classified again: only one that has made no step is "just made".
      if (t->GetCurrentStepNumber() != 0 || t->GetParentID() == 0 || t->GetDefinition() != G4Electron::Definition() || t->GetKineticEnergy() >= settings().emin * CLHEP::MeV) return TrackClassification();
      const G4VPhysicalVolume* v = t->GetVolume();
      const G4Region* r = v ? v->GetLogicalVolume()->GetRegion() : nullptr;
      if (r == nullptr || (r != g_plates[0] && r != g_plates[1])) return TrackClassification();
      g_killed.fetch_add(1, std::memory_order_relaxed);
      return TrackClassification(fKill);
    }
  };
}

extern "C" void g5_em_settings_report() {
  std::printf("G5_EM_SETTINGS stopped_when_made=%ld\n", g_killed.load());
  std::fflush(stdout);
}

DECLARE_GEANT4_PHYSICS(G5EmSettingsPhysics)
using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5EmSettingsRunAction)
DECLARE_GEANT4ACTION(G5EmSettingsStackAction)
