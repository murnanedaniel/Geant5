#pragma once
#include "flight.cuh"

namespace odd {
__device__ inline int bucket(const Particle& p,const Geometry& g) {
  // The exponent token affects order only. No energies are changed.
  unsigned e=unsigned(__double2hiint(p.kineticMeV))>>20;
  e=e>1046 ? 47 : e<1000 ? 0 : e-999;
  return g.nodes[p.placement].couple+(int(p.boundary)<<5)+(int(p.id.pdg<0)<<6)
         +(int(e)<<7)+(int(p.kineticMeV>=100)<<13);
}
template<int Band>
#if defined(G5_SPLIT_SAMPLER) || defined(G5_BREM_REPLAY)
__device__ __noinline__
#else
G5_SAMPLER
#endif
Outcome transportCharge(Tables& db,const Particle& p,int check=0,int* failed=nullptr,bool planes=false,const Crossing* saved=nullptr) {
  g5c::Rng stream{unsigned(p.id.event),unsigned(p.id.track),unsigned(p.nextRandomBlock),unsigned(p.step)^unsigned(p.id.track>>32),4,{},0};
  G4HepEmRandomEngine engine(&stream);
#ifdef G5_REGROUP
#ifdef G5_STAGE
  ChargedNavigator nav{db.nav,check,failed,planes,saved};
#else
  ChargedNavigator nav{db.nav,check,failed};
#endif
  Outcome result=stepWith<Band>(db.model,p,engine,nav);
#else
  Outcome result=stepWith<Band>(db.model,p,engine,db.nav);
#endif
  result.draws=stream.draws;
  result.next.nextRandomBlock=stream.c0;
  return result;
}
}
