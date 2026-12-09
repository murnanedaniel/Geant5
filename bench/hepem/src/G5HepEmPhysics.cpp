// Physics constructor that hands e-, e+ and gamma to the G4HepEm tracking manager.
//
// Registered after the constructors of the reference physics list, so the Geant4 EM
// processes are built as usual (G4HepEm takes the lepto- and photo-nuclear processes from
// them) and the tracking manager then takes over the three particles.
//
// Woodcock tracking of photons is off unless regions are named before the run is
// initialised, through g5_hepem_woodcock_region() (called by stack/ddsim_golden.py).
#include "DDG4/Factories.h"

#include "G4Electron.hh"
#include "G4Gamma.hh"
#include "G4HepEmConfig.hh"
#include "G4HepEmTrackingManager.hh"
#include "G4LogicalVolume.hh"
#include "G4Positron.hh"
#include "G4Region.hh"
#include "G4RegionStore.hh"
#include "G4VSolid.hh"
#include "G4VPhysicsConstructor.hh"

#include <iostream>
#include <mutex>
#include <set>
#include <string>
#include <vector>

namespace {
  std::vector<std::string>& woodcockRegions() {
    static std::vector<std::string> regions;
    return regions;
  }
  int& verbosity() {
    static int level = 0;
    return level;
  }
  double& woodcockEnergyLimit() {
    static double limit = -1.0;  // Geant4 internal units (MeV); negative keeps the G4HepEm default
    return limit;
  }
}

namespace {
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
}

extern "C" void g5_hepem_woodcock_region(const char* name) { woodcockRegions().emplace_back(name); }
extern "C" void g5_hepem_woodcock_energy_limit(double mev) { woodcockEnergyLimit() = mev; }
extern "C" void g5_hepem_verbose(int level) { verbosity() = level; }

class G5HepEmTrackingPhysics : public G4VPhysicsConstructor {
public:
  G5HepEmTrackingPhysics() : G4VPhysicsConstructor("G5HepEmTracking") {}
  void ConstructParticle() override {}
  void ConstructProcess() override {
    // One tracking manager per thread, as in the G4HepEm examples.
    auto* manager = new G4HepEmTrackingManager(verbosity());
    G4HepEmConfig* config = manager->GetConfig();
    static std::once_flag once;
    std::call_once(once, [] {
      for (const auto& name : woodcockRegions())
        if (G4Region* region = G4RegionStore::GetInstance()->GetRegion(name, false)) keepOutermostRoots(region);
    });
    for (const auto& region : woodcockRegions()) config->SetWoodcockTrackingRegion(region);
    if (verbosity() > 0) {
      for (const auto& name : woodcockRegions()) {
        G4Region* region = G4RegionStore::GetInstance()->GetRegion(name, false);
        std::cout << "G5HepEmTrackingPhysics: Woodcock region " << name;
        if (region == nullptr) { std::cout << " not found" << std::endl; continue; }
        std::cout << " with " << region->GetNumberOfRootVolumes() << " root volumes:";
        auto it = region->GetRootLogicalVolumeIterator();
        for (std::size_t i = 0; i < region->GetNumberOfRootVolumes(); ++i, ++it)
          std::cout << " " << (*it)->GetName() << " (" << (*it)->GetSolid()->GetEntityType() << ")";
        std::cout << std::endl;
      }
    }
    if (woodcockEnergyLimit() >= 0.0) config->SetWDTEnergyLimit(woodcockEnergyLimit());
    G4Electron::Definition()->SetTrackingManager(manager);
    G4Positron::Definition()->SetTrackingManager(manager);
    G4Gamma::Definition()->SetTrackingManager(manager);
  }
};

DECLARE_GEANT4_PHYSICS(G5HepEmTrackingPhysics)
