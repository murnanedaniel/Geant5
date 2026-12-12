#ifndef G5_CHECK_HOST
#include <cuda_runtime.h>
#endif
#include "charged.cuh"

namespace shower {
// Execute one charged or photon step per incoming track. Replay after an
// ambiguous location starts from the saved state and the same RNG block.
__device__ void transportOne(Models& models,const Particle* tracks,int index,Outcome* results,
                           Contribution* contributions,Score* scores,double* errors) {

  const auto& input=tracks[index];
  scores[index]=Score::none;
  errors[index]=0;
  bool photon=input.id.pdg==22;
  bool validEnergy=input.atRest ? input.id.pdg==-11 && input.kineticMeV==0 : input.kineticMeV>0;
  if ((!photon && input.id.pdg!=11 && input.id.pdg!=-11) || input.id.event>0xffffffffull ||
      input.nextRandomBlock>0xffffffffull || !validEnergy) {
    Outcome failure{};
    failure.next=input;
    failure.transfer=Transfer::invalid;
    results[index]=failure;
    return;
  }
  g5c::Rng stream{unsigned(input.id.event),unsigned(input.id.track),
                  unsigned(input.nextRandomBlock),unsigned(input.id.track>>32),4,{},0};
  G4HepEmRandomEngine random(&stream);
  auto outcome=photon ? advancePhoton(models,input,random) : electronStep(models,input,random);
  if (outcome.next.step!=input.step) {
    outcome.draws=stream.draws;
    auto x=outcome.next.position;
    outcome.late=outcome.next.timeNs-sqrt(dot(x,x))/exact::light>25.5;
    // Keep a late particle in the balance until the drain records the
    // energy removed by the window and closes any protected hit.
    if (stream.c0<input.nextRandomBlock) outcome.transfer=Transfer::invalid;
    outcome.next.nextRandomBlock=stream.c0;
    const auto& v=models.geometry.nodes[input.placement];
    Step step{input.id,outcome.next.step,input.position,outcome.next.position,
              outcome.next.timeNs,outcome.deposit};
    if (contributions) scores[index]=score(v,step,contributions[index]);
    if (scores[index]==Score::invalid) outcome.transfer=Transfer::invalid;
    auto b=balance(input,outcome);
    errors[index]=b.error();
    if (!isfinite(errors[index]) || !isfinite(outcome.next.timeNs) ||
        fabs(errors[index])>1.e-10*fmax(1.,b.incident))
      outcome.transfer=Transfer::invalid;
  }
  results[index]=outcome;
}
#ifndef G5_CHECK_HOST
__global__ void transportStep(Models models,const Particle* tracks,int size,Outcome* results,
                              Contribution* hits,Score* scores,double* errors) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if (i<size) transportOne(models,tracks,i,results,hits,scores,errors);
}
#endif
}
