// Neutron study (docs/benchmarks/neutrons.md).
//
//   G5NeutronGeneralPhysics  a physics constructor added after those of the reference list (FTFP_BERT). It takes
//                            the neutron's elastic, inelastic and capture processes as the list configured
//                            them (models and cross-section data sets unchanged), removes the three from the
//                            neutron's process manager and gives them to one G4NeutronGeneralProcess, which
//                            is then the only hadronic process the stepping loop asks for a step length.
//                            Geant4 11.3.2 wires this process only in QBBC and has no UI command for it.
//
// Only the public Geant4 API is used. The stock G4NeutronKiller (10 microseconds) stays in place, and the general
// process has the same limit of its own.

#include <DDG4/Factories.h>

#include <G4HadronicParameters.hh>
#include <G4HadronicProcess.hh>
#include <G4Neutron.hh>
#include <G4NeutronGeneralProcess.hh>
#include <G4PhysListUtil.hh>
#include <G4ProcessManager.hh>
#include <G4Threading.hh>
#include <G4VPhysicsConstructor.hh>
#include <G4ios.hh>

class G5NeutronGeneralPhysics : public G4VPhysicsConstructor {
public:
  G5NeutronGeneralPhysics() : G4VPhysicsConstructor("G5NeutronGeneral") {}
  void ConstructParticle() override { G4Neutron::NeutronDefinition(); }
  void ConstructProcess() override {
    const G4ParticleDefinition* neutron = G4Neutron::Neutron();
    G4ProcessManager* pm = neutron->GetProcessManager();
    G4HadronicProcess* el = G4PhysListUtil::FindElasticProcess(neutron);
    G4HadronicProcess* inel = G4PhysListUtil::FindInelasticProcess(neutron);
    G4HadronicProcess* cap = G4PhysListUtil::FindCaptureProcess(neutron);
    if (!el || !inel || !cap) {
      G4Exception("G5NeutronGeneralPhysics::ConstructProcess", "g5n001", FatalException,
                  "the reference list did not give the neutron an elastic, an inelastic and a capture process");
      return;
    }
    pm->RemoveProcess(el);
    pm->RemoveProcess(inel);
    pm->RemoveProcess(cap);
    auto* gen = new G4NeutronGeneralProcess();
    gen->SetElasticProcess(el);
    gen->SetInelasticProcess(inel);
    gen->SetCaptureProcess(cap);
    pm->AddDiscreteProcess(gen);
    if (G4Threading::IsMasterThread())
      G4cout << "G5_NEUTRON_GENERAL elastic=" << el->GetProcessName() << " inelastic=" << inel->GetProcessName()
             << " capture=" << cap->GetProcessName() << " processes_now=" << pm->GetProcessListLength() << G4endl;
  }
};

DECLARE_GEANT4_PHYSICS(G5NeutronGeneralPhysics)
