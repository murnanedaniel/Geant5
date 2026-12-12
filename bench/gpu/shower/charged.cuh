#pragma once
#include "photon.cuh"

namespace shower {
struct LocalMaterial {
  const Geometry& geometry;
  int placement, couple;
  bool plate, shape;
};

// A nonboundary scattering displacement must stay inside the mother
// and outside every daughter. Use the actual end point for this query.
__device__ inline double safety(const LocalMaterial& mat,Vec x) {
  auto& geo=mat.geometry;
  auto& v=geo.nodes[mat.placement];
  double distance=geo.intersect(mat.placement,x,{}).clearance;
  for (int j=0;j<v.children;++j)
    distance=fmin(distance,-geo.intersect(v.firstChild+j,x,{}).clearance);
  return fmax(0.,distance);
}

__device__ inline Outcome electronStep(Models& models,const Particle& input,G4HepEmRandomEngine& rng) {
  Outcome out{};
  out.next=input;
  if (input.placement<0) { out.transfer=Transfer::locate; return out; }
  auto& geo=models.geometry;
  const auto& node=geo.nodes[input.placement];
  LocalMaterial mat{geo,input.placement,models.coupleToTable[node.couple],node.plate>=0,true};
  if (mat.couple<0) { out.transfer=Transfer::invalid; return out; }
  exact::Input s{};
  s.pos=input.position;
  s.dir=input.direction;
  s.time=input.timeNs;
  s.energy=input.kineticMeV;
  s.pdg=input.id.pdg;
  s.volume=input.placement;
  s.rest=input.atRest;
  s.first=input.firstScatter;
  s.initial=input.rangeAtEntry;
  s.factor=input.rangeFactor;
  s.minimum=input.minimum;
  s.boundary=input.boundary;
  // A live shower carries dimensionless optical depths already debited
  // for its previous step. Never subtract that distance a second time.
  for (int i=0;i<5;++i) s.left[i]=input.depth[i];
  if (!s.rest) {
    auto crossing=geo.next(s.volume,s.pos,s.dir);
    if (crossing.destination==askHost) { out.transfer=Transfer::ambiguous; return out; }
    s.distance=crossing.distance;
    s.safety=s.isotropic=crossing.safety;
    s.neighbor=crossing.destination;
  }
  exact::Result r{};
  exact::advanceCharged(models.charged,mat,s,r,rng);
  if (r.fail) { out.transfer=Transfer::invalid; return out; }
  auto& next=out.next;
  next.position=r.pos;
  next.direction=r.dir;
  next.timeNs=r.time;
  next.kineticMeV=r.energy;
  next.placement=r.volume;
  next.boundary=r.process==-3;
  next.firstScatter=r.first;
  next.atRest=r.stopped==2;
  next.rangeAtEntry=r.initial;
  next.rangeFactor=r.factor;
  next.minimum=r.minimum;
  ++next.step;
  for (int j=0;j<5;++j) next.depth[j]=r.left[j];
  out.late=r.late;
  out.terminated=(r.stopped==1 && r.energy==0);
  out.deposit=r.deposit;
  out.dropped=r.droppedMeV;
  out.process=r.process;
  if (r.stopped==3) out.transfer=Transfer::nuclear;
  else if (!out.terminated && r.volume==outside) out.transfer=Transfer::leave;
  if (r.process==2 && r.n==2) out.restFromMatter=exact::mass;
  if (r.process==0 && (r.n || r.dropped)) out.restFromMatter=exact::mass;
  if (r.dropped) out.restToMatter+=exact::mass;
  if (out.terminated && s.pdg==11) out.restToMatter+=exact::mass;
  for (int j=0;j<r.n;++j) {
    auto& daughter=r.child[j];
    const int creator=r.process==0 ? 2002 : r.process==1 ? 2003 : r.process==2 ? 2005 : 2001;
    out.children[out.count++]={daughter.dir,daughter.polarization,daughter.energy,daughter.pdg,creator};
  }
  return out;
}
}
