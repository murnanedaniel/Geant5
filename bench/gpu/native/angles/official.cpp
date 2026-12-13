#include <G4DynamicParticle.hh>
#include <G4Gamma.hh>
#include <G4SauterGavrilaAngularDistribution.hh>
#include <G4PhysicalConstants.hh>
#include <Randomize.hh>
#include <CLHEP/Random/JamesRandom.h>
#include <iostream>
#include <stdexcept>
#include <G4Version.hh>

namespace {
struct Feed : CLHEP::HepJamesRandom {
  void* data=nullptr;
  double (*draw)(void*)=nullptr;
  double flat() override { return draw(data); }
  void flatArray(const int n,double* values) override {
    for (int i=0;i<n;++i) values[i]=flat();
  }
};
}
void official(double e,double kinetic,const double* dir,double* result,double (*draw)(void*),void* data) {
  static auto* gamma=G4Gamma::GammaDefinition();
  static G4SauterGavrilaAngularDistribution law;
  static Feed feed;
  G4DynamicParticle photon(gamma,G4ThreeVector(dir[0],dir[1],dir[2]),e);
  auto* original=CLHEP::HepRandom::getTheEngine();
  feed.draw=draw;
  feed.data=data;
  CLHEP::HepRandom::setTheEngine(&feed);
  const auto& v=law.SampleDirection(&photon,kinetic,0,nullptr);
  CLHEP::HepRandom::setTheEngine(original);
  for (int j=0;j<3;++j) result[j]=v[j];
}
void version(double mass) {
  if (CLHEP::electron_mass_c2!=mass || G4VERSION_NUMBER!=1132) throw std::runtime_error("version");
  std::cout<<"Geant4 "<<G4VERSION_NUMBER<<" mass "<<mass<<std::endl;
}
