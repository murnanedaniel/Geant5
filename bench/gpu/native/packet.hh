#pragma once
#include "../shower/track.hh"
#ifdef G5_HIT_ROUTE
#include <cstddef>
#if !defined(G5_INDEX) || defined(G5_DUAL) || defined(G5_READBACK) || defined(G5_DELTA)
#error "cell routing requires the indexed single-bank layout"
#endif
#endif
namespace odd {
using namespace shower;
// A bank is transported to completion before any handler consumes these
// records. The Geant4 track number for a new child is assigned on the host.
struct Packet {
  std::uint64_t key,step,counter;
  Vec pre,end,dir;
  double time,energy,deposit,path,last;
  int before,after,process,offset,count,draws;
  int atom,shell;
#ifdef G5_INDEX
  int next;
#ifdef G5_BRANCH_TAGS
  std::uint32_t branch;
#endif
#ifdef G5_HIT_ROUTE
  std::uint32_t grid;
#endif
#ifdef G5_DUAL
  unsigned event;
#endif
#ifdef G5_READBACK
  int hit=-1;
#endif
#endif
  double binding;
  Transfer transfer;
  bool atRest,late,stopped,boundary;
};
#ifdef G5_HIT_ROUTE
static_assert(sizeof(Packet)==192 && offsetof(Packet,grid)==172 && offsetof(Packet,binding)==176);
#endif
struct Birth { Secondary child; std::uint64_t key; };
#ifdef G5_EMPTY
struct Reduction {
  // With G5_PASSIVE, omitted includes the second slot of each pair.
  // Only empty histories contribute to tracks, photons, charged or deposit.
  int saved,omitted,tracks,photons,planes,charged;
  double deposit;
#ifdef G5_DELTA
  int words;
#endif
};
#endif
struct Response {
  const Packet* steps;
  const Birth* births;
  int count,created,tracks,waves,hits,peak;
  std::uint64_t sent,received;
  double kernel,wall,maxError;
#ifdef G5_DELTA
  const std::uint64_t* journal;
  int words;
#endif
#ifdef G5_INDEX
#ifdef G5_EMPTY
  Reduction compact;
#endif
  const int* heads;
#ifdef G5_DUAL
  const int* birthHeads;
#endif
  int roots;
#ifdef G5_AUDIT
  int dropped;
  double removed,borrowed,restToMatter,residual;
  const int* population;
  std::uint64_t memory;
#ifdef G5_READBACK
  const Contribution* scored;
#endif
#endif
#endif
};
struct Native {
  int (*open)(const char* root,const char* activation);
  int (*run)(const Particle*,int,Response*);
  const char* (*error)();
};
}
extern "C" const odd::Native* g5_graph_api();
#ifdef G5_PASSIVE
#include "passive.hh"
#endif
#ifdef G5_DELTA
#include "delta.hh"
#endif
