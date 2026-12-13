#pragma once
#include "gamma.hh"
namespace shower {
// Reuse the upper bound in the integral method until a material change,
// a discrete trial, or an energy beyond the bound's interval.
struct Bound {
  double energy, rate;
  int couple;
};
struct LossRate {
  Vector lambda;
  int type;
  double fraction, scale, logUpper;
  double landmarks[5];  // ordered maxima and intervening minima

  SHOWER_HD double rate(const Knot* knots,double energy,bool logarithmic=true) const {
    // Above the last grid point the Geant4 log lookup has a distinct
    // endpoint convention. Record that endpoint via the public API.
    if (logarithmic && energy>=knots[lambda.first+lambda.length-1].energy) return logUpper;
    return fmax(0.,scale*lambda.evaluate(knots,energy));
  }
  SHOWER_HD double update(const Knot* knots,int couple,double energy,Bound& memory) const {
    if (memory.couple!=couple) memory={farAway,0,couple};
    int branches=type==3 ? 1 : type==4 ? 5 : 0;
    int interval=0;
    while (interval<branches && energy>landmarks[interval]) ++interval;
    if (interval%2==0 && (branches || type==1)) {
      if (energy*(1./fraction)<memory.energy) {
        memory.rate=rate(knots,energy);
        memory.energy=memory.rate>0 || interval>0 ? energy : 0;
      }
    } else if (branches) {
      bool invalid=interval<branches && memory.energy>=landmarks[interval];
      bool refresh=type==3 ? energy<memory.energy : energy<=memory.energy;
      if (invalid || refresh) {
        memory.energy=fmax(energy*fraction,landmarks[interval-1]);
        memory.rate=rate(knots,memory.energy,false);
      }
    } else memory.rate=rate(knots,energy);
    return memory.rate;
  }
};
struct LossMaterial { LossRate process[2][2]; };
struct LossHeader {
  unsigned long long magic;
  int materials, knots, placements;
  double mass;
};
constexpr unsigned long long lossMagic=0x47354c4f53530001ull;
struct PlateRange {
  Vector curve;
  double factor;
  SHOWER_HD double length(const Knot* knots,double energy) const {
    const auto& edge=knots[curve.first];
    if (energy<edge.energy) return factor*edge.value*sqrt(energy/edge.energy);
    return factor*curve.evaluate(knots,energy);
  }
};
struct RangeHeader {
  unsigned long long magic;
  int materials, knots;
};
constexpr unsigned long long rangeMagic=0x473552414e470001ull;
struct LossTables {
  const LossMaterial* materials;
  const Knot* knots;
  const double* maximumStep;
#ifdef G5_QUERIES
  bool clearance{};
  int* geometryErrors{};
#endif
#ifdef G5_PLATE_RANGE
  const PlateRange* ranges{};
  const Knot* rangeKnots{};
  SHOWER_HD double stacking(int couple,double energy) const {
    return ranges[couple].length(rangeKnots,energy);
  }
#endif
};
}
