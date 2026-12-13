#pragma once
#include "packet.hh"
namespace odd {
constexpr int maxWaves=8192;
struct Trace {
#ifdef G5_AUDIT
  int* queue;
  bool allCallbacks;
#endif
#ifdef G5_PASSIVE
  int packedPairs;
#endif
  int steps,children;
#ifdef G5_DUAL
  unsigned firstEvent;
#ifdef G5_ASYNC_SERVICE
  unsigned lastEvent;
#endif
#endif
  Packet* step;
  Birth* birth;
#ifdef G5_INDEX
  int* heads;
  int roots;
#endif
};
#ifdef G5_AUDIT
constexpr int maxRecords=1<<25;
#elif defined(G5_BIG_STREAM)
constexpr int maxRecords=1<<24;
#elif defined(G5_STREAM)
constexpr int maxRecords=6<<20;
#else
constexpr int maxRecords=1<<24;
#endif
}
