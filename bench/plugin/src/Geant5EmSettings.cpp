// Standard electromagnetic settings of Geant4 that change the number of steps, set in the absorber plates alone (WP9).
// docs/benchmarks/em_settings.md has the plan and the result. These settings change the physics; nothing here is on by default.
//
// The regions of the detector description (ECalBarrelRegion, ...) hold whole calorimeters, silicon and scintillator included.
// So the absorber slices get regions of their own: every logical volume without daughters, made of TungstenDens24 in a region
// ECal* or of Steel235 in a region HCal*, becomes a root volume of G5AbsorberECal or G5AbsorberHCal. All other volumes keep their region.
// One geometry per process: the regions are made once, and a run with another geometry stops (checkPlates).
// With all values left at those of today the output should be bit-identical, which is the control of the job.
//
//   g5_em_settings(apply, ecal_cut, hcal_cut, msc_type, msc_factor, emin, born)
//     apply       1: production cuts also for the secondaries of the photon processes (and annihilation), everywhere
//     *_cut       range cut in mm of e-, e+ and gamma in the plates; the proton cut stays
//     msc_type    step limit of the multiple scattering of e- and e+ in the HCal plates: -1 no own model, 0 minimal, 1 use safety
//     msc_factor  its range factor. The own model was meant for energies below 100 MeV. The thread report shows that Geant4 also uses it above,
//                 in place of WentzelVI, so these arms change two things
//     emin        MeV: an e- below this energy stops in a plate and leaves its energy there. e+ are left out, because they
//                 would not annihilate
//     born        1: the limit emin acts only on secondary electrons when they are made (G5EmSettingsStackAction), so a stopped one costs no
//                 step. G4UserSpecialCuts needs one step for each. The energy is lost either way: the plates are not read out
//
//   g5_em_drop(any, deep, factor)     limits of the drop per calorimeter, in MeV: ECal barrel, ECal endcap, HCal barrel, HCal endcap
//     any         a secondary e- made in a plate below this energy is dropped, wherever it is made. born=1 sets all four to emin
//     deep        below this energy it is dropped if factor * range < distance to the surface of its plate. The range is that of the
//                 Geant4 table, from the mean energy loss. A single electron can go further than that, and its photons can leave the plate
//
// G5EmSettingsRunAction prints, once per process, the cuts of every region and material in use and the parameters in effect. On every
// thread it checks the plates and their region again and prints which model of multiple scattering Geant4 selects for e- and e+ in every
// calorimeter material, with the parameters that this model object has (G5_EM_THREAD), and at the end the electrons this thread dropped.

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
#include <G4NavigationHistory.hh>
#include <G4ProductionCuts.hh>
#include <G4ProductionCutsTable.hh>
#include <G4Positron.hh>
#include <G4Region.hh>
#include <G4RegionStore.hh>
#include <G4RunManagerKernel.hh>
#include <G4SystemOfUnits.hh>
#include <G4Track.hh>
#include <G4Threading.hh>
#include <G4ProcessManager.hh>
#include <G4UrbanMscModel.hh>
#include <G4UserLimits.hh>
#include <G4VSolid.hh>
#include <G4VTouchable.hh>
#include <G4VMscModel.hh>
#include <G4VMultipleScattering.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VPhysicsConstructor.hh>
#include <G4VUserPhysicsList.hh>

#include <atomic>
#include <cstdio>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <utility>
#include <vector>

namespace {
  struct Settings { int apply = 0; double cut[2] = {0.7, 0.7}; int mscType = -1; double mscFactor = 0.04, emin = 0; bool born = false; double any[4] = {0, 0, 0, 0}, deep[4] = {0, 0, 0, 0}, factor = 1; };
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
  thread_local long t_killed = 0;
  // Plates by G4LogicalVolume::GetInstanceID: number of the calorimeter plus one, 0 for every other volume. Written once by the master.
  std::vector<signed char> g_calo;
  std::vector<std::pair<int, std::string>> g_plateName;   // the same plates with their names, in the order of the set-up
  const char* const kCalo[4] = {"ECalBarrel", "ECalEndcap", "HCalBarrel", "HCalEndcap"};
  std::size_t g_nplates[2] = {0, 0};
  std::vector<std::set<std::string>> g_from(2);        // the regions the plates came from

  void fatal(const char* code, const std::string& what) { G4Exception("G5EmSettings", code, FatalException, what.c_str()); }

  // Protected members of Geant4 that say what is in effect, reached through pointers to members.
  struct Msc : G4VMultipleScattering {
    static G4VEmModel* select(G4VMultipleScattering& p, double e, std::size_t couple) { return (p.*(&Msc::SelectModel))(e, couple); }
  };
  struct MscModel : G4VMscModel {
    static std::string text(const G4VMscModel& m) {
      char s[160];
      std::snprintf(s, sizeof s, "%s,type=%d,range=%g,safety=%g,skin=%g,lambda=%g,lateral=%d", m.GetName().c_str(), int(m.*(&MscModel::steppingAlgorithm)),
                    m.*(&MscModel::facrange), m.*(&MscModel::facsafety), m.*(&MscModel::skin), m.*(&MscModel::lambdalimit), int(m.*(&MscModel::latDisplasment)));
      return s;
    }
  };

  // One text per thread: the models in the calorimeters. Two threads, or two arms, with the same text have the same scattering models.
  std::string scattering() {
    std::string text;
    const G4ProductionCutsTable* t = G4ProductionCutsTable::GetProductionCutsTable();
    for (const G4ParticleDefinition* d : {static_cast<const G4ParticleDefinition*>(G4Electron::Definition()), static_cast<const G4ParticleDefinition*>(G4Positron::Definition())}) {
      G4VMultipleScattering* msc = nullptr;
      const G4ProcessVector* v = d->GetProcessManager()->GetProcessList();
      for (G4int i = 0; i < G4int(v->size()); ++i)
        if (auto* m = dynamic_cast<G4VMultipleScattering*>((*v)[i])) {
          if (msc) fatal("g5p006", "two processes of multiple scattering");
          if (!d->GetProcessManager()->GetProcessActivation(i)) fatal("g5p006", "multiple scattering is not active");
          msc = m;
        }
      if (msc == nullptr) fatal("g5p006", "no process of multiple scattering");
      std::map<std::string, std::string> found;        // calorimeter and material -> models by energy. Plate regions count to their calorimeter
      for (const G4Region* r : *G4RegionStore::GetInstance()) {
        const std::string& n = r->GetName();
        const bool plate = r == g_plates[0] || r == g_plates[1];
        if (!r->GetProductionCuts() || (!plate && n.rfind("ECal", 0) != 0 && n.rfind("HCal", 0) != 0)) continue;
        auto it = r->GetMaterialIterator();
        for (std::size_t i = 0; i < r->GetNumberOfMaterials(); ++i, ++it) {
          const G4MaterialCutsCouple* c = t->GetMaterialCutsCouple(*it, r->GetProductionCuts());
          if (!c || !c->IsUsed()) continue;
          std::string models;
          std::string last;
          for (double e : {0.01, 0.1, 1., 10., 99., 101., 10000.}) {   // MeV; the models change at 100 MeV
            auto* m = dynamic_cast<G4VMscModel*>(Msc::select(*msc, e * CLHEP::MeV, c->GetIndex()));
            if (m == nullptr) fatal("g5p006", "no model of multiple scattering in " + n);
            const std::string s = MscModel::text(*m);
            char from[32];
            std::snprintf(from, sizeof from, "%sfrom%g:", models.empty() ? "" : ";", e);
            if (s != last) models += from + s;
            last = s;
          }
          std::string& old = found[(r == g_plates[0] ? kPrefix[0] : r == g_plates[1] ? kPrefix[1] : n.substr(0, 4)) + ("/" + (*it)->GetName())];
          if (old.find(models) == std::string::npos) old += (old.empty() ? "" : "|") + models;
        }
      }
      for (const auto& f : found) text += " " + std::string(d == G4Electron::Definition() ? "e-" : "e+") + ":" + f.first + "=" + f.second;
    }
    return text;
  }

  // The plates of this geometry are those that regions() moved, every one is in its region, and the actions hold the same region.
  void checkPlates() {
    for (int k = 0; k < 2; ++k) {
      if (g_plates[k] == nullptr || g_plates[k] != G4RegionStore::GetInstance()->GetRegion(kRegion[k], false))
        fatal("g5p007", "another geometry than that of the set-up");
      std::size_t n = 0;
      for (const G4LogicalVolume* lv : *G4LogicalVolumeStore::GetInstance()) {
        const G4Region* r = lv->GetRegion();
        if (r == nullptr || lv->GetMaterial()->GetName() != kMaterial[k]) continue;
        if (r == g_plates[k]) ++n;
        else if (r->GetName().rfind(kPrefix[k], 0) == 0 && lv->GetNoDaughters() == 0) fatal("g5p007", "a plate is outside the plate region: " + lv->GetName());
      }
      for (const auto& name : g_from[k]) {
        const G4Region* from = G4RegionStore::GetInstance()->GetRegion(name, false);
        if (from == nullptr || from->GetProductionCuts() == nullptr || from->GetProductionCuts()->GetProductionCut("proton") != g_plates[k]->GetProductionCuts()->GetProductionCut("proton"))
          fatal("g5p007", "the proton cut of the plates is not that of " + name);
      }
      if (n != g_nplates[k] || g_plates[k]->GetNumberOfRootVolumes() != n)
        fatal("g5p007", std::string("the plates are not those of the set-up: ") + kRegion[k]);
    }
  }

  void regions() {
    const Settings& s = settings();
    if (!G4Threading::IsMasterThread()) fatal("g5p003", "the regions have to be made by the master thread");
    if (G4RegionStore::GetInstance()->GetRegion(kRegion[0], false)) fatal("g5p003", "the plate regions exist already");
    for (int k = 0; k < 2; ++k) {
      std::vector<G4LogicalVolume*> plates;
      for (G4LogicalVolume* lv : *G4LogicalVolumeStore::GetInstance()) {
        const G4Region* r = lv->GetRegion();
        if (r && r->GetName().rfind(kPrefix[k], 0) == 0 && lv->GetNoDaughters() == 0 && lv->GetMaterial()->GetName() == kMaterial[k]) plates.push_back(lv);
      }
      if (plates.empty()) G4Exception("G5EmSettings", "g5p001", FatalException, "no absorber plate found");
      auto* region = new G4Region(kRegion[k]);
      auto* cuts = new G4ProductionCuts();
      cuts->SetProductionCut(G4RunManagerKernel::GetRunManagerKernel()->GetPhysicsList()->GetDefaultCutValue());   // protons; compared with the source region at run start
      for (const char* p : {"gamma", "e-", "e+"}) cuts->SetProductionCut(s.cut[k] * mm, p);
      region->SetProductionCuts(cuts);
      g_plates[k] = region;
      g_nplates[k] = plates.size();
      auto* floor = s.emin > 0 && !s.born ? new ElectronFloor(s.emin * MeV) : nullptr;
      for (G4LogicalVolume* lv : plates) {
        if (lv->GetUserLimits()) G4Exception("G5EmSettings", "g5p002", FatalException, "an absorber plate has limits already");
        // A region of the detector description may hold more than cuts. None does today; if one does, the split would lose it. The user
        // information that DD4hep attaches to every region is left behind: its class is private to Geant4Converter.cpp, which never reads it.
        const G4Region* from = lv->GetRegion();
        if (from->GetUserLimits() || from->GetFieldManager() || from->GetFastSimulationManager() || from->GetRegionalSteppingAction())
          fatal("g5p004", "the region of a plate has settings that the plate region would not have: " + from->GetName());
        if (from->GetProductionCuts() && from->GetProductionCuts() != G4ProductionCutsTable::GetProductionCutsTable()->GetDefaultProductionCuts())
          for (const char* p : {"gamma", "e-", "e+", "proton"})
            if (from->GetProductionCuts()->GetProductionCut(p) != G4ProductionCutsTable::GetProductionCutsTable()->GetDefaultProductionCuts()->GetProductionCut(p))
              fatal("g5p004", "the region of a plate has cuts of its own: " + from->GetName());
        g_from[k].insert(from->GetName());
        int calo = -1;
        for (int c = 0; c < 4; ++c) if (from->GetName().rfind(kCalo[c], 0) == 0) calo = c;
        if (calo < 0) fatal("g5p008", "the region of a plate is not one of the four calorimeters: " + from->GetName());
        if (std::size_t(lv->GetInstanceID()) >= g_calo.size()) g_calo.resize(lv->GetInstanceID() + 1, 0);
        g_calo[lv->GetInstanceID()] = (signed char)(calo + 1);
        g_plateName.emplace_back(lv->GetInstanceID(), lv->GetName());
        if (floor) lv->SetUserLimits(floor);
        lv->GetRegion()->RemoveRootLogicalVolume(lv, false);   // DD4hep makes every volume a root of its region
        region->AddRootLogicalVolume(lv);
      }
      std::string names;
      for (const auto& n : g_from[k]) names += (names.empty() ? "" : ",") + n;
      std::printf("G5_EM_SETTINGS region=%s material=%s plates=%zu from=%s\n", kRegion[k], kMaterial[k], plates.size(), names.c_str());
    }
  }
}

extern "C" void g5_em_settings(int apply, double ecal_cut, double hcal_cut, int msc_type, double msc_factor, double emin, int born) {
  Settings s{apply, {ecal_cut, hcal_cut}, msc_type, msc_factor, emin, born != 0};
  if (s.born) for (double& e : s.any) e = emin;
  settings() = s;
}
extern "C" void g5_em_drop(const double* any, const double* deep, double factor) {
  Settings& s = settings();
  for (int c = 0; c < 4; ++c) { s.any[c] = any[c]; s.deep[c] = deep[c]; }
  s.factor = factor;
  s.born = true;
}

// The calorimeter of a plate, 0 to 3, and -1 for any other volume.
int g5_plate_calo(const G4LogicalVolume* lv) {
  const std::size_t i = std::size_t(lv->GetInstanceID());
  return i < g_calo.size() ? g_calo[i] - 1 : -1;
}
const std::vector<std::pair<int, std::string>>& g5_plate_names() { return g_plateName; }
// Distance of a track that was just made to the surface of its plate. The plates have no daughters, so it is the distance to the next volume.
double g5_plate_distance(const G4Track& t) {
  return t.GetVolume()->GetLogicalVolume()->GetSolid()->DistanceToOut(t.GetTouchable()->GetHistory()->GetTopTransform().TransformPoint(t.GetPosition()));
}
double g5_plate_range(const G4Track& t) {
  return G4LossTableManager::Instance()->GetRange(t.GetDefinition(), t.GetKineticEnergy(), t.GetVolume()->GetLogicalVolume()->GetMaterialCutsCouple());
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
        std::printf("G5_EM_DROP any_MeV=%g,%g,%g,%g deep_MeV=%g,%g,%g,%g factor=%g on=%d\n", s.any[0], s.any[1], s.any[2], s.any[3], s.deep[0], s.deep[1], s.deep[2],
                    s.deep[3], s.factor, int(s.born));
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
      if (g_plates[0] != nullptr) checkPlates();
      if (G4Threading::IsMultithreadedApplication() && G4Threading::IsMasterThread()) return;   // the master tracks nothing
      std::printf("G5_EM_THREAD id=%d plates=%zu,%zu%s\n", G4Threading::G4GetThreadId(), g_nplates[0], g_nplates[1], scattering().c_str());
      std::fflush(stdout);
    }
    void end(const G4Run*) override {
      if (!settings().born || (G4Threading::IsMultithreadedApplication() && G4Threading::IsMasterThread())) return;
      std::printf("G5_EM_THREAD_END id=%d dropped=%ld\n", G4Threading::G4GetThreadId(), t_killed);
      std::fflush(stdout);
    }
  };

  class G5EmSettingsStackAction : public Geant4StackingAction {
  public:
    G5EmSettingsStackAction(Geant4Context* c, const std::string& n) : Geant4StackingAction(c, n) {}
    TrackClassification classifyNewTrack(G4StackManager*, const G4Track* t) override {
      // A track that was suspended is classified again: only one that has made no step is "just made".
      if (t->GetCurrentStepNumber() != 0 || t->GetParentID() == 0 || t->GetDefinition() != G4Electron::Definition()) return TrackClassification();
      const G4VPhysicalVolume* v = t->GetVolume();
      const int calo = v ? g5_plate_calo(v->GetLogicalVolume()) : -1;
      if (calo < 0) return TrackClassification();
      const Settings& s = settings();
      const double e = t->GetKineticEnergy() / CLHEP::MeV;
      if (e >= s.any[calo] && (e >= s.deep[calo] || !(s.factor * g5_plate_range(*t) < g5_plate_distance(*t)))) return TrackClassification();
      g_killed.fetch_add(1, std::memory_order_relaxed);
      ++t_killed;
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
