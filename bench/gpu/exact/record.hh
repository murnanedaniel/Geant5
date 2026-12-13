#pragma once

namespace exact {
inline constexpr double electronMassMeV = 0.51099891; // checked against the exported G4 pair threshold
struct Vec { double x, y, z; };
// A physical path in the placement tree, expressed in the local frame of the leaf.
// The half widths in x and y are linear in local z for boxes and trapezoids.
struct Placement {
  int id[16], copy[16], depth, couple, plate, shape;
  Vec origin, axis[3], half;
  double sx, sy;
};
struct Input {
  int event, track, step, pdg, volume, neighbor, boundary, rest;
  Vec pos, dir;
  double time, energy, safety, previous, distance, isotropic, bz;
  // ionisation, bremsstrahlung, annihilation, nuclear, Coulomb
  double left[5], mfp[5];
  double initial, factor, minimum;
  int first, status;
};
struct Reference {
  int event, track, step, status;
  double geometric, physical;
};
struct Walk {
  int event, track, step, from, to, reason;
  Vec start, dir, end;
  double time, energy, finalTime;
  unsigned long draws;
};
// Log energy grid from 10 MeV to 100 TeV for Wentzel scattering.
constexpr int grid = 701;
struct Element {
  double z, densityFactor, screen, form, electron, bound, mott[5], mass;
};
struct Wentzel {
  int couple, sign, index, elements;
  double split, mfp, radlen, spin;
};
}
