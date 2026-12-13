#pragma once
#include "photon.cuh"

namespace shower {
struct LocalMaterial {
  const Geometry& geometry;
  int placement, couple;
  bool plate, shape;
  const LossTables& table;
  Bound* cache;
  int sign;
  __device__ int local() const { return geometry.nodes[placement].couple; }
  __device__ const LossRate& curve(int process) const {
    return table.materials[local()].process[sign][process];
  }
};

__device__ inline double stackingRange(exact::Tables& tab,const LocalMaterial& p,int mc,double e) {
#ifdef G5_PLATE_RANGE
  return p.table.stacking(p.local(),e);
#else
  return exact::EM::GetRestRange(tab.data.fTheElectronData,mc,e,log(e));
#endif
}

// Select the competing lengths with the Geant4 rate bound from the
// last step. An accepted or vetoed discrete trial clears the bound.
__device__ inline void proposal(exact::Tables& tab,const LocalMaterial& mat,G4HepEmElectronTrack& state) {
  auto* t=state.GetTrack();
  const auto& cuts=tab.data.fTheMatCutData->fMatCutData[t->GetMCIndex()];
  auto& region=tab.params.fParametersPerRegion[cuts.fG4RegionIndex];
  double range=state.GetRange(), fraction=region.fDRoverRange, end=region.fFinalRange;
  double limit=range>end ? fraction*range+(1-fraction)*end*(2-end/range) : range;
  int winner=-1;
  double maxStep=mat.table.maximumStep[mat.placement];
  if (maxStep<limit) { limit=maxStep; winner=5; }
  for (int k=0;k<2;++k) {
    double rate=mat.curve(k).update(mat.table.knots,mat.local(),t->GetEKin(),mat.cache[k]);
    if (rate>0) t->SetMFP(1./rate,k);
    else {
      t->SetMFP(1.e30,k);
      t->SetNumIALeft(-1.,k);
    }
  }
  for (int k=3;k>=0;--k) {
    if (t->GetNumIALeft(k)<0) continue;
    double candidate=t->GetMFP(k)*t->GetNumIALeft(k);
    if (candidate<limit) { limit=candidate; winner=k; }
  }
  state.SetPStepLength(limit);
  t->SetGStepLength(limit);
  t->SetWinnerProcessIndex(winner);
}
__device__ inline bool rejected(exact::Tables& tab,const LocalMaterial& mat,G4HepEmTrack* t,double u) {
  int k=t->GetWinnerProcessIndex();
  if (k>=2) return exact::EM::CheckDelta(&tab.data,t,u);
  mat.cache[k]={farAway,0.,-1};
  double finalRate=mat.curve(k).rate(mat.table.knots,t->GetEKin());
  return u>=finalRate*t->GetMFP(k);
}

// A nonboundary scattering displacement must stay inside the mother
// and outside every daughter. Use the actual end point for this query.
__device__ inline double safety(const LocalMaterial& mat,Vec x) {
  auto& geo=mat.geometry;
  auto& v=geo.nodes[mat.placement];
#ifdef G5_QUERIES
  if (mat.table.clearance && !v.children && v.solid.outer==6 && !v.solid.inner) {
    Vec local=v.local.point(x);
    double room=farAway;
#pragma unroll
    for (int k=0;k<6;++k) {
      const auto& f=geo.faces[v.solid.first+k];
      double distance=f.bound-dot(f.normal,local);
      if (fabs(distance)<=geo.tolerance) distance=0.;
      room=fmin(room,distance);
    }
    double answer=fmax(0.,room);
    if (mat.table.geometryErrors) {
      double control=fmax(0.,geo.intersect(mat.placement,x,{}).clearance);
      if (__double_as_longlong(control)!=__double_as_longlong(answer))
        atomicOr(mat.table.geometryErrors,268435456);
    }
    return answer;
  }
#endif
  double distance=geo.intersect(mat.placement,x,{}).clearance;
  for (int j=0;j<v.children;++j)
    distance=fmin(distance,-geo.intersect(v.firstChild+j,x,{}).clearance);
  return fmax(0.,distance);
}

#ifdef G5_BREM_WAVE
template<int Band,class Navigator,bool DeferBrem=false>
#else
template<int Band,class Navigator>
#endif
__device__ inline Outcome stepWith(Models& models,const Particle& input,G4HepEmRandomEngine& rng,
                                   const Navigator& nav) {
  Outcome out{};
  out.next=input;
  if (input.placement<0) { out.transfer=Transfer::locate; return out; }
  auto& geo=models.geometry;
  const auto& node=geo.nodes[input.placement];
  LocalMaterial mat{geo,input.placement,models.coupleToTable[node.couple],node.plate>=0,true,models.loss,out.next.cache,input.id.pdg<0};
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
    auto crossing=nav.next(s.volume,s.pos,s.dir);
    if (crossing.destination==askHost) { out.transfer=Transfer::ambiguous; return out; }
    // An exit from a slice through the lateral surface of its layer can
    // return through the same surface at zero length. Keep that sequence
    // with one Geant4 navigator before sampling any process on this step.
    if (!node.children && node.parent>=0 && crossing.destination>=0 &&
        crossing.destination==geo.nodes[node.parent].parent) {
      out.transfer=Transfer::ambiguous;
      return out;
    }
    if (node.children && input.boundary && crossing.safety<=geo.tolerance) {
      out.transfer=Transfer::ambiguous;
      return out;
    }
    s.distance=crossing.distance;
    s.safety=s.isotropic=crossing.safety;
    s.neighbor=crossing.destination;
  }
  exact::Result r{};
#ifdef G5_BREM_WAVE
  exact::advanceCharged<Band,LocalMaterial,DeferBrem>(models.charged,mat,s,r,rng);
#else
  exact::advanceCharged<Band>(models.charged,mat,s,r,rng);
#endif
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
  out.path=r.path;
  out.geometric=r.geometric;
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

__device__ inline Outcome electronStep(Models& models,const Particle& input,G4HepEmRandomEngine& rng) {
  return stepWith<-1>(models,input,rng,models.geometry);
}
}
