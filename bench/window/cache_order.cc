// Do the cross sections of Geant4 that remember earlier calls depend on the order of the calls? Build and run inside the image:
//   g++ $(geant4-config --cflags) cache_order.cc -o cache_order $(geant4-config --libs) && ./cache_order
// The elastic CHIPS cross sections fill their tables up to the highest momentum asked for so far and keep a threshold per
// isotope; the electronuclear one keeps the last energy. Three fresh objects get the same 4,400 calls (isotopes of the detector,
// momenta from 1 MeV to 1 TeV), as drawn, shuffled and by rising momentum. Every cross section has to be equal bit by bit.
// For the elastic ones the momentum transfer is sampled as well, with the same seed before each call.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <functional>
#include <random>
#include <vector>
#include "G4ChipsAntiBaryonElasticXS.hh"
#include "G4ChipsHyperonElasticXS.hh"
#include "G4ChipsKaonMinusElasticXS.hh"
#include "G4ChipsKaonPlusElasticXS.hh"
#include "G4ChipsNeutronElasticXS.hh"
#include "G4ChipsPionMinusElasticXS.hh"
#include "G4ChipsPionPlusElasticXS.hh"
#include "G4ChipsProtonElasticXS.hh"
#include "G4DynamicParticle.hh"
#include "G4Electron.hh"
#include "G4ElectroNuclearCrossSection.hh"
#include "G4BaryonConstructor.hh"
#include "G4BosonConstructor.hh"
#include "G4GenericIon.hh"
#include "G4IonConstructor.hh"
#include "G4LeptonConstructor.hh"
#include "G4MesonConstructor.hh"
#include "G4ProcessManager.hh"
#include "G4ParticleTable.hh"
#include "G4StateManager.hh"
#include "G4SystemOfUnits.hh"
#include "Randomize.hh"

struct Call { double p; int z, n; long seed; };
struct Out { double xs, t; };
static int bad = 0;

static void test(const char* name, const std::vector<Call>& calls, const std::function<std::function<Out(const Call&)>()>& fresh) {
  std::vector<std::vector<Out>> out;
  for (int order = 0; order < 3; ++order) {  // 0: as drawn, 1: shuffled, 2: momentum upwards, so the tables grow in steps
    std::vector<int> idx(calls.size());
    for (std::size_t i = 0; i < idx.size(); ++i) idx[i] = int(i);
    if (order == 1) std::shuffle(idx.begin(), idx.end(), std::mt19937(7));
    if (order == 2) std::sort(idx.begin(), idx.end(), [&](int a, int b) { return calls[a].p < calls[b].p; });
    auto f = fresh();
    std::vector<Out> o(calls.size());
    for (int i : idx) o[i] = f(calls[i]);
    out.push_back(o);
  }
  int xs = 0, t = 0, zero = 0;
  for (std::size_t i = 0; i < calls.size(); ++i) {
    zero += !(out[0][i].xs > 0);
    for (int k = 1; k < 3; ++k) {
      xs += std::memcmp(&out[0][i].xs, &out[k][i].xs, 8) != 0;
      t += std::memcmp(&out[0][i].t, &out[k][i].t, 8) != 0;
    }
  }
  bad += xs + t;
  std::printf("%-28s calls %zu  zero or negative %d  cross sections that differ %d  sampled t that differ %d\n", name, calls.size(), zero, xs, t);
}

template <class XS> static std::function<std::function<Out(const Call&)>()> chips(int pdg) {
  return [pdg]() {
    auto* x = new XS();
    return [x, pdg](const Call& c) {
      Out o{x->GetChipsCrossSection(c.p, c.z, c.n, pdg), 0};
      G4Random::setTheSeed(c.seed);
      if (o.xs > 0) o.t = x->GetExchangeT(c.z, c.n, pdg);
      return o;
    };
  };
}

int main() {
  G4StateManager::GetStateManager()->SetNewState(G4State_PreInit);
  G4BosonConstructor().ConstructParticle();
  G4LeptonConstructor().ConstructParticle();
  G4MesonConstructor().ConstructParticle();
  G4BaryonConstructor().ConstructParticle();
  G4IonConstructor().ConstructParticle();
  G4GenericIon::Definition()->SetProcessManager(new G4ProcessManager(G4GenericIon::Definition()));
  G4ParticleTable::GetParticleTable()->SetReadiness();
  G4ParticleDefinition* electron = G4Electron::Definition();
  const int iso[][2] = {{1, 0}, {6, 6}, {7, 7}, {8, 8}, {13, 14}, {14, 14}, {18, 22}, {22, 26}, {24, 28}, {26, 30}, {28, 30}, {29, 34}, {74, 110}, {82, 126}};
  std::mt19937 gen(1);
  std::uniform_real_distribution<double> u(0, 1);
  std::vector<Call> calls;
  for (int i = 0; i < 4000; ++i) {
    const auto& a = iso[gen() % 14];
    calls.push_back({std::exp(std::log(1.) + u(gen) * std::log(1e6)) * MeV, a[0], a[1], long(gen() % 100000000 + 1)});
  }
  for (int i = 0; i < 400; ++i) calls.push_back(calls[i * 7]);  // the same question again
  test("G4ChipsProtonElasticXS", calls, chips<G4ChipsProtonElasticXS>(2212));
  test("G4ChipsNeutronElasticXS", calls, chips<G4ChipsNeutronElasticXS>(2112));
  test("G4ChipsPionPlusElasticXS", calls, chips<G4ChipsPionPlusElasticXS>(211));
  test("G4ChipsPionMinusElasticXS", calls, chips<G4ChipsPionMinusElasticXS>(-211));
  test("G4ChipsKaonPlusElasticXS", calls, chips<G4ChipsKaonPlusElasticXS>(321));
  test("G4ChipsKaonMinusElasticXS", calls, chips<G4ChipsKaonMinusElasticXS>(-321));
  test("G4ChipsHyperonElasticXS", calls, chips<G4ChipsHyperonElasticXS>(3122));
  test("G4ChipsAntiBaryonElasticXS", calls, chips<G4ChipsAntiBaryonElasticXS>(-2212));
  test("G4ElectroNuclearCrossSection", calls, [electron]() {
    auto* x = new G4ElectroNuclearCrossSection();
    return [x, electron](const Call& c) {
      G4DynamicParticle d(electron, G4ThreeVector(0, 0, 1), c.p);
      return Out{x->GetElementCrossSection(&d, c.z, nullptr), 0};
    };
  });
  std::printf("%s\n", bad ? "ORDER MATTERS" : "the order of the calls changes nothing");
  return bad != 0;
}
