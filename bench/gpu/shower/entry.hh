#pragma once
#include "placement.hh"
#include "track.hh"
#include <G4Track.hh>
#include <G4VTouchable.hh>
#include <G4VPhysicalVolume.hh>
#include <G4SystemOfUnits.hh>

namespace shower {
// Persistent state for a continuing charged particle comes from its tracking
// manager. For a photon only the first interaction depth is needed. The state
// is defined at the end of the previous step, with its depth already consumed.
struct History {
  double depth[5]{-1,-1,-1,-1,-1};
  Bound cache[2]{{farAway,0.,-1},{farAway,0.,-1}};
  double initialRange=0;
  double rangeFactor=0.04;
  double minimum=0;
  bool first=true;
};

inline Particle enter(const Index& index,const G4Track& track,const G4VTouchable& touch,
                      const Identity& id,const History& history,std::uint64_t completed,
                      std::uint64_t firstBlock,bool atBoundary,int known=outside) {
  if (track.GetDefinition()->GetPDGEncoding()!=id.pdg ||
      (id.pdg!=22 && id.pdg!=11 && id.pdg!=-11))
    throw std::runtime_error("entry must identify the same EM particle");
  Particle result{};
  result.id=id;
  result.placement=known>=0 ? known : findPath(index,touch.GetHistoryDepth()+1,[&](Key& key,int i) {
    key.push_back(touch.GetVolume(i)->GetInstanceID());
    key.push_back(touch.GetCopyNumber(i));
  });
  if (result.placement<0) throw std::runtime_error("no matching calorimeter placement");
  auto vec=[](const G4ThreeVector& v) { return Vec{v.x(),v.y(),v.z()}; };
  result.position=vec(track.GetPosition()/CLHEP::mm);
  result.direction=vec(track.GetMomentumDirection());
  result.polarization=vec(track.GetPolarization());
  result.timeNs=track.GetGlobalTime()/CLHEP::ns;
  result.kineticMeV=track.GetKineticEnergy()/CLHEP::MeV;
  result.weight=track.GetWeight();
  result.step=completed;
  result.nextRandomBlock=firstBlock;
  result.boundary=atBoundary;
  result.atRest=track.GetTrackStatus()==fStopButAlive;
  result.firstScatter=history.first;
  for (int i=0;i<2;++i) result.cache[i]=history.cache[i];
  result.rangeAtEntry=history.initialRange;
  result.rangeFactor=history.rangeFactor;
  result.minimum=history.minimum;
  for (int i=0;i<5;++i) result.depth[i]=history.depth[i];
  return result;
}
}
