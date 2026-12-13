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
constexpr int maxRecords=1<<24;
}
