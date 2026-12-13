#pragma once
#include "packet.hh"
namespace odd {
struct Trace {
  int steps,children;
  Packet* step;
  Birth* birth;
};
constexpr int maxRecords=1<<24;
}
