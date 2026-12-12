#pragma once
#include "geometry.hh"

namespace shower {
// Identifiers are local to an event. The creator and parent fields
// distinguish a new daughter from an existing particle crossing a region.
struct Identity {
  std::uint64_t event, track, parent, root;
  int pdg, creator;
};
struct Step {
  Identity particle;
  std::uint64_t number;
  Vec start, end;
  double timeNs, depositMeV;
};
struct Contribution {
  Identity particle;
  std::uint64_t step, cell;
  int collection;
  float center[3], timeNs, depositGeV;
  Vec midpoint;
};
enum class Score { none, recorded, pastWindow, invalid };

SHOWER_HD inline Score score(const Node& v, const Step& step, Contribution& output) {
  const auto& grid = v.readout;
  if (grid.collection<0 || step.depositMeV==0) return Score::none;
  if (!(step.depositMeV>0 && grid.pitchX>0 && grid.pitchV>0)) return Score::invalid;
  // DD4hep uses the midpoint transformed by the pre-step touchable.
  Vec mid = translate(step.start,step.end,1);
  mid = {0.5*mid.x,0.5*mid.y,0.5*mid.z};
  Vec local = v.local.point(mid);
  double second = grid.axis==1 ? local.y : local.z;
  double x = floor((local.x+grid.pitchX/2)/grid.pitchX);
  double y = floor((second+grid.pitchV/2)/grid.pitchV);
  if (!(x>=-32768 && x<=32767 && y>=-32768 && y<=32767)) return Score::invalid;
  Vec center = v.local.world({x*grid.pitchX,grid.axis==1 ? y*grid.pitchV : 0,
                             grid.axis==2 ? y*grid.pitchV : 0});
  // Both ODD readouts have signed 16-bit coordinates in the upper word.
  auto a = std::uint64_t(std::uint16_t(int(x)));
  auto b = std::uint64_t(std::uint16_t(int(y)));
  auto cell = grid.volume | (a<<32) | (b<<48);
  output = {step.particle,step.number,cell,grid.collection,
            {float(center.x),float(center.y),float(center.z)},
            float(step.timeNs),float(step.depositMeV/1000.),mid};
  // Match the rounding and inclusive readout cut in G5ReadoutAction.
  Vec stored = {output.center[0],output.center[1],output.center[2]};
  double tau = double(output.timeNs) - sqrt(dot(stored,stored))/299.792458;
  return tau>25. ? Score::pastWindow : Score::recorded;
}

struct ContributionOrder {
  SHOWER_HD bool operator()(const Contribution& a, const Contribution& b) const {
    if (a.particle.event!=b.particle.event) return a.particle.event<b.particle.event;
    if (a.collection!=b.collection) return a.collection<b.collection;
    if (a.cell!=b.cell) return a.cell<b.cell;
    if (a.particle.track!=b.particle.track) return a.particle.track<b.particle.track;
    return a.step<b.step;
  }
};
struct Cell {
  std::uint64_t event, id;
  int collection;
  std::uint64_t first, count;
  float energyGeV;
};
// Called once per span in a sorted contribution array. Each individual time,
// owner and deposit remains available to the digitiser and truth writer.
SHOWER_HD inline Cell sumCell(const Contribution* rows,std::uint64_t first,std::uint64_t last) {
  const auto& start = rows[first];
  double sum = 0;
  for (auto k=first;k<last;++k) sum += rows[k].depositGeV;
  return {start.particle.event,start.cell,start.collection,first,last-first,float(sum)};
}
}
