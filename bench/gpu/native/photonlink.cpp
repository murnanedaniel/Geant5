// Compile the exact recorder in this one translation unit. Keep the
// original draw accounting and reservation bitmap for the whole event.
#if !defined(G5_HOST_TURNS) || !defined(G5_ALL_TURNS) || !defined(G5_LONG_PROBE) || !defined(G5_TURN_COUNT) || !defined(G5_PHOTON_LINK)
#error "This pilot requires the complete all-turn address space and engine checks"
#endif
#include "primary_draws.cpp"
#include "../shower/track.hh"
#include <cmath>

namespace shower {
// A negative return means ordinary transport. The two pilot arms each reserve one
// unused block before looking at any of its entries. Return the address
// only for the post-run check of the first reservation in each event.
int linkPhoton(const G4Track& t,int event,Particle& p,bool& apply) {
  const char* mode=std::getenv("G5_LINK_DEPTH");
  if (!mode || p.id.pdg!=22 || !t.GetParentID() || t.GetCurrentStepNumber() ||
      t.GetTrackStatus()!=fAlive || !commonturns::Plan::inCalo(t)) return -1;
  const auto x=t.GetPosition();
  if (x.perp2()<=1250.*1250. && std::abs(x.z())<=3200.) return -1;
  check(!std::strcmp(mode,"0") || !std::strcmp(mode,"1"));
  auto& s=channel();
  check(!s.write && s.children && !s.independent && !s.prior && s.event==event);
  check(t.GetDefinition()->GetPDGEncoding()==22 && t.GetParentID()>0 &&
        p.id.track==std::uint64_t(t.GetTrackID()) && p.step==0 && !p.nextRandomBlock &&
        !p.atRest && !p.boundary && p.placement>=0 && p.depth[0]==-1.);
  check(s.plan.begin(t,false) && s.plan.lane==commonturns::Plan::calorimeter);
  const int slot=s.plan.reserve(false);
  check(slot>=5*commonturns::Plan::unit && slot<commonturns::Plan::words &&
        slot%commonturns::Plan::span==0);
  // Count this explicit, non-engine turn separately in the event receipt.
  // Unused words in its block stay unavailable to later tracking turns.
  ++s.childTurns;
  ++s.childDraws;
  ++s.mapped;
  const double u=s.table.at(slot);
  check(u>0. && u<=1.);
  const double tau=-std::log(u);
  check(std::isfinite(tau) && tau>=0.);
  apply=mode[0]=='1';
  if (apply) p.depth[0]=tau;
  return slot;
}
}
