#pragma once
#include "packet.hh"
namespace odd {
struct Trace {
  int steps,children;
  Packet* step;
  Birth* birth;
#ifdef G5_INDEX
  int* heads;
  int roots;
#endif
};
#ifdef G5_STREAM
constexpr int maxRecords=6<<20;
#else
constexpr int maxRecords=1<<24;
#endif
}
