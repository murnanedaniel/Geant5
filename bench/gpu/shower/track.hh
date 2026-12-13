#pragma once
#include "scoring.hh"
#include "loss.hh"

namespace shower {
// The root is the first EM track of the tree. An excursion through the host
// keeps both track and root, even if the CPU returns it on a later iteration.
struct Particle {
  Identity id;
  Vec position, direction, polarization;
  double timeNs, kineticMeV, weight;
  int placement;
#ifdef G5_WIRE
  int source;
#endif
#ifdef G5_INDEX
  // A negative value identifies the head slot, otherwise the last packet.
  int link;
#endif
  std::uint64_t step, nextRandomBlock;
  double depth[5];
  Bound cache[2];
  double rangeAtEntry, rangeFactor, minimum;
  bool boundary, firstScatter, atRest;
};
enum class Transfer {
  none, leave, locate, nuclear, muonPair, vacancy, nonEM, ambiguous, invalid
};
struct Return {
  Particle particle;
  Transfer reason;
  int atom, shell;
  double bindingMeV;
};
struct End {
  Identity id;
  Vec position;
  double timeNs, kineticMeV;
  std::uint64_t step;
  int status;
#ifdef G5_LINEAGE
  Vec direction,polarization;
#endif
};
struct Secondary {
  Vec direction, polarization;
  double energy;
  int pdg, creator;
};
struct Outcome {
  Particle next;
  Secondary children[2];
  int count;
  double deposit, dropped, restFromMatter, restToMatter;
  int process, draws;
  double path, geometric;
  bool walked;
  Transfer transfer;
  int atom, shell;
  double vacancyEnergy;
  bool terminated, late;
};
struct Balance {
  double incident, borrowed, outgoing, deposit, removed, returned;
  SHOWER_HD double error() const {
    return (incident+borrowed)-(outgoing+deposit+removed+returned);
  }
};
SHOWER_HD inline double rest(int pdg) {
  return pdg==11 || pdg==-11 ? exact::electronMassMeV : 0.;
}
SHOWER_HD inline Balance balance(const Particle& track, const Outcome& step) {
  Balance b{};
  b.incident=track.kineticMeV+rest(track.id.pdg);
  b.borrowed=step.restFromMatter;
  b.deposit=step.deposit;
  b.removed=step.dropped;
  b.returned=step.restToMatter;
  b.outgoing=step.vacancyEnergy;
  if (!step.terminated) b.outgoing+=step.next.kineticMeV+rest(track.id.pdg);
  for (int i=0;i<step.count;++i) b.outgoing+=step.children[i].energy+rest(step.children[i].pdg);
  return b;
}
}
