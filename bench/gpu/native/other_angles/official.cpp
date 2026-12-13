#include <G4DynamicParticle.hh>
#include <G4Gamma.hh>
#include <G4KleinNishinaCompton.hh>
#include <G4ModifiedTsai.hh>
#include <G4ParticleChangeForGamma.hh>
#include <CLHEP/Random/JamesRandom.h>
#include <Randomize.hh>
#include <G4Version.hh>
#include <G4PhysicalConstants.hh>
#include <stdexcept>
#include <vector>

namespace {
struct Feed : CLHEP::HepJamesRandom {
  void* data;
  double (*next)(void*);
  double flat() override {return next(data);}
  void flatArray(int n,double* out) override {
    for (int i=0;i<n;++i) out[i]=flat();
  }
};
struct Compton : G4KleinNishinaCompton {
  Compton() {
    G4DataVector cuts;
    Initialise(G4Gamma::GammaDefinition(),cuts);
  }
  G4ParticleChangeForGamma& output() {return *GetParticleChangeForGamma();}
};
struct EngineScope {
  CLHEP::HepRandomEngine* original;
  EngineScope(Feed& f,double (*u)(void*),void* p):original(CLHEP::HepRandom::getTheEngine()) {
    f.next=u;
    f.data=p;
    CLHEP::HepRandom::setTheEngine(&f);
  }
  ~EngineScope() {CLHEP::HepRandom::setTheEngine(original);}
};
}
double geant4(double energy,double mass,const double* d,double* gamma,const double* kinetic,
              double (*draw)(void*),void* state) {
  if (G4VERSION_NUMBER!=1132 || mass!=CLHEP::electron_mass_c2)
    throw std::runtime_error("inconsistent Geant4");
  auto* particle=G4Gamma::GammaDefinition();
  G4DynamicParticle incoming(particle,G4ThreeVector(d[0],d[1],d[2]),energy);
  static Feed feed;
  static auto* model=new Compton;
  static G4ModifiedTsai angular;
  EngineScope guard(feed,draw,state);
  if (kinetic) {
    G4ThreeVector a,b;
    angular.SamplePairDirections(&incoming,kinetic[0],kinetic[1],a,b);
    for (int j=0;j<3;++j) { gamma[j]=a[j]; gamma[j+3]=b[j]; }
    return 0;
  }
  if (energy<=model->LowEnergyLimit()) return -1.;
  std::vector<G4DynamicParticle*> products;
  model->SampleSecondaries(&products,nullptr,&incoming,0.,energy);
  auto& output=model->output();
  for (int j=0;j<3;++j) gamma[j]=output.GetProposedMomentumDirection()[j];
  for (auto* p:products) delete p;
  return output.GetProposedKineticEnergy();
}
