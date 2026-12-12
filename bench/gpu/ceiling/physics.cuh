// Device physics of the GPU step ceiling (docs/benchmarks/gpu_step_ceiling.md). Not Geant4: the same pieces of work per
// step as Geant4 standard EM option 0 (table lookups, competing step limits, Urban-like multiple scattering and
// fluctuations, Moller/Bhabha, bremsstrahlung, annihilation, Klein-Nishina, photoelectric, Bethe-Heitler, Rayleigh), with
// tables calibrated on the step record. All in double precision, MeV, mm, ns. Both schedulers call these functions.
#pragma once
#include <cstdint>
#include <cmath>
#include <cstdio>

namespace g5c {

constexpr int kMat = 8, kBins = 84;          // materials of the calorimeters; 7 bins per decade from 1 keV to 1e9 MeV
constexpr double kLogEmin = -6.907755278982137, kDl = 0.3289407655919103;  // log(1e-3), log(10)/7
constexpr double kMe = 0.51099895, kTwoPi = 6.283185307179586, kC = 299.792458;  // MeV, mm/ns
constexpr double kLowE = 1e-3;              // e+- tracked down to 1 keV
constexpr double kLate = 25.5;              // ns of retarded time (decision 0011)

enum Proc { kIoni = 0, kBrem = 1, kAnnih = 2, kPhot = 0, kCompt = 1, kConv = 2, kRayl = 3 };
enum Limit { kByIoni = 0, kByBrem, kByAnnih, kByStepFn, kByMsc, kByUser, kByRange, kByGeom, kByPhot, kByCompt, kByConv,
             kByRayl, kByLate, kLimits };

struct Tables {
  // per material and bin; xs in 1/mm, dedx in MeV/mm, range in mm
  double dedx[2][kMat][kBins], range[2][kMat][kBins], xs_e[2][3][kMat][kBins], lam1[2][kMat][kBins];
  double xs_g[4][kMat][kBins];
  double inv_e[2][kMat][kBins];               // energy at range r, on the log grid of range lrange[]
  double lrange_min[2][kMat], lrange_dl[2][kMat];
  double x0[kMat], cut_e[kMat], cut_g[kMat], ebind[kMat], zeff[kMat];
  int sensitive[kMat], absorber[kMat];
};

struct Det {
  int barrel, nlayers, nslices;
  double start, layerT, cum[9], half, rin, rout, cell;  // barrel: start = rmin, half = half length in z; endcap: start = zmin
  int mat[8], sens;
};
constexpr int kDets = 4;
struct Geo { Det d[kDets]; int nsides; };

struct Track {
  double x[3], u[3], e, t;
  double nl[4];
  double safety, rinit;   // rinit: msc range at the start of the step in this volume (Urban UseSafety)
  int pdg, det, stave, layer, slice, root, nstep;
  unsigned key, ctr, nchild;   // nchild: secondaries made so far, part of the stream identity of each child
  int fresh;
};

// ------------------------------------------------------------------------------------------ random numbers
// Philox4x32-10, counter based: key = track key, counter = (ctr, root). Each block gives two doubles of 53 bits.
struct Rng {
  unsigned k0, k1, c0, c1, n;
  unsigned b[4];
  int draws;
  __device__ void block() {
    unsigned x0 = c0, x1 = c1, x2 = 0x9E3779B9u, x3 = 0, kk0 = k0, kk1 = k1;
#pragma unroll
    for (int r = 0; r < 10; ++r) {
      const unsigned long long p0 = 0xD2511F53ull * x0, p1 = 0xCD9E8D57ull * x2;
      const unsigned y0 = unsigned(p1 >> 32) ^ x1 ^ kk0, y1 = unsigned(p1), y2 = unsigned(p0 >> 32) ^ x3 ^ kk1, y3 = unsigned(p0);
      x0 = y0; x1 = y1; x2 = y2; x3 = y3; kk0 += 0x9E3779B9u; kk1 += 0xBB67AE85u;
    }
    b[0] = x0; b[1] = x1; b[2] = x2; b[3] = x3; ++c0; n = 0;
  }
  __device__ double u() {
    if (n >= 4) block();
    const unsigned long long hi = b[n] >> 5, lo = b[n + 1] >> 6;
    n += 2; ++draws;
    return ((hi << 26) + lo + 0.5) * (1.0 / 9007199254740992.0);
  }
  __device__ double gauss() {  // Box-Muller, one value per call as CLHEP's RandGaussQ uses one draw: two draws here
    const double r = sqrt(-2.0 * log(u()));
    return r * cospi(2.0 * u());
  }
  __device__ int poisson(double mean) {
    if (mean > 16.0) { const double v = mean + sqrt(mean) * gauss(); return v < 0 ? 0 : int(v + 0.5); }
    const double lim = exp(-mean); double p = u(); int k = 0;
    while (p > lim) { p *= u(); ++k; }
    return k;
  }
};
__device__ inline Rng rngFor(const Track& t) {
  Rng r; r.k0 = t.key; r.k1 = unsigned(t.root) * 2654435761u; r.c0 = t.ctr; r.c1 = 0x5bd1e995u; r.n = 4; r.draws = 0; return r;
}

// ------------------------------------------------------------------------------------------ tables
struct Lk { int i; double f; };
__device__ inline Lk lk(double le) {
  double p = (le - kLogEmin) * (1.0 / kDl);
  p = fmin(fmax(p, 0.0), kBins - 1.000001);
  const int i = int(p); return {i, p - i};
}
__device__ inline double at(const double* t, Lk k) { return t[k.i] + (t[k.i + 1] - t[k.i]) * k.f; }

// ------------------------------------------------------------------------------------------ geometry
// Barrel: stave s has normal n_s at phi_s = s * 2 pi / nsides. Depth u = x . n_s from the inner radius. Endcap: depth |z| - zmin.
__device__ inline double depth(const Geo& g, const Track& t, double* dd) {
  const Det& d = g.d[t.det];
  if (d.barrel) {
    double sn, cs; sincospi(2.0 * t.stave / g.nsides, &sn, &cs);
    *dd = t.u[0] * cs + t.u[1] * sn; return t.x[0] * cs + t.x[1] * sn - d.start;
  }
  const double s = t.x[2] > 0 ? 1.0 : -1.0; *dd = t.u[2] * s; return fabs(t.x[2]) - d.start;
}
__device__ inline double planeAt(const Det& d, int layer, int slice) { return layer * d.layerT + d.cum[slice]; }

// locate det, stave, layer and slice of a point; returns false outside the four stacks
__device__ inline bool locate(const Geo& g, Track& t) {
  const double r = sqrt(t.x[0] * t.x[0] + t.x[1] * t.x[1]), az = fabs(t.x[2]);
  for (int k = 0; k < kDets; ++k) {
    const Det& d = g.d[k];
    double w;
    if (d.barrel) {
      if (az > d.half) continue;
      double ph = atan2(t.x[1], t.x[0]); if (ph < 0) ph += kTwoPi;
      int s = int(floor(ph * g.nsides / kTwoPi + 0.5)) % g.nsides; t.stave = s;
      double sn, cs; sincospi(2.0 * s / g.nsides, &sn, &cs); w = t.x[0] * cs + t.x[1] * sn - d.start;
    } else {
      if (r < d.rin || r > d.rout) continue;
      w = az - d.start; t.stave = 0;
    }
    if (w < 0 || w >= d.nlayers * d.layerT) continue;
    t.det = k; t.layer = int(w / d.layerT); if (t.layer >= d.nlayers) t.layer = d.nlayers - 1;
    const double v = w - t.layer * d.layerT; int s = 0;
    while (s < d.nslices - 1 && v >= d.cum[s + 1]) ++s;
    t.slice = s; return true;
  }
  return false;
}

// distance along u to the next plane of the depth stack, or to a side of the stave; *side tells which
__device__ inline double distToBoundary(const Geo& g, const Track& t, int* side, double* safety) {
  const Det& d = g.d[t.det];
  double dd; const double w = depth(g, t, &dd);
  const double lo = planeAt(d, t.layer, t.slice), hi = t.slice + 1 < d.nslices ? planeAt(d, t.layer, t.slice + 1) : (t.layer + 1) * d.layerT;
  *safety = fmax(0.0, fmin(w - lo, hi - w));
  double dist = 1e300; *side = 0;
  if (dd > 1e-12) dist = (hi - w) / dd; else if (dd < -1e-12) dist = (lo - w) / dd;
  dist = fmax(dist, 0.0);
  if (d.barrel) {  // the two sides of the wedge of the stave, planes through the z axis
    const double half = 1.0 / g.nsides;
    for (int k = -1; k <= 1; k += 2) {
      double sn, cs; sincospi(2.0 * t.stave / g.nsides + k * half, &sn, &cs);
      const double mx = -sn * k, my = cs * k;               // outward normal of that side
      const double den = t.u[0] * mx + t.u[1] * my;
      if (den > 1e-12) { const double s = -(t.x[0] * mx + t.x[1] * my) / den; if (s >= 0 && s < dist) { dist = s; *side = k; } }
    }
    const double zz = t.u[2] > 0 ? (d.half - t.x[2]) / t.u[2] : t.u[2] < 0 ? (-d.half - t.x[2]) / t.u[2] : 1e300;
    if (zz < dist) { dist = fmax(zz, 0.0); *side = 2; }
  } else {
    const double a = t.u[0] * t.u[0] + t.u[1] * t.u[1];
    if (a > 1e-18) {  // the outer and the inner cylinder of the endcap
      const double b = t.x[0] * t.u[0] + t.x[1] * t.u[1], r2 = t.x[0] * t.x[0] + t.x[1] * t.x[1];
      const double c = r2 - d.rout * d.rout, s = (-b + sqrt(fmax(b * b - a * c, 0.0))) / a;
      if (s >= 0 && s < dist) { dist = s; *side = 2; }
      const double ci = r2 - d.rin * d.rin, disc = b * b - a * ci;
      if (b < 0 && disc > 0) { const double si = (-b - sqrt(disc)) / a; if (si >= 0 && si < dist) { dist = si; *side = 2; } }
    }
  }
  return dist;
}

// after moving onto a boundary: next slice or stave; returns false if the track left the stacks
// ddIn: the direction along the depth axis with which the track reached the plane (before any scattering at the end of the step)
__device__ inline bool cross(const Geo& g, Track& t, int side, double ddIn) {
  const Det& d = g.d[t.det];
  if (side == 0) {
    const double dd = ddIn;
    if (dd > 0) { if (++t.slice == d.nslices) { t.slice = 0; ++t.layer; } }
    else { if (--t.slice < 0) { t.slice = d.nslices - 1; --t.layer; } }
    if (t.layer >= 0 && t.layer < d.nlayers) return true;
    // leaving the stack: an ECal that is left outwards hands over to the HCal behind it
    if (dd > 0 && (t.det == 0 || t.det == 1)) {
      const Det& h = g.d[t.det + 2];
      double s, out;   // out: the outgoing direction along the depth axis, after the scattering at the end of the step
      if (h.barrel) {
        double sn, cs; sincospi(2.0 * t.stave / g.nsides, &sn, &cs);
        out = t.u[0] * cs + t.u[1] * sn; s = (h.start - (t.x[0] * cs + t.x[1] * sn)) / out;
      } else { out = t.x[2] * t.u[2] > 0 ? fabs(t.u[2]) : -fabs(t.u[2]); s = (h.start - fabs(t.x[2])) / out; }
      if (!(out > 1e-9) || !(s >= 0) || !isfinite(s)) {
        // scattered back (or grazing) on the outer plane: the track stays in the last slice of the ECal, moving inwards
        t.layer = d.nlayers - 1; t.slice = d.nslices - 1;
        return true;
      }
      for (int k = 0; k < 3; ++k) t.x[k] += (s + 1e-6) * t.u[k];
      t.t += s / kC;
      return locate(g, t);
    }
    return false;
  }
  if (side == 2) return false;
  for (int k = 0; k < 3; ++k) t.x[k] += 1e-7 * t.u[k];
  return locate(g, t);
}

// ------------------------------------------------------------------------------------------ helpers
__device__ inline void rotateUz(double* v, const double* n) {  // v given in the frame of n, as CLHEP rotateUz
  const double u1 = n[0], u2 = n[1], u3 = n[2], up = u1 * u1 + u2 * u2;
  if (up > 0) {
    const double s = sqrt(up), px = v[0], py = v[1], pz = v[2];
    v[0] = (u1 * u3 * px - u2 * py) / s + u1 * pz;
    v[1] = (u2 * u3 * px + u1 * py) / s + u2 * pz;
    v[2] = -s * px + u3 * pz;
  } else if (u3 < 0) { v[0] = -v[0]; v[2] = -v[2]; }
}
__device__ inline void dirFrom(double cth, double phi2pi, const double* n, double* out) {
  const double sth = sqrt(fmax(0.0, (1 - cth) * (1 + cth)));
  double sp, cp; sincospi(phi2pi, &sp, &cp);
  out[0] = sth * cp; out[1] = sth * sp; out[2] = cth; rotateUz(out, n);
}

struct Ctx {
  const Tables* tb; const Geo* geo;
  double* cells; unsigned cellMask;
  float4* ordered; unsigned long long* nOrdered; unsigned long long capOrdered;
  int4* truth; unsigned long long* nTruth; unsigned long long capTruth;
  unsigned long long* counts;   // per limit, plus totals (enum Count); in shared memory of the block
  int orderedMode;
};
enum Count { cStepsE = kLimits, cStepsG, cPlanes, cSecE, cSecG, cDropped, cLeft, cLate, cStopped, cDraws, cCapped, cSpills, cEdep, cEout, cCounts };  // cEdep, cEout in eV
constexpr int kMaxSteps = 20000;  // a track still alive after this many steps is counted (cCapped) and ended

__device__ inline void score(const Ctx& c, const Track& t, double edep) {
  if (edep > 0) atomicAdd(&c.counts[cEdep], (unsigned long long)(edep * 1e6 + 0.5));
  if (edep <= 0 || !c.tb->sensitive[c.geo->d[t.det].mat[t.slice]]) return;
  const Det& d = c.geo->d[t.det];
  const unsigned ix = unsigned(floor((t.x[0] + 4000.0) / d.cell)), iy = unsigned(floor((t.x[1] + 4000.0) / d.cell)),
                 iz = unsigned(floor((t.x[2] + 6000.0) / d.cell));
  unsigned h = (ix * 73856093u) ^ (iy * 19349663u) ^ (iz * 83492791u) ^ unsigned(t.det * 2654435761u) ^ unsigned(t.layer * 40503u);
  h &= c.cellMask;
  if (c.orderedMode) {
    const unsigned long long i = atomicAdd(c.nOrdered, 1ull);
    if (i < c.capOrdered) c.ordered[i] = make_float4(__uint_as_float(h), float(t.t), float(edep), __int_as_float(t.root));
  } else atomicAdd(&c.cells[h], edep);
}

__device__ inline void truthRecord(const Ctx& c, const Track& parent, int pdg, double e) {
  const unsigned long long i = atomicAdd(c.nTruth, 1ull);
  if (i < c.capTruth) c.truth[i] = make_int4(parent.root, int(parent.key), pdg, __float_as_int(float(e)));
}

// the drop of decision 0012: an electron below 0.3 MeV made in an absorber plate whose range is below the distance to the plate surface
__device__ inline bool dropped(const Ctx& c, const Track& s) {
  if (s.pdg != 11 || s.e >= 0.3) return false;
  const Det& d = c.geo->d[s.det]; const int m = d.mat[s.slice];
  if (!c.tb->absorber[m]) return false;
  double dd; const double w = depth(*c.geo, s, &dd);
  const double lo = planeAt(d, s.layer, s.slice), hi = s.slice + 1 < d.nslices ? planeAt(d, s.layer, s.slice + 1) : (s.layer + 1) * d.layerT;
  return at(c.tb->range[0][m], lk(log(s.e))) < fmin(w - lo, hi - w);
}

// Push: a functor of the scheduler that stores a new track
__device__ inline unsigned mix(unsigned a, unsigned b, unsigned c) {  // murmur3-style finaliser of three words
  unsigned h = a * 0xcc9e2d51u ^ (b + 0x9e3779b9u) * 0x1b873593u ^ (c + 0x85ebca6bu) * 0xc2b2ae35u;
  h ^= h >> 16; h *= 0x85ebca6bu; h ^= h >> 13; h *= 0xc2b2ae35u; h ^= h >> 16; return h;
}
template <class Push>
__device__ inline void secondary(const Ctx& c, Track& p, int pdg, double e, const double* dir, Push& push) {
  Track s = p;
  s.pdg = pdg; s.e = e; s.u[0] = dir[0]; s.u[1] = dir[1]; s.u[2] = dir[2];
  s.nl[0] = s.nl[1] = s.nl[2] = s.nl[3] = 0; s.fresh = 1; s.ctr = 0; s.nstep = 0; s.nchild = 0;
  s.key = mix(p.key, p.ctr, ++p.nchild);   // every child of a track has its own stream
  truthRecord(c, p, pdg, e);
  if (pdg == 22) atomicAdd(&c.counts[cSecG], 1ull); else atomicAdd(&c.counts[cSecE], 1ull);
  if (dropped(c, s)) { atomicAdd(&c.counts[cDropped], 1ull); score(c, s, e); return; }
  push(s);
}

// ------------------------------------------------------------------------------------------ e- and e+
template <class Push>
__device__ inline void stepCharged(const Ctx& c, Track& t, Push& push) {
  const Tables& tb = *c.tb; const Det& d = c.geo->d[t.det];
  const int q = t.pdg == -11 ? 1 : 0, m = d.mat[t.slice], np = q ? 3 : 2;
  Rng r = rngFor(t);
  const double le = log(t.e); const Lk k = lk(le);
  const double dedx = at(tb.dedx[q][m], k), range = at(tb.range[q][m], k), lam1 = at(tb.lam1[q][m], k);
  double xs[3];
  for (int p = 0; p < np; ++p) xs[p] = at(tb.xs_e[q][p][m], k);
  // discrete processes: residual interaction lengths
  double tPath = 1e300; int lim = kByRange;
  for (int p = 0; p < np; ++p) {
    if (t.nl[p] <= 0) t.nl[p] = -log(r.u());
    if (xs[p] > 0) { const double s = t.nl[p] / xs[p]; if (s < tPath) { tPath = s; lim = p; } }
  }
  // step function of ionisation: dRoverRange 0.2, finalRange 1 mm
  const double sf = range > 1.0 ? 0.2 * range + 0.8 * (2.0 - 1.0 / range) : range;
  if (sf < tPath) { tPath = sf; lim = kByStepFn; }
  // multiple scattering step limit, Urban UseSafety
  int side; double safety;
  const double geom = distToBoundary(*c.geo, t, &side, &safety);
  t.safety = safety;
  // Urban UseSafety: at the first step in a volume rinit = max(range, lambda1), with facrange 0.04 raised for lambda1 > 1 mm;
  // tlimit = max(facrange rinit, 0.6 safety); no limit while the range is below the safety
  if (t.fresh) t.rinit = fmax(range, lam1) * 0.04 * (lam1 > 1.0 ? 0.75 + 0.25 * lam1 : 1.0);
  if (range > safety) {
    const double tlimit = fmax(fmax(t.rinit, 0.6 * safety), 1e-5);
    if (tlimit < tPath) { tPath = tlimit; lim = kByMsc; }
  }
  if (tb.sensitive[m] && 5.0 < tPath) { tPath = 5.0; lim = kByUser; }
  if (range <= tPath) { tPath = range; lim = kByRange; }  // includes the step function below the final range
  // true to geometrical path
  double tau = tPath / lam1;
  double zPath = tau < 1e-6 ? tPath : lam1 * (1.0 - exp(-tau));
  if (geom < zPath) {
    zPath = geom; lim = kByGeom;
    tPath = zPath < 0.99 * lam1 ? -lam1 * log(1.0 - zPath / lam1) : zPath * 1.5;
    tau = tPath / lam1;
  }
  // energy loss with Urban-like fluctuations
  double eloss;
  if (lim == kByRange) eloss = t.e;
  else if (tPath < 0.01 * range) eloss = tPath * dedx;
  else {
    const double rr = fmax(range - tPath, 0.0);
    const double p = (log(fmax(rr, 1e-12)) - tb.lrange_min[q][m]) / tb.lrange_dl[q][m];
    const double pc = fmin(fmax(p, 0.0), kBins - 1.000001); const int i = int(pc);
    const double e1 = tb.inv_e[q][m][i] + (tb.inv_e[q][m][i + 1] - tb.inv_e[q][m][i]) * (pc - i);
    eloss = fmax(t.e - e1, 0.5 * tPath * dedx);  // the inverse table is coarse at its lower end
  }
  if (eloss > 1e-5 && lim != kByRange) {
    // Urban-like: 40% of the mean loss in excitations (Poisson number of fixed quanta) and 60% in ionisations (Poisson number
    // of 1/E^2 transfers between e0 and emax), each scaled by its own mean, so the mean loss is kept and the spread is sampled
    const double e0 = 1e-5, emax = fmax(fmin(0.1, t.e), 2 * e0);
    const double m1 = fmin(eloss * 0.4 / 2e-5, 64.0);
    const double l1 = r.poisson(m1) / m1;
    const double meanT = e0 * emax / (emax - e0) * log(emax / e0);   // mean transfer of the 1/E^2 law
    const double m3 = fmin(eloss * 0.6 / meanT, 40.0);
    const int p3 = r.poisson(m3);
    double sum3 = 0;
    if (p3 > 16) sum3 = p3 * meanT * (1.0 + 0.2 * r.gauss());
    else for (int i = 0; i < p3; ++i) sum3 += e0 / (1.0 - r.u() * (1.0 - e0 / emax));
    eloss = fmin(t.e, fmax(0.0, eloss * (0.4 * l1 + 0.6 * sum3 / (m3 * meanT))));
  }
  // move
  const double beta = sqrt(t.e * (t.e + 2 * kMe)) / (t.e + kMe);
  for (int i = 0; i < 3; ++i) t.x[i] += zPath * t.u[i];
  double ddIn; depth(*c.geo, t, &ddIn);   // the crossing below uses the direction of arrival, not the scattered one
  t.t += tPath / (beta * kC);
  t.e -= eloss;
  atomicAdd(&c.counts[lim], 1ull);
  atomicAdd(&c.counts[cStepsE], 1ull);
  // scattering angle (Urban-like): theta0 from the Highland form, two regimes, lateral displacement
  if (t.e > kLowE && tau > 1e-8) {
    double cth;
    if (tau >= 15.0) cth = -1.0 + 2.0 * r.u();
    else {
      const double y = log(tPath / tb.x0[m]), th0 = 13.6 / (beta * sqrt(t.e * (t.e + 2 * kMe))) * sqrt(tPath / tb.x0[m]) * (1.0 + 0.038 * y);
      const double xmean = exp(-tau * (1.0 + 0.1 * y * y * 0.01)), c1 = 1.0 - xmean;
      if (r.u() < 0.9 + 0.05 * exp(-tau)) {
        const double xs2 = th0 * th0, uu = r.u();
        cth = 1.0 - xs2 * (-log(fmax(uu, 1e-300))) * (1.0 + c1);
        if (cth < -1.0) cth = -1.0 + 2.0 * r.u();
      } else cth = -1.0 + 2.0 * pow(r.u(), 1.0 / (1.0 + c1 * 4.0));
    }
    double nd[3]; dirFrom(cth, 2.0 * r.u(), t.u, nd);
    if (lim != kByGeom && safety > 1e-4) {  // lateral displacement within the safety
      const double rm = fmin(0.73 * sqrt(fmax(0.0, 1.0 - cth * cth)) * zPath, 0.99 * safety);
      double sp, cp; sincospi(2.0 * r.u(), &sp, &cp);
      double v[3] = {rm * cp, rm * sp, 0.0}; rotateUz(v, t.u);
      for (int i = 0; i < 3; ++i) t.x[i] += v[i];
    }
    t.u[0] = nd[0]; t.u[1] = nd[1]; t.u[2] = nd[2];
  }
  for (int p = 0; p < np; ++p) t.nl[p] -= tPath * xs[p];
  score(c, t, eloss);
  t.fresh = 0;
  // discrete interaction
  if (lim == kIoni && t.e > (q ? 1.0 : 2.0) * tb.cut_e[m]) {   // Bhabha transfers up to e, Moller up to e/2
    t.nl[kIoni] = 0;
    const double tmin = tb.cut_e[m], tmax = q ? t.e : 0.5 * t.e, g = (t.e + kMe) / kMe;
    double eps, w;
    do {  // Moller or Bhabha, rejection
      const double u = r.u(); eps = tmin * tmax / (tmin * (1 - u) + tmax * u) / t.e;
      w = q ? 1.0 - eps * (1.0 - eps * (1.0 - eps)) * 0.5 : 1.0 + (g - 1) * (g - 1) / (g * g) * eps * eps - (2 * g - 1) / (g * g) * eps / (1 - eps) * (1 - eps);
    } while (r.u() * 1.0 > fmin(w, 1.0));
    const double te = eps * t.e, pe = sqrt(te * (te + 2 * kMe)), p0 = sqrt(t.e * (t.e + 2 * kMe));
    const double cd = fmin(1.0, te * (t.e + 2 * kMe) / (pe * p0));
    double nd[3]; dirFrom(cd, 2.0 * r.u(), t.u, nd);
    double pnew[3];
    for (int i = 0; i < 3; ++i) pnew[i] = p0 * t.u[i] - pe * nd[i];
    const double pn = sqrt(pnew[0] * pnew[0] + pnew[1] * pnew[1] + pnew[2] * pnew[2]);
    t.e -= te;
    for (int i = 0; i < 3; ++i) t.u[i] = pnew[i] / pn;
    secondary(c, t, 11, te, nd, push);
  } else if (lim == kBrem && t.e > tb.cut_g[m]) {
    t.nl[kBrem] = 0;
    const double lr = log(t.e / tb.cut_g[m]);
    double kk;
    do { kk = tb.cut_g[m] * exp(r.u() * lr); } while (r.u() > 1.0 - 0.75 * (kk / t.e) * (1.0 - kk / t.e) * (1.0 + 0.1 * log(kk + 1.0)));
    const double uu = -log(r.u() * r.u() + 1e-300) * (r.u() < 0.25 ? 1.6 : 0.53), th = uu * kMe / (t.e + kMe);
    double nd[3]; dirFrom(cos(fmin(th, 3.14159)), 2.0 * r.u(), t.u, nd);
    t.e -= kk;
    secondary(c, t, 22, kk, nd, push);
  } else if (q && lim == kAnnih) {  // annihilation in flight: two photons
    const double tot = t.e + 2 * kMe, emin = kMe * kMe / (tot + sqrt(t.e * (t.e + 2 * kMe)));
    double eps; do { eps = emin / tot * exp(r.u() * log(tot / emin)); } while (r.u() > 1.0 - eps + 2 * eps * kMe / tot - kMe * kMe / (eps * tot * tot));
    double d1[3], d2[3]; dirFrom(1.0 - 2.0 * r.u() * 0.01, 2.0 * r.u(), t.u, d1); dirFrom(-d1[2] * 0.0 + 0.9, 2.0 * r.u(), t.u, d2);
    secondary(c, t, 22, eps * tot, d1, push); secondary(c, t, 22, (1 - eps) * tot, d2, push);
    t.e = 0; t.nstep = -1;  // annihilated in flight
  }
  bool gone = t.nstep < 0;
  if (!gone && lim == kByGeom) {
    if (!cross(*c.geo, t, side, ddIn)) { atomicAdd(&c.counts[cLeft], 1ull); gone = true; }
    else t.fresh = 1;
  }
  const double ret = t.t - sqrt(t.x[0] * t.x[0] + t.x[1] * t.x[1] + t.x[2] * t.x[2]) / kC;
  if (!gone && ret > kLate) { atomicAdd(&c.counts[cLate], 1ull); gone = true; }
  if (!gone && ++t.nstep > kMaxSteps) {
    atomicAdd(&c.counts[cCapped], 1ull); gone = true;
#ifdef G5_DEBUG_CAP
    printf("capped e%d E %.4g det %d stave %d layer %d slice %d x %.3f %.3f %.3f u %.3f %.3f %.3f lim %d tPath %.3g zPath %.3g geom %.3g range %.3g\n", t.pdg, t.e, t.det, t.stave, t.layer, t.slice, t.x[0], t.x[1], t.x[2], t.u[0], t.u[1], t.u[2], lim, tPath, zPath, geom, range);
#endif
  }
  if (gone) { if (t.nstep >= 0) atomicAdd(&c.counts[cEout], (unsigned long long)(t.e * 1e6 + 0.5)); t.e = 0; }
  else if (t.e <= kLowE) {  // stops: deposits the rest; a positron annihilates at rest
    if (t.e > 0) score(c, t, t.e);
    if (q) {
      double d1[3]; dirFrom(1.0 - 2.0 * r.u(), 2.0 * r.u(), t.u, d1);
      double d2[3] = {-d1[0], -d1[1], -d1[2]};
      secondary(c, t, 22, kMe, d1, push); secondary(c, t, 22, kMe, d2, push);
    }
    atomicAdd(&c.counts[cStopped], 1ull);
    t.e = 0;
  }
  atomicAdd(&c.counts[cDraws], (unsigned long long)r.draws);
  t.ctr = r.c0;
}

// ------------------------------------------------------------------------------------------ photons
// one step: in the ECal the walk crosses planes without a step (as the slab walk of the official build); in the HCal every plane ends a step
template <class Push>
__device__ inline void stepPhoton(const Ctx& c, Track& t, Push& push) {
  const Tables& tb = *c.tb;
  Rng r = rngFor(t);
  const double le = log(t.e); const Lk k = lk(le);
  for (int p = 0; p < 4; ++p) if (t.nl[p] <= 0) t.nl[p] = -log(r.u());
  int lim = -1, planes = 0;
  while (true) {
    const Det& d = c.geo->d[t.det]; const int m = d.mat[t.slice];
    double xs[4], best = 1e300; int bp = -1;
    for (int p = 0; p < 4; ++p) {
      xs[p] = at(tb.xs_g[p][m], k);
      if (p == kConv && t.e <= 2 * kMe) xs[p] = 0;   // the interpolation is positive just below the threshold
      if (xs[p] > 0) { const double s = t.nl[p] / xs[p]; if (s < best) { best = s; bp = p; } }
    }
    int side; double safety; const double geom = distToBoundary(*c.geo, t, &side, &safety);
    const double s = fmin(best, geom);
    for (int i = 0; i < 3; ++i) t.x[i] += s * t.u[i];
    t.t += s / kC;
    for (int p = 0; p < 4; ++p) t.nl[p] -= s * xs[p];
    if (best <= geom) { lim = kByPhot + bp; break; }
    const bool walk = t.det == 0 || t.det == 1;
    double ddIn; depth(*c.geo, t, &ddIn);
    if (!cross(*c.geo, t, side, ddIn)) { atomicAdd(&c.counts[cLeft], 1ull); atomicAdd(&c.counts[cEout], (unsigned long long)(t.e * 1e6 + 0.5)); t.e = 0; lim = kByGeom; break; }
    const double ret = t.t - sqrt(t.x[0] * t.x[0] + t.x[1] * t.x[1] + t.x[2] * t.x[2]) / kC;
    if (ret > kLate) { atomicAdd(&c.counts[cLate], 1ull); atomicAdd(&c.counts[cEout], (unsigned long long)(t.e * 1e6 + 0.5)); t.e = 0; lim = kByLate; break; }
    if (!walk || side != 0) { lim = kByGeom; break; }
    ++planes;
  }
  if (t.e > 0 && ++t.nstep > kMaxSteps) { atomicAdd(&c.counts[cCapped], 1ull); atomicAdd(&c.counts[cEout], (unsigned long long)(t.e * 1e6 + 0.5)); t.e = 0; lim = kByLate; }
  atomicAdd(&c.counts[cPlanes], (unsigned long long)planes);
  atomicAdd(&c.counts[cStepsG], 1ull);
  atomicAdd(&c.counts[lim], 1ull);
  if (t.e > 0 && lim >= kByPhot && lim <= kByRayl) {
    const int m = c.geo->d[t.det].mat[t.slice];
    const double e = t.e;
    t.nl[lim - kByPhot] = 0;
    if (lim == kByCompt) {  // Klein-Nishina, rejection as G4KleinNishinaCompton
      const double e0m = e / kMe, eps0 = 1.0 / (1.0 + 2.0 * e0m), eps0sq = eps0 * eps0, a1 = -log(eps0), a2 = a1 + 0.5 * (1.0 - eps0sq);
      double eps, epssq, onecost, sint2, g;
      do {
        if (a1 > a2 * r.u()) { eps = exp(-a1 * r.u()); epssq = eps * eps; }
        else { epssq = eps0sq + (1.0 - eps0sq) * r.u(); eps = sqrt(epssq); }
        onecost = (1.0 - eps) / (eps * e0m); sint2 = onecost * (2.0 - onecost); g = 1.0 - eps * sint2 / (1.0 + epssq);
      } while (g < r.u());
      const double cth = 1.0 - onecost; double nd[3]; dirFrom(cth, 2.0 * r.u(), t.u, nd);
      const double e1 = eps * e, te = e - e1;
      double pe[3]; for (int i = 0; i < 3; ++i) pe[i] = e * t.u[i] - e1 * nd[i];
      const double pn = sqrt(pe[0] * pe[0] + pe[1] * pe[1] + pe[2] * pe[2]);
      for (int i = 0; i < 3; ++i) pe[i] /= pn;
      t.e = e1; t.u[0] = nd[0]; t.u[1] = nd[1]; t.u[2] = nd[2];
      if (te > 1e-4) secondary(c, t, 11, te, pe, push); else score(c, t, te);   // Compton electrons above 100 eV, no cut
      if (t.e < 1e-4) { score(c, t, t.e); t.e = 0; }
    } else if (lim == kByPhot) {  // photoelectron with a Sauter-Gavrila angle
      const double te = fmax(e - tb.ebind[m], 0.0), g = 1.0 + te / kMe, beta = sqrt(1.0 - 1.0 / (g * g));
      double cth;
      do { const double u = r.u(); cth = (2 * u + beta - 1) / (2 * u * beta - beta + 1); } while (r.u() > (1 - cth * cth) * 0.5 + 0.5);
      double nd[3]; dirFrom(cth, 2.0 * r.u(), t.u, nd);
      score(c, t, e - te);
      if (te > 0) secondary(c, t, 11, te, nd, push);
      t.e = 0;
    } else if (lim == kByConv) {  // Bethe-Heitler with screening, rejection
      const double eps0 = kMe / e, z3 = cbrt(tb.zeff[m]), fz = 8.0 * log(z3);
      double eps;
      do {
        const double u = r.u(); eps = eps0 + (0.5 - eps0) * (u < 0.5 ? r.u() : 1.0 - pow(r.u(), 1.0 / 3.0));
        const double scr = 136.0 * eps0 / (z3 * eps * (1.0 - eps));
        const double f = fmax(0.2, (42.24 - 8.368 * log(scr + 0.952) - fz) / (42.24 - fz));  // floor keeps the loop short near threshold
        if (r.u() < f) break;
      } while (true);
      const double ee = fmax(eps * e - kMe, 0.0), ep = fmax((1 - eps) * e - kMe, 0.0);
      double d1[3], d2[3];
      const double th1 = -log(r.u() * r.u() + 1e-300) * kMe / fmax(ee + kMe, kMe), th2 = -log(r.u() * r.u() + 1e-300) * kMe / fmax(ep + kMe, kMe);
      const double ph = 2.0 * r.u();
      dirFrom(cos(fmin(th1, 3.14)), ph, t.u, d1); dirFrom(cos(fmin(th2, 3.14)), ph + 1.0, t.u, d2);
      if (ee > kLowE) secondary(c, t, 11, ee, d1, push); else score(c, t, ee);
      if (ep > kLowE) secondary(c, t, -11, ep, d2, push);
      else {  // a positron made at rest annihilates there
        score(c, t, ep);
        double a1[3], a2[3]; dirFrom(1.0 - 2.0 * r.u(), 2.0 * r.u(), t.u, a1); a2[0] = -a1[0]; a2[1] = -a1[1]; a2[2] = -a1[2];
        secondary(c, t, 22, kMe, a1, push); secondary(c, t, 22, kMe, a2, push);
      }
      t.e = 0;
    } else {  // Rayleigh: form-factor-like rejection
      double cth;
      const double a = 1e4 * e * e;   // 1 - cos from a form-factor-like 1/(1 + a (1 - cos)) law, then the dipole factor
      do { cth = 1.0 - fmin(2.0, expm1(r.u() * log1p(2.0 * a)) / a); } while (r.u() > 0.5 * (1.0 + cth * cth));
      double nd[3]; dirFrom(cth, 2.0 * r.u(), t.u, nd); t.u[0] = nd[0]; t.u[1] = nd[1]; t.u[2] = nd[2];
    }
  }
  atomicAdd(&c.counts[cDraws], (unsigned long long)r.draws);
  t.ctr = r.c0;
}

}  // namespace g5c
