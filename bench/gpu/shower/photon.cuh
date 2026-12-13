#pragma once
#include "track.hh"
#include "gamma.hh"
#include "../exact/step.cuh"
#include "G4HepEmGammaInteractionCompton.icc"
#include "G4HepEmGammaInteractionConversion.icc"
#include "G4HepEmGammaInteractionPhotoelectric.icc"

namespace shower {
// The mapping between the geometry export and G4HepEm is by material
// and production cuts. Gamma tables share the geometry export's indices.
struct Models {
  Geometry geometry;
  GammaTables photon;
  exact::Tables charged;
  const int* coupleToTable;
  LossTables loss;
};

__device__ inline void appendCharged(const Models& models,const Node& node,
                                     Outcome& out,int pdg,double energy,Vec d,int creator) {
  if (pdg==11 && energy<0.3 && node.plate>=0) {
#ifdef G5_PLATE_RANGE
    double range=models.loss.stacking(node.couple,energy);
#else
    auto& t=models.charged;
    int mc=t.mapping[models.coupleToTable[node.couple]];
    double range=energy>0 ? exact::EM::GetRestRange(t.data.fTheElectronData,mc,energy,log(energy)) : 0.;
#endif
    auto where=models.geometry.intersect(out.next.placement,out.next.position,d);
    if (range<where.clearance) {
      out.dropped+=energy;
      out.restToMatter+=exact::mass;
      return;
    }
  }
  out.children[out.count++]={d,{},energy,pdg,creator};
}

// Sample the three-component form factor distribution by inverse
// transform and reject by the unpolarized Thomson angular factor.
__device__ inline Vec rayleigh(const Atom& atom,double e,Vec d,G4HepEmRandomEngine& rng) {
  double cdf[3],integral[3];
  double sum=0;
  for (int k=0;k<3;++k) {
    double u=atom.scale[k]*e*e;
    double n=atom.exponent[k];
    integral[k]=-expm1(-n*log1p(2*u));
    sum+=atom.amplitude[k]*integral[k]/(atom.scale[k]*n);
    cdf[k]=sum;
  }
  for (;;) {
    double pick=rng.flat()*sum;
    int k=pick<cdf[0] ? 0 : pick<cdf[1] ? 1 : 2;
    double logTail=log1p(-rng.flat()*integral[k]);
    double q=expm1(-logTail/atom.exponent[k]);
    double cosine=1-q/(atom.scale[k]*e*e);
    if (cosine>=-1 && 2*rng.flat()<=1+cosine*cosine)
      return exact::rotate(exact::polar(cosine,rng),d);
  }
}

__device__ inline Outcome samplePhoton(Models& models,const Particle& input,Outcome& out,
                                        Process process,G4HepEmRandomEngine& rng) {
  auto& next=out.next;
  const auto& photon=models.photon;
  const auto& node=models.geometry.nodes[input.placement];
  double e=input.kineticMeV;
  Vec d=input.direction;
  double axis[]={d.x,d.y,d.z}, a[3]{}, b[3]{};
  if (process==Process::compton) {
    out.process=2013;
    using Compton=G4HepEmGammaInteractionCompton;
    double scattered=Compton::SamplePhotonEnergyAndDirection(e,a,axis,&rng);
    Vec dir=exact::vectorOf(a);
    double recoil=e-scattered;
    constexpr double secondaryFloor=0.0001; // 100 eV in the Geant4 Compton model
    if (recoil>secondaryFloor) {
      Vec momentum=translate({e*d.x,e*d.y,e*d.z},dir,-scattered);
      double norm=sqrt(dot(momentum,momentum));
      out.restFromMatter=exact::mass;
      appendCharged(models,node,out,11,recoil,
                    {momentum.x/norm,momentum.y/norm,momentum.z/norm},out.process);
    } else out.deposit+=recoil;
    if (scattered>secondaryFloor) {
      next.direction=dir;
      next.kineticMeV=scattered;
    } else {
      out.terminated=true;
      out.deposit+=scattered;
    }
  } else if (process==Process::pair) {
    out.process=2014;
    using Pair=G4HepEmGammaInteractionConversion;
    auto& charged=models.charged;
    int mc=charged.mapping[models.coupleToTable[node.couple]];
    double electron,positron;
    Pair::SampleKinEnergies(&charged.data,e,log(e),mc,electron,positron,&rng);
    Pair::SampleDirections(axis,a,b,electron,positron,&rng);
    appendCharged(models,node,out,11,electron,exact::vectorOf(a),out.process);
    appendCharged(models,node,out,-11,positron,exact::vectorOf(b),out.process);
    out.terminated=true;
  } else if (process==Process::rayleigh || process==Process::photoelectric) {
    bool elastic=process==Process::rayleigh;
    int index=photon.selectAtom(node.couple,e,elastic,rng.flat());
    if (index<0) { out.transfer=Transfer::invalid; return out; }
    const auto& atom=photon.atoms[index];
    if (elastic) {
      out.process=2011;
      next.direction=rayleigh(atom,e,d,rng);
    } else {
      out.process=2012;
      out.terminated=true;
      int shell=photon.vacancy(atom,e,rng.flat());
      if (shell<0) { out.transfer=Transfer::invalid; return out; }
      double binding=photon.shells[atom.firstShell+shell].binding;
      if (binding>=e) out.deposit=e;
      else {
        double kinetic=e-binding;
        // G4LivermorePhotoElectricModel supplies the incident gamma to
        // its Sauter-Gavrila distribution. Binding reduces the electron
        // energy, but does not enter the angular parameter.
        Vec electronDirection=d;
        if (e<=100.) {
          G4HepEmGammaInteractionPhotoelectric::SamplePhotoElectronDirection(fmax(e,1.e-6),axis,a,&rng);
          electronDirection=exact::vectorOf(a);
        }
        out.restFromMatter=exact::mass;
        appendCharged(models,node,out,11,kinetic,electronDirection,out.process);
        // Hand the atom to Geant4 deexcitation. Its fluorescent photons,
        // electrons and local deposit must add up to this vacancy energy.
        if (shell+1<atom.active) {
          out.transfer=Transfer::vacancy;
          out.atom=atom.z;
          out.shell=shell;
          out.vacancyEnergy=binding;
        } else out.deposit=binding;
      }
    }
  } else {
    out.transfer=process==Process::nuclear ? Transfer::nuclear : Transfer::muonPair;
  }
  if (out.terminated) next.kineticMeV=0;
  return out;
}

__device__ inline Outcome advancePhoton(Models& models,const Particle& input,G4HepEmRandomEngine& rng) {
  Outcome out{};
  out.next=input;
  auto& next=out.next;
  auto& geometry=models.geometry;
  const int where=input.placement;
  if (where<0) { out.transfer=Transfer::locate; return out; }
  const auto& node=geometry.nodes[where];
  auto boundary=geometry.next(where,input.position,input.direction);
  if (boundary.destination==askHost) { out.transfer=Transfer::ambiguous; return out; }
  double e=input.kineticMeV;
  const auto& photon=models.photon;
  double depth=input.depth[0]<0 ? -log(rng.flat()) : input.depth[0];
  auto trial=photon.flight(node.couple,e,depth);
  bool crossing=boundary.distance<trial.distance;
  double distance=crossing ? boundary.distance : trial.distance;
  if (!(distance>=0 && distance<farAway && trial.opacity>=0)) {
    out.transfer=Transfer::invalid;
    return out;
  }
  out.path=out.geometric=distance;
  next.position=translate(input.position,input.direction,distance);
  next.timeNs+=distance/exact::light;
  ++next.step;
  next.boundary=crossing;
  if (crossing) {
    next.depth[0]=fmax(0.,depth-distance*trial.opacity);
    next.placement=boundary.destination;
    out.process=1091;
    if (next.placement==outside) out.transfer=Transfer::leave;
    return out;
  }
  next.depth[0]=-1;
  Process process=trial.choose(rng.flat());
  return samplePhoton(models,input,out,process,rng);
}
}
