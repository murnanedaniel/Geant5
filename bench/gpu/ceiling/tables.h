// Host-side tables of the GPU step ceiling: approximate stopping powers, ranges and cross sections for the eight
// calorimeter materials of ODD (OpenDataDetectorMaterials.xml), and the four slab stacks (CalorimeterECal.xml,
// CalorimeterHCal.xml, OpenDataDetectorEnvelopes.xml). These set the workload (steps per shower, secondaries per step);
// they are compared with the step record, not with Geant4 tables.
#pragma once
#include "physics.cuh"
#include <vector>
#include <cstring>

namespace g5c {

struct MatSpec { const char* name; double rho, za, z, a, x0mm, ieV; int sensitive, absorber; };
// effective Z and A of mixtures from their main elements; X0 from the PDG values of the main components
static const MatSpec kMats[kMat] = {
    {"TungstenDens24", 17.8, 0.403, 72.0, 179.0, 3.9, 700.0, 0, 1},
    {"G10", 1.7, 0.500, 10.0, 20.0, 194.0, 120.0, 0, 0},
    {"GroundOrHVMix", 5.19, 0.465, 25.0, 54.0, 29.0, 280.0, 0, 0},
    {"Silicon", 2.33, 0.498, 14.0, 28.1, 93.7, 173.0, 1, 0},
    {"Air", 0.0012, 0.499, 7.3, 14.6, 304000.0, 85.7, 0, 0},
    {"siPCBMix", 5.05, 0.470, 22.0, 47.0, 32.0, 250.0, 0, 0},
    {"Steel235", 7.85, 0.466, 26.0, 55.8, 17.6, 286.0, 0, 1},
    {"Polystyrene", 1.032, 0.538, 3.5, 6.5, 413.0, 68.7, 1, 0}};

inline double binE(int i) { return std::exp(kLogEmin + i * kDl); }

// restricted collision stopping power of e- (q=0) or e+ (q=1), MeV/mm, Berger-Seltzer form with cut tc
inline double dedxColl(const MatSpec& m, int q, double t, double tc) {
  const double tau = t / kMe, g = tau + 1, b2 = tau * (tau + 2) / (g * g);
  const double ie = m.ieV * 1e-6 / kMe, d = std::fmin(tc / kMe, q ? tau : 0.5 * tau);
  double f;
  if (!q) f = -1 - b2 + std::log((tau - d) * d) + tau / (tau - d) + (0.5 * d * d + (2 * tau + 1) * std::log(1 - d / tau)) / (g * g);
  else { const double y = 1 / (1 + g), d2 = d * d; f = std::log(tau * d) - b2 / tau * (tau + 2 * d - y * 1.5 * d2 - y * y * (d * d2 - d2 * d2 / 4)); }
  const double v = 0.1535 * m.rho * m.za / b2 * (std::log(2 * (tau + 2) / (ie * ie)) + f) / 10.0;
  return std::fmax(v, 1e-6 * m.rho);
}
inline double kn(double e) {  // Klein-Nishina per electron, mm^2
  const double k = e / kMe, re2 = 7.94e-24;  // r_e^2 in mm^2
  return 2 * M_PI * re2 * ((1 + k) / (k * k) * (2 * (1 + k) / (1 + 2 * k) - std::log(1 + 2 * k) / k) + std::log(1 + 2 * k) / (2 * k) - (1 + 3 * k) / ((1 + 2 * k) * (1 + 2 * k)));
}

inline void buildTables(Tables& tb) {
  std::memset(&tb, 0, sizeof(tb));
  for (int mi = 0; mi < kMat; ++mi) {
    const MatSpec& m = kMats[mi];
    const double nel = m.rho * 6.022e23 * m.za / 1000.0;  // electrons per mm^3
    tb.x0[mi] = m.x0mm; tb.zeff[mi] = m.z; tb.ebind[mi] = std::fmin(1.27e-5 * m.z * m.z, 0.08);
    tb.sensitive[mi] = m.sensitive; tb.absorber[mi] = m.absorber;
    // photon cross sections before the cuts: they set the gamma cut
    for (int i = 0; i < kBins; ++i) {
      const double e = binE(i), sk = nel * kn(e);
      const double ex = 0.00084 * std::pow(m.z, 1.5);
      tb.xs_g[kCompt][mi][i] = sk;
      tb.xs_g[kPhot][mi][i] = sk * std::pow(ex / e, 3.0) * (e > tb.ebind[mi] ? 1.0 : 0.15);
      tb.xs_g[kConv][mi][i] = e > 2 * kMe ? 7.0 / (9.0 * m.x0mm) * std::pow(1 - 2 * kMe / e, 2.0) * (1 - 0.35 * std::exp(-e / 20.0)) : 0;
      tb.xs_g[kRayl][mi][i] = 0.08 * sk * (m.z / 30.0) * std::fmin(1.0, 0.05 / e);
    }
    // production cuts of a 0.7 mm range cut, floored at 990 eV as Geant4
    auto gtot = [&](double e) { double s = 0; for (int p = 0; p < 4; ++p) { const double l = (std::log(e) - kLogEmin) / kDl; const int i = std::min(kBins - 2, std::max(0, int(l))); const double f = l - i; s += tb.xs_g[p][mi][i] + (tb.xs_g[p][mi][i + 1] - tb.xs_g[p][mi][i]) * f; } return s; };
    double cg = 990e-6; while (cg < 10.0 && 5.0 / gtot(cg) < 0.7) cg *= 1.02;
    tb.cut_g[mi] = cg;
    // e- range with a provisional cut of 1 GeV (no delta rays), to find the electron cut
    double ce = 990e-6;
    { double r = 0, e = 1e-3; while (e < 10.0) { const double de = e * 0.01; r += de / dedxColl(m, 0, e, 1e3); e += de; if (r > 0.7) break; } ce = std::fmax(990e-6, e); }
    tb.cut_e[mi] = ce;
    for (int q = 0; q < 2; ++q) {
      double r = 0, eprev = 0;
      for (int i = 0; i < kBins; ++i) {
        const double e = binE(i);
        const double brem = e > 1.0 ? e / m.x0mm * std::fmin(1.0, std::log(e / 1.0 + 1) / std::log(e / cg + 1)) * std::fmin(1.0, cg / e * 3) : 0;
        tb.dedx[q][mi][i] = dedxColl(m, q, e, ce) + brem;
        // range by integration in log E
        if (i == 0) r = e / tb.dedx[q][mi][0] * 0.5;
        else { const int n = 16; const double l0 = std::log(eprev), l1 = std::log(e); for (int k = 0; k < n; ++k) { const double ee = std::exp(l0 + (k + 0.5) * (l1 - l0) / n); r += ee * (l1 - l0) / n / (dedxColl(m, q, ee, ce) + (ee > 1.0 ? ee / m.x0mm * 0.5 : 0)); } }
        tb.range[q][mi][i] = r; eprev = e;
        const double p = std::sqrt(e * (e + 2 * kMe)), beta = p / (e + kMe);
        tb.lam1[q][mi][i] = std::fmax(2.0 * m.x0mm * (p * beta / 21.2) * (p * beta / 21.2), 1e-7);  // theta0^2 = (21.2/p beta)^2 s/X0 = 2 s/lam1
        const double tmax = q ? e : 0.5 * e;
        tb.xs_e[q][kIoni][mi][i] = tmax > ce ? 2 * M_PI * 7.94e-24 * kMe * nel / (beta * beta) * (1 / ce - 1 / tmax) : 0;
        tb.xs_e[q][kBrem][mi][i] = e > cg ? 4.0 / (3.0 * m.x0mm) * std::log(e / cg) * std::fmin(1.0, e / 1.0) : 0;
        const double g = e / kMe + 1;
        tb.xs_e[q][kAnnih][mi][i] = q ? M_PI * 7.94e-24 * nel / (g + 1) * ((g * g + 4 * g + 1) / (g * g - 1) * std::log(g + std::sqrt(g * g - 1)) - (g + 3) / std::sqrt(g * g - 1)) : 0;
      }
      // inverse range: energy on a log grid of range
      const double lr0 = std::log(tb.range[q][mi][0]), lr1 = std::log(tb.range[q][mi][kBins - 1]);
      tb.lrange_min[q][mi] = lr0; tb.lrange_dl[q][mi] = (lr1 - lr0) / (kBins - 1);
      int j = 0;
      for (int i = 0; i < kBins; ++i) {
        const double rr = std::exp(lr0 + i * tb.lrange_dl[q][mi]);
        while (j < kBins - 2 && tb.range[q][mi][j + 1] < rr) ++j;
        const double f = (rr - tb.range[q][mi][j]) / (tb.range[q][mi][j + 1] - tb.range[q][mi][j]);
        tb.inv_e[q][mi][i] = std::exp(std::log(binE(j)) + std::fmin(std::fmax(f, 0.0), 1.0) * kDl);
      }
    }
  }
}

inline int matIndex(const char* n) { for (int i = 0; i < kMat; ++i) if (!std::strcmp(kMats[i].name, n)) return i; return -1; }

inline void buildGeo(Geo& g) {
  std::memset(&g, 0, sizeof(g));
  g.nsides = 16;
  const double ecalT[8] = {1.9, 0.15, 0.10, 0.50, 0.10, 1.30, 0.25, 0.75};
  const char* ecalM[8] = {"TungstenDens24", "G10", "GroundOrHVMix", "Silicon", "Air", "siPCBMix", "Air", "G10"};
  const double hcalT[4] = {30.0, 16.0, 3.0, 2.0};
  const char* hcalM[4] = {"Steel235", "siPCBMix", "Polystyrene", "Air"};
  for (int k = 0; k < kDets; ++k) {
    Det& d = g.d[k];
    const bool ecal = k < 2;
    d.barrel = (k == 0 || k == 2);
    d.nlayers = ecal ? 48 : 36; d.nslices = ecal ? 8 : 4; d.cell = ecal ? 5.1 : 30.0;
    double c = 0;
    for (int s = 0; s < d.nslices; ++s) { d.cum[s] = c; c += ecal ? ecalT[s] : hcalT[s]; d.mat[s] = matIndex(ecal ? ecalM[s] : hcalM[s]); if (kMats[d.mat[s]].sensitive) d.sens = s; }
    d.cum[d.nslices] = c; d.layerT = c;
    if (k == 0) { d.start = 1250; d.half = 3050; }
    if (k == 1) { d.start = 3200; d.rin = 315; d.rout = 1500; }
    if (k == 2) { d.start = 1600; d.half = 3450; }
    if (k == 3) { d.start = 3600; d.rin = 355; d.rout = 3436; }
  }
}

}  // namespace g5c
