#pragma once
#include "track.hh"
#include <G4DynamicParticle.hh>
#include <G4LossTableManager.hh>
#include <G4MaterialCutsCouple.hh>
#include <G4ParticleTable.hh>
#include <G4Track.hh>
#include <G4SystemOfUnits.hh>
#include <G4VAtomDeexcitation.hh>
#include <algorithm>
#include <cmath>
#include <memory>
#include <stdexcept>
#include <vector>

namespace shower {
// A track leaving the GPU and crossing another region is a continuation.
// Event-level identity must remain stable when the host assigns its G4 ID.
struct Continuation {
  Identity source;
  std::uint64_t completedSteps, nextRandomBlock;
  std::unique_ptr<G4Track> host;
};

inline Continuation resumeOnHost(const Return& request,int trackId,int parentId) {
  const Particle& p=request.particle;
  if (request.reason!=Transfer::leave && request.reason!=Transfer::ambiguous &&
      request.reason!=Transfer::locate && request.reason!=Transfer::nonEM)
    throw std::runtime_error("pending process requires a final state before host tracking");
  auto* definition=G4ParticleTable::GetParticleTable()->FindParticle(p.id.pdg);
  if (!definition || trackId<=0 || parentId<0 || !(p.kineticMeV>=0))
    throw std::runtime_error("cannot restore track");
  auto axis=G4ThreeVector(p.direction.x,p.direction.y,p.direction.z);
  if (std::abs(axis.mag2()-1)>1.e-10) throw std::runtime_error("invalid direction at hand-back");
  auto particle=std::make_unique<G4DynamicParticle>(definition,axis,p.kineticMeV*CLHEP::MeV);
  particle->SetPolarization(p.polarization.x,p.polarization.y,p.polarization.z);
  auto position=G4ThreeVector(p.position.x,p.position.y,p.position.z)*CLHEP::mm;
  auto track=std::make_unique<G4Track>(particle.get(),p.timeNs*CLHEP::ns,position);
  particle.release();
  track->SetTrackID(trackId);
  track->SetParentID(parentId);
  track->SetWeight(p.weight);
  if (p.atRest) track->SetTrackStatus(fStopButAlive);
  return {p.id,p.step,p.nextRandomBlock,std::move(track)};
}

// The caller resolves the local material and cuts from the physical
// placement and inserts each product through the usual stacking rules.
// The residual deposit belongs to the photoelectric interaction point.
struct Relaxation {
  std::vector<Secondary> daughters;
  double depositMeV;
};
inline Relaxation relaxOnHost(const Return& request,const G4MaterialCutsCouple& couple) {
  if (request.reason!=Transfer::vacancy || request.atom<1 || request.shell<0 ||
      !(request.bindingMeV>0)) throw std::runtime_error("invalid atomic vacancy");
  Relaxation out{{},request.bindingMeV};
  auto* process=G4LossTableManager::Instance()->AtomDeexcitation();
  if (!process || !process->CheckDeexcitationActiveRegion(couple.GetIndex())) return out;
  auto* shell=process->GetAtomicShell(request.atom,G4AtomicShellEnumerator(request.shell));
  if (!shell) return out;
  struct Products {
    std::vector<G4DynamicParticle*> values;
    ~Products() { for (auto* p:values) delete p; }
  } products;
  process->GenerateParticles(&products.values,shell,request.atom,couple.GetIndex());
  for (const auto* p:products.values) {
    if (!(out.depositMeV>0)) break;
    double e=std::min(out.depositMeV,p->GetKineticEnergy()/CLHEP::MeV);
    if (!(e>0)) continue;
    auto d=p->GetMomentumDirection(), pol=p->GetPolarization();
    out.daughters.push_back({{d.x(),d.y(),d.z()},{pol.x(),pol.y(),pol.z()},e,
                              p->GetDefinition()->GetPDGEncoding(),2012});
    out.depositMeV-=e;
  }
  return out;
}
}
