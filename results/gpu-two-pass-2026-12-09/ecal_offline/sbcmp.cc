// Photon energies sampled with the bremsstrahlung models of Geant4 for electrons of fixed energy. sbcmp <samples> <out dir>
#include <G4Box.hh>
#include <G4DataVector.hh>
#include <G4DynamicParticle.hh>
#include <G4Electron.hh>
#include <G4Gamma.hh>
#include <G4EmStandardPhysics.hh>
#include <G4LogicalVolume.hh>
#include <G4MaterialCutsCouple.hh>
#include <G4NistManager.hh>
#include <G4PVPlacement.hh>
#include <G4ProductionCuts.hh>
#include <G4ProductionCutsTable.hh>
#include <G4Region.hh>
#include <G4RunManagerFactory.hh>
#include <G4SeltzerBergerModel.hh>
#include <G4SystemOfUnits.hh>
#include <G4VModularPhysicsList.hh>
#include <G4VUserDetectorConstruction.hh>
#include <G4VUserPrimaryGeneratorAction.hh>
#include <G4eBremsstrahlungRelModel.hh>
#include <cstdio>
#include <fstream>
struct Det : G4VUserDetectorConstruction {
  G4VPhysicalVolume* Construct() override {
    auto* n = G4NistManager::Instance();
    auto* w = new G4LogicalVolume(new G4Box("w", 1 * m, 1 * m, 1 * m), n->FindOrBuildMaterial("G4_AIR"), "w");
    auto* tg = new G4Material("W178", 74, 183.84 * g / mole, 17.8 * g / cm3);
    double x = -60;
    for (auto* mat : {tg, n->FindOrBuildMaterial("G4_Cu"), n->FindOrBuildMaterial("G4_Si")})
      new G4PVPlacement(nullptr, {(x += 30) * cm, 0, 0}, new G4LogicalVolume(new G4Box("b", 5 * cm, 5 * cm, 5 * cm), mat, "b"), "b", w, false, 0);
    return new G4PVPlacement(nullptr, {}, w, "w", nullptr, false, 0);
  }
};
struct Gen : G4VUserPrimaryGeneratorAction { void GeneratePrimaries(G4Event*) override {} };
int main(int, char** argv) {
  const long N = std::atol(argv[1]);
  auto* run = G4RunManagerFactory::CreateRunManager(G4RunManagerType::SerialOnly);
  run->SetUserInitialization(new Det);
  auto* pl = new G4VModularPhysicsList;
  pl->RegisterPhysics(new G4EmStandardPhysics(0));
  run->SetUserInitialization(pl);
  run->SetUserAction(new Gen);
  run->Initialize();
  run->BeamOn(0);
  auto* table = G4ProductionCutsTable::GetProductionCutsTable();
  G4DataVector cuts;
  for (double v : *table->GetEnergyCutsVector(0)) cuts.push_back(v);
  G4SeltzerBergerModel sb;
  G4eBremsstrahlungRelModel rel;
  sb.SetHighEnergyLimit(1 * GeV);
  rel.SetLowEnergyLimit(1 * GeV);
  sb.Initialise(G4Electron::Electron(), cuts);
  rel.Initialise(G4Electron::Electron(), cuts);
  std::ofstream info(std::string(argv[2]) + "/info.txt");
  info.precision(10);
  for (std::size_t i = 0; i < table->GetTableSize(); ++i) {
    const auto* c = table->GetMaterialCutsCouple(int(i));
    const auto* mat = c->GetMaterial();
    if (mat->GetName() == "G4_AIR") continue;
    for (double e : {0.3, 0.6, 1., 2., 3., 10., 30., 100., 300., 999., 1500., 10000.}) {
      G4VEmModel& model = e < 1000 ? static_cast<G4VEmModel&>(sb) : rel;
      const double cut = cuts[i];
      const double xs = model.CrossSectionPerVolume(mat, G4Electron::Electron(), e * MeV, cut, e * MeV);
      const std::string name = mat->GetName() + "_" + std::to_string(int(e * 10));
      info << name << " " << mat->GetZ() << " " << e << " " << cut / MeV << " " << mat->GetElectronDensity() * cm3 << " " << xs * cm << "\n";
      std::vector<float> k;
      k.reserve(N);
      std::vector<G4DynamicParticle*> out;
      G4DynamicParticle d(G4Electron::Electron(), G4ThreeVector(0, 0, 1), e * MeV);
      for (long j = 0; j < N; ++j) {
        out.clear();
        model.SampleSecondaries(&out, c, &d, cut, e * MeV);
        for (auto* p : out) {
          if (p->GetDefinition() == G4Gamma::Gamma()) k.push_back(float(p->GetKineticEnergy() / MeV));
          delete p;
        }
      }
      auto* f = std::fopen((std::string(argv[2]) + "/" + name + ".f4").c_str(), "wb");
      std::fwrite(k.data(), 4, k.size(), f);
      std::fclose(f);
    }
  }
  delete run;
}
