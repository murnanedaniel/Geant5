#pragma once
#include "record.hh"
#include <cstdint>
#include <cstdlib>
#include "../random.hh"
#include "G4HepEmRandomEngine.hh"
#include "G4HepEmRunUtils.icc"
#include "G4HepEmInteractionUtils.icc"
#include "G4HepEmElectronEnergyLossFluctuation.icc"
#include "G4HepEmElectronInteractionUMSC.icc"
#include "G4HepEmElectronInteractionIoni.icc"
#include "G4HepEmElectronInteractionBrem.icc"
#include "G4HepEmPositronInteractionAnnihilation.icc"
#include "G4HepEmElectronManager.icc"

G4HepEmHostDevice double G4HepEmRandomEngine::flat() {
#if defined(__CUDA_ARCH__) || defined(G5_CHECK_HOST)
  return static_cast<g5c::Rng*>(fObject)->u();
#else
  std::abort();
#endif
}
G4HepEmHostDevice void G4HepEmRandomEngine::flatArray(int n,double* values) {
  for (int k=0;k<n;++k) values[k] = flat();
}

#include "transport.cuh"
#include "wentzel.cuh"

namespace exact {
using EM = G4HepEmElectronManager;
using Ion = G4HepEmElectronInteractionIoni;
using Brem = G4HepEmElectronInteractionBrem;
struct Tables {
  G4HepEmData data;
  G4HepEmParameters params;
  const Row* rows;
  const int* mapping;
  int couples;
#ifdef G5_QUERIES
  bool placedRates{};
#endif
};
struct Child {
  int pdg,parent,event,volume;
  Vec pos,dir,polarization;
  double time,energy;
};
struct Result {
  Vec pos,dir;
  double time,energy,deposit,geometric,path;
  double left[5], initial, factor, minimum, droppedMeV;
  bool first;
  int process,volume,stopped,draws,late,dropped,n,fail;
  Child child[2];
};
__device__ Vec vectorOf(const double* v) { return {v[0],v[1],v[2]}; }
__device__ void add(Result& y, const Input& s, int pdg, double e, Vec dir) {
  y.child[y.n++] = {pdg,s.track,s.event,y.volume,y.pos,dir,{},y.time,e};
}
__device__ void annihilate(Result& y,const Input& s,G4HepEmRandomEngine& rng) {
  // The 11.3.2 two-photon model is isotropic in the pair rest frame.
  // The polarizations are transverse there and are kept on boosting.
  Vec axis = polar(2*rng.flat()-1,rng);
  double sn,cs;
  sincospi(2*rng.flat(),&sn,&cs);
  double total = y.energy+2*mass;
  double momentum = sqrt(y.energy*total);
  double invariant = sqrt(2*mass*total);
  double cosine = axis.x*y.dir.x+axis.y*y.dir.y+axis.z*y.dir.z;
  Vec k = axis*(invariant/2) + y.dir*((momentum+(total-invariant)*cosine)/2);
  Vec other = y.dir*momentum + k*(-1);
  double ea = norm(k), eb = norm(other);
  add(y,s,22,ea,k*(1/ea));
  add(y,s,22,eb,other*(1/eb));
  y.child[0].polarization = rotate({cs,sn,0},axis);
  y.child[1].polarization = rotate({-sn,cs,0},axis);
  y.energy = 0;
  y.stopped = 1;
}
__device__ double remaining(const Input& s,int k,G4HepEmRandomEngine& r) {
  if (s.left[k]<0) return -log(r.flat());
  return fmax(0.,s.left[k] - (s.mfp[k]>0 ? s.previous/s.mfp[k] : 0));
}
// Standalone record replay uses its own step proposal. Live navigation
// supplies a material-specific overload with persistent bounds.
__device__ inline void proposal(Tables&,const Placement&,G4HepEmElectronTrack&) {}
__device__ inline bool rejected(Tables& tab,const Placement&,G4HepEmTrack* t,double u) {
  return EM::CheckDelta(&tab.data,t,u);
}
__device__ inline double stackingRange(Tables& t,const Placement&,int mc,double energy) {
  return EM::GetRestRange(t.data.fTheElectronData,mc,energy,log(energy));
}
#ifdef G5_BREM_WAVE
// Private sentinel between two device kernels. It must never reach close().
constexpr int queuedBrem=-7083;
template<class Volume,bool DeferBrem=false,bool ResumeBrem=false>
#else
template<class Volume>
#endif
__device__ void collide(Tables& tab, const Input& s,const Volume& p, int mc,
                        G4HepEmTrack* t, Result& y, G4HepEmRandomEngine& r, const Row* table) {
#ifdef G5_BREM_WAVE
  static_assert(!(DeferBrem && ResumeBrem));
  if (ResumeBrem && y.process!=1) { y.fail=1; return; }
  const int k=ResumeBrem ? 1 : y.process;
#else
  const int k = y.process;
#endif
  y.left[k] = -1;
  const double energy = y.energy;
  const bool electron = s.pdg==11;
  const auto& cuts = tab.data.fTheMatCutData->fMatCutData[mc];
#ifdef G5_BREM_WAVE
  // The deferred branch has consumed the veto draw and updated its
  // rate cache. The resume call must never take a second veto draw.
  if constexpr (!ResumeBrem)
#endif
  if (k<4 && rejected(tab,p,t,r.flat())) { y.process = -4; return; }
  if (k==2) {
    annihilate(y,s,r);
  } else if (k==4) {
    if (energy<100) return;
    auto b = band(table,energy);
    double moment;
    double rate = b.rates(b.split(),2,moment);
    Element target{};
    Vec old = y.dir;
    double u = b.scatter(b.split(),2,rate,y.dir,r,target);
    if (u==0) return;
    double p2 = energy*(energy+2*mass);
    double recoil = fmin(energy,p2*u/(target.mass+(mass+energy)*u));
    y.energy -= recoil;
    // All six regions use the 0.7 mm proton cut (0.070 MeV).
    if (recoil>0.070) {
      Vec v = old*sqrt(p2) + y.dir*(-sqrt(y.energy*(y.energy+2*mass)));
      int ion = 1000000000 + int(target.z)*10000 + int(round(target.mass/931.494))*10;
      add(y,s,ion,recoil,v*(1/norm(v)));
    } else y.deposit += recoil;
  } else if (k==3) {
    // Hand a selected electronuclear interaction back to the hadronic engine.
    // No simulated hadronic final state is claimed for this row.
    return;
  } else {
    double primary[] = {y.dir.x,y.dir.y,y.dir.z}, secondary[3], e;
    if (k==0) {
      if (energy <= cuts.fSecElProdCutE*(electron ? 2 : 1)) return;
      e = electron ? Ion::SampleETransferMoller(cuts.fSecElProdCutE,energy,&r)
                   : Ion::SampleETransferBhabha(cuts.fSecElProdCutE,energy,&r);
      Ion::SampleDirections(energy,e,secondary,primary,&r);
      if (e<0.3 && p.plate &&
          stackingRange(tab,p,mc,e) < safety(p,y.pos))
      {
        y.dropped = 1;
        y.droppedMeV = e;
      } else add(y,s,11,e,vectorOf(secondary));
    } else {
      if (energy<=cuts.fSecGamProdCutE) return;
#ifdef G5_BREM_WAVE
      if constexpr (DeferBrem) { y.process=queuedBrem; return; }
#endif
      e = energy<tab.params.fElectronBremModelLim ?
          Brem::SampleETransferSB(&tab.data,energy,log(energy),mc,&r,electron) :
          Brem::SampleETransferRB(&tab.data,energy,log(energy),mc,&r,electron);
      Brem::SampleDirections(energy,e,secondary,primary,&r);
      add(y,s,22,e,vectorOf(secondary));
    }
    y.dir = vectorOf(primary);
    y.energy -= e;
  }
}

#ifdef G5_BREM_WAVE
template<int Band=-1,class Volume,bool DeferBrem=false>
#else
template<int Band=-1,class Volume>
#endif
__device__ void advanceCharged(Tables& tab,const Volume& p,const Input& s,Result& y,
                               G4HepEmRandomEngine& r) {
  y.droppedMeV = 0;
  y.first = s.first;
  y.initial = y.minimum = y.factor = 0;
  for (auto& left : y.left) left = -1;
  y.n = y.fail = y.stopped = y.dropped = 0;
  y.volume = s.volume;
  y.time = s.time;
  y.energy = s.energy;
  y.pos = s.pos;
  y.dir = s.dir;
  y.geometric = y.path = y.deposit = 0;

  if (s.rest) {
    y.process = 2;
    annihilate(y,s,r);
    const auto& a=y.child[0];
    const auto& b=y.child[1];
    if (s.energy!=0 || y.n!=2 || a.pdg!=22 || b.pdg!=22 ||
        fabs(a.energy-mass)>1.e-12 || fabs(b.energy-mass)>1.e-12 ||
        norm(a.dir+b.dir)>1.e-12) y.fail=1;
  } else {
    const int mc = tab.mapping[p.couple];
    G4HepEmElectronTrack state;
    auto* t = state.GetTrack();
    auto* urban = state.GetMSCTrackData();
    t->SetCharge(s.pdg==11 ? -1 : 1);
    t->SetEKin(s.energy,log(s.energy));
    t->SetMCIndex(mc);
    t->SetOnBoundary(s.boundary);
    t->SetSafety(s.boundary ? s.safety : s.isotropic);
    urban->fInitialRange = s.initial;
    urban->fDynamicRangeFactor = s.factor;
    urban->fTlimitMin = s.minimum;
    urban->fIsFirstStep = s.first;
    // Band -2 is a queue proven below the transition. Both negative
    // bands keep the complete G4HepEm discrete interaction query.
    bool high = Band==-1 ? s.energy>=100 : Band==1;
    for (int j=0;j<4;++j)
      t->SetNumIALeft((j==2 && s.pdg==11) || (j==3 && !high) ? 1.e20 : remaining(s,j,r),j);
#ifdef G5_QUERIES
    // Only the placed-volume proposal replaces both electromagnetic
    // rates. The control retains the full preliminary query.
    if (Band<0 && !tab.placedRates) {
#else
    if constexpr (Band<0) {
#endif
      EM::HowFarToDiscreteInteraction(&tab.data,&tab.params,&state);
    } else {
      // The live proposal below already supplies the Geant4 ionisation
      // and bremsstrahlung bounds. Query only the other two processes.
      auto* data=s.pdg==11 ? tab.data.fTheElectronData : tab.data.fThePositronData;
      double logE=t->GetLogEKin();
      state.SetRange(EM::GetRestRange(data,mc,s.energy,logE));
      int material=tab.data.fTheMatCutData->fMatCutData[mc].fHepEmMatIndex;
      double ann=s.pdg==11 ? 0. : EM::ComputeMacXsecAnnihilationForStepping(
        s.energy,tab.data.fTheMaterialData->fMaterialData[material].fElectronDensity);
      double nuclear=EM::GetMacXSecNuclearForStepping(data,material,s.energy,logE);
      t->SetMFP(ann>0 ? 1./ann : kALargeValue,2);
      t->SetMFP(nuclear>0 ? 1./nuclear : kALargeValue,3);
    }
    proposal(tab,p,state);
    auto* rows = tab.rows + grid*(p.couple + (s.pdg<0 ? tab.couples : 0));
    Mixed w{};
    double proposed = state.GetPStepLength();
    double hardRate = 0;
    y.left[4] = -1;
    const auto* losses = s.pdg==11 ? tab.data.fTheElectronData : tab.data.fThePositronData;
    if (high) {
      auto b = band(rows,s.energy);
      double unused;
      hardRate = b.rates(b.split(),2,unused);
      y.left[4] = remaining(s,4,r);
      if (hardRate*proposed>y.left[4]) {
        proposed = y.left[4]/hardRate;
        t->SetWinnerProcessIndex(4);
      }
      w.start(b,state.GetRange(),s.isotropic,proposed,losses,mc,s.energy,rows);
      if (w.limit<proposed) t->SetWinnerProcessIndex(-2);
      t->SetGStepLength(w.projected);
    } else EM::HowFarToMSC(&tab.data,&tab.params,&state,&r);
    double momentum = sqrt(s.energy*(s.energy+2*mass));
    bool crossed = s.distance<=t->GetGStepLength();
    y.geometric = fmin(s.distance,t->GetGStepLength());
    y.pos = s.pos + s.dir*y.geometric;
    t->SetDirection(y.dir.x,y.dir.y,y.dir.z);
    t->SetGStepLength(y.geometric);
    t->SetOnBoundary(crossed);
    y.process = crossed ? -3 : t->GetWinnerProcessIndex();
    if (high) {
      w.truncate(y.geometric,state.GetRange(),proposed,losses,mc,s.energy,rows);
      state.SetPStepLength(w.path);
    } else EM::UpdatePStepLength(&state);
    y.path = state.GetPStepLength();
    state.SavePreStepEKin();
    EM::UpdateNumIALeft(&state);
    for (int j=0;j<4;++j) y.left[j] = t->GetNumIALeft(j);
    if (high) y.left[4] -= hardRate*y.path;
    y.initial = urban->fInitialRange;
    y.factor = urban->fDynamicRangeFactor;
    y.first = urban->fIsFirstStep;
    y.minimum = urban->fTlimitMin;
    if (y.path>0 && !EM::ApplyMeanEnergyLoss(&tab.data,&tab.params,&state)) {
      Vec disp{};
      if (high) {
        if (y.path>5.e-8 && y.path<state.GetRange()) disp = w.sample(y.geometric,y.dir,r);
      } else {
        EM::SampleMSC(&tab.data,&tab.params,&state,&r);
        y.dir = vectorOf(t->GetDirection());
        if (urban->fIsDisplace) disp = vectorOf(urban->fDisplacement);
      }
      double length = norm(disp);
      if (length>5.e-8 && !crossed) {
        double room = 0.99*(p.shape ? safety(p,y.pos) : s.isotropic-y.geometric);
        if (room>5.e-8) y.pos = y.pos + disp*fmin(1.,room/length);
      }
      EM::SampleLossFluctuations(&tab.data,&tab.params,&state,&r);
    }
    y.time += y.geometric*(s.energy+mass)/(momentum*light);
    y.energy = t->GetEKin();
    y.deposit = t->GetEnergyDeposit();
    y.volume = relocate(s,crossed);
    if (y.energy>0 && y.process>=0 && y.process<5) {
#ifdef G5_BREM_WAVE
      collide<Volume,DeferBrem>(tab,s,p,mc,t,y,r,rows);
#else
      collide(tab,s,p,mc,t,y,r,rows);
#endif
    }
    if (y.energy<=0 && !y.stopped) y.stopped = s.pdg==11 ? 1 : 2;
  }
  if (y.process==3 && y.energy>0) y.stopped = 3; // boundary to hadronic transport
  y.late = y.time-norm(y.pos)/light > 25.5;
  // The production window action only stops a moving, alive
  // track. A positron that has just ranged out still has its
  // at-rest annihilation. Apply the window to that result.
  if (y.late && y.stopped==2) {
    if (s.pdg!=-11 || y.energy!=0. || y.n!=0 || s.rest) y.fail=1;
    y.late=0;
  }
  if (y.late) y.stopped = 1;
  if (!(y.energy>=0 && y.path>=0 && isfinite(y.energy+y.time+y.path+y.deposit+norm(y.pos)+norm(y.dir)))) y.fail = 1;
}

#ifndef G5_CHECK_HOST
// Each input owns two secondary slots. There is no compaction or shower queue.
__global__ void charged(Tables tab, const Placement* places, const Input* inputs, int n,
                        unsigned partition, Result* results) {
  int i = blockIdx.x*blockDim.x + threadIdx.x;
  if (i>=n) return;
  const auto& s = inputs[i];
  auto& y = results[i];
  g5c::Rng random{0x5a17u,partition,0,unsigned(i),4,{},0};
  G4HepEmRandomEngine engine(&random);
  advanceCharged(tab,places[s.volume],s,y,engine);
  y.draws = random.draws;
}
#endif
}
