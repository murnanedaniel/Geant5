// Included only by a private build of Geant5EmSettings.cpp. The detector
// callback and the ordinary physics constructor invoke the same region
// builder under one shared initialization flag. All cut checks stay active.
#include <DDG4/Geant4DetectorConstruction.h>
namespace {
void ensurePlates() {
  static std::once_flag flag;
  std::call_once(flag,[] {
    auto* manager=G4RunManagerKernel::GetRunManagerKernel();
    if (!manager || !manager->GetPhysicsList()) fatal("g5p010","missing physics list during plate setup");
    regions();
  });
}
}
namespace dd4hep::sim {
class G5PlateSetup final : public Geant4DetectorConstruction {
public:
  G5PlateSetup(Geant4Context* c,const std::string& name):Geant4DetectorConstruction(c,name) {}
  void constructSensitives(Geant4DetectorConstructionContext*) override {
    ensurePlates();
    for (int k=0;k<2;++k)
      if (G4RegionStore::GetInstance()->GetRegion(kRegion[k],false)!=g_plates[k] || !g_plates[k])
        fatal("g5p011","missing absorber region");
    std::printf("G5_PLATES_READY thread=%d counts=%zu,%zu\n",G4Threading::G4GetThreadId(),g_nplates[0],g_nplates[1]);
  }
};
}
DECLARE_GEANT4ACTION_NS(dd4hep::sim,G5PlateSetup)
