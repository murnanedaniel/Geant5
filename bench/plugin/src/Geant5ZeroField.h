// Field integration where the field is exactly zero, with the very same bits as Geant4 11.3.2 (docs/benchmarks/zero_field_steps.md).
// Shared by the driver (Geant5ZeroFieldDriver.cpp) and the study (Geant5ZeroFieldStudy.cpp).
//
// The shortened code holds where no field evaluation of the stock code can see a field: every evaluation point lies within
// the trial step of the start point, so it is enough that the start point is further than that from the field cylinder, or
// that it lies outside and the direction does not lead closer to it. Everything it does not cover is left to the stock driver.
#pragma once
#ifdef __FMA__
#error "Geant5ZeroField.h repeats the operations of Geant4 one by one; build it without fused multiply-add"
#endif

#include <DD4hep/DD4hepUnits.h>
#include <DD4hep/Detector.h>
#include <DD4hep/FieldTypes.h>
#include <DD4hep/Fields.h>

#include <G4ChordFinder.hh>
#include <G4FieldTrack.hh>
#include <G4IntegrationDriver.hh>
#include <G4MagIntegratorStepper.hh>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <typeinfo>

namespace {
  using Stock = G4IntegrationDriver<G4MagIntegratorStepper>;
  enum Why { kDone, kInRegion, kMayEnter, kZeroComponent, kTinyStep, kChord, kInitial, kRange, kNWhy };
  const char* const whyName[kNWhy] = {"shortened", "start_in_field_region", "step_may_enter_region", "zero_momentum_component", "tiny_step", "chord", "initial_step_given", "out_of_range"};

  struct Region { double r = 0, z = 0; } g_region;  // mm; the field is exactly zero for rho >= r or |z| >= z
  constexpr double kMargin = 1e-3;                  // mm; far above the rounding of positions and distances

  // Bounds for which the two statements above hold with rounding: below 1e6 mm a position or a step is rounded by less than 1e-9 mm,
  // far less than the margin, and with these momenta no square, inverse or force coefficient overflows or vanishes.
  constexpr double kMaxLength = 1e6, kMinP2 = 1e-30, kMaxP2 = 1e30;  // mm, MeV^2
  inline bool inRange(const G4ThreeVector& x, double p2, double h) {
    return std::fabs(x.x()) < kMaxLength && std::fabs(x.y()) < kMaxLength && std::fabs(x.z()) < kMaxLength && h < kMaxLength && p2 > kMinP2 && p2 < kMaxP2;
  }

  inline Why guard(const G4ThreeVector& x, const G4ThreeVector& u, double h) {
    const double rho2 = x.x() * x.x() + x.y() * x.y(), az = std::fabs(x.z()), r0 = g_region.r + kMargin, z0 = g_region.z + kMargin;
    const double r1 = r0 + h;
    if (rho2 >= r1 * r1 || az >= z0 + h) return kDone;
    if (rho2 >= r0 * r0 && x.x() * u.x() + x.y() * u.y() >= 0) return kDone;  // rho does not decrease
    if (az >= z0 && x.z() * u.z() >= 0) return kDone;
    return rho2 < g_region.r * g_region.r && az < g_region.z ? kInRegion : kMayEnter;
  }

  // One call of the stepper in zero field. All eleven derivatives are the same unit vector, the momentum stays, and the
  // position goes through the same operations in the same order.
  template <bool Naive> struct Line {
    double mid[3], out[3], err2;
    Line(const double* y, const double* u, double h) {
      const double h6a = (h * 0.5) / 6.0, h6b = h / 6.0, corr = 1. / 15;
      double e[3];
      for (int i = 0; i < 3; ++i) {
        const double w = u[i] + u[i] + 2.0 * (u[i] + u[i]);
        mid[i] = y[i] + h6a * w;
        const double two = mid[i] + h6a * w, one = y[i] + h6b * w;
        e[i] = two - one;
        out[i] = two + e[i] * corr;
        if (Naive) out[i] = y[i] + h * u[i];  // the straight line as one would write it: a control of the comparison
      }
      err2 = e[0] * e[0] + e[1] * e[1] + e[2] * e[2];
    }
  };

  inline double distChord(const double* m, const double* a, const double* b) {  // G4MagErrorStepper::DistChord
    if (a[0] == b[0] && a[1] == b[1] && a[2] == b[2]) {
      const double x = m[0] - a[0], y = m[1] - a[1], z = m[2] - a[2];
      return std::sqrt(x * x + y * y + z * z);
    }
    const double ab[3] = {b[0] - a[0], b[1] - a[1], b[2] - a[2]}, az[3] = {m[0] - a[0], m[1] - a[1], m[2] - a[2]};
    const double ab2 = ab[0] * ab[0] + ab[1] * ab[1] + ab[2] * ab[2], az2 = az[0] * az[0] + az[1] * az[1] + az[2] * az[2];
    const double in = ab[0] * az[0] + ab[1] * az[1] + ab[2] * az[2];
    double d2;
    if (ab2 != 0.0) {
      const double p = in / ab2;
      if (0. <= p && p <= 1.0) d2 = az2 - p * in;
      else if (p < 0.) d2 = az2;
      else {
        const double q[3] = {m[0] - (a[0] + ab[0]), m[1] - (a[1] + ab[1]), m[2] - (a[2] + ab[2])};
        d2 = q[0] * q[0] + q[1] * q[1] + q[2] * q[2];
      }
    } else d2 = az2;
    return d2 < 0.0 ? 0.0 : std::sqrt(d2);
  }

  // What G4FieldTrack::LoadFromArray leaves behind with six integrated variables.
  inline void load(G4FieldTrack& t, const double* x, double p2, const G4ThreeVector& u, double length) {
    const double m = t.GetRestMass();
    t.SetPosition(G4ThreeVector(x[0], x[1], x[2]));
    t.SetMomentumDir(u);
    t.SetKineticEnergy(p2 / (std::sqrt(p2 + m * m) + m));
    t.SetLabTimeOfFlight(0.0);
    t.SetProperTimeOfFlight(0.0);
    t.SetPolarization(G4ThreeVector(0.0, 0.0, 0.0));
    t.SetCurveLength(length);
  }

  struct Start {
    double y[3], u[3], p2;
    G4ThreeVector pos, dir;
    bool ok;
    explicit Start(const G4FieldTrack& t) : pos(t.GetPosition()) {
      const G4ThreeVector p = t.GetMomentum();
      ok = p.x() != 0 && p.y() != 0 && p.z() != 0;  // a zero component: the sign of the zero could change
      p2 = p.x() * p.x() + p.y() * p.y() + p.z() * p.z();
      const double inv = 1.0 / std::sqrt(p2);
      dir.set(p.x() * inv, p.y() * inv, p.z() * inv);
      for (int i = 0; i < 3; ++i) { y[i] = pos[i]; u[i] = dir[i]; }
    }
  };

  template <bool Naive = false>
  inline Why shortChord(G4FieldTrack& t, double stepMax, double eps, double chord, double& est, double& ret) {
    const double h = std::min(stepMax, 0.999 * est);
    const Start s(t);
    if (!inRange(s.pos, s.p2, h)) return kRange;
    if (const Why w = guard(s.pos, s.dir, h); w != kDone) return w;
    if (!s.ok) return kZeroComponent;
    const Line<Naive> l(s.y, s.u, h);
    if (!(eps * h > 1e-9 && l.err2 < 1e-20)) return kTinyStep;  // the stock code compares sqrt(err2) with eps*h
    const double d = distChord(l.mid, s.y, l.out);
    if (!(d < chord)) return kChord;
    if (d > 0.0) {
      const double e = h * std::sqrt(chord / d);
      if (e > 0.0) est = e;
    }
    load(t, l.out, s.p2, s.dir, t.GetCurveLength() + h);
    ret = h;
    return kDone;
  }

  template <bool Naive = false>
  inline Why shortAccurate(G4FieldTrack& t, double h, double eps, double hinitial, double hmin, double& ret) {
    if (!(h > 0.0)) return kTinyStep;
    if (hinitial > 0.0) return kInitial;
    const Start s(t);
    if (!inRange(s.pos, s.p2, h)) return kRange;
    if (const Why w = guard(s.pos, s.dir, h); w != kDone) return w;
    if (!s.ok) return kZeroComponent;
    const Line<Naive> l(s.y, s.u, h);
    if (h > hmin && !(eps * h > 1e-9 && l.err2 < 1e-20)) return kTinyStep;  // the stock code accepts the step if sqrt(err2) <= eps*h
    load(t, l.out, s.p2, s.dir, t.GetCurveLength() + h);
    ret = 1;
    return kDone;
  }

  constexpr int kN = 18;
  inline void values(const G4FieldTrack& t, double est, double ret, double* v) {
    const G4ThreeVector x = t.GetPosition(), p = t.GetMomentum(), u = t.GetMomentumDir(), s = t.GetPolarization();
    const double a[kN] = {x.x(), x.y(), x.z(), p.x(), p.y(), p.z(), u.x(), u.y(), u.z(), t.GetKineticEnergy(), t.GetCurveLength(),
                          t.GetLabTimeOfFlight(), t.GetProperTimeOfFlight(), s.x(), s.y(), s.z(), est, ret};
    std::memcpy(v, a, sizeof a);
  }
  const char* const valueName[kN] = {"x", "y", "z", "px", "py", "pz", "ux", "uy", "uz", "ekin", "length", "labtime", "propertime", "sx", "sy", "sz", "kept_estimate", "return"};

  // The region from the field description itself. Anything but one solenoid with constant values: refuse.
  inline bool region(dd4hep::Detector& d, bool print = true) {
    auto f = d.field();
    if (!f.isValid()) return false;
    auto* o = f.data<dd4hep::OverlayedField::Object>();
    if (!o || o->electric_components.size() || o->magnetic_components.size() != 1) return false;
    auto* s = dynamic_cast<dd4hep::SolenoidField*>(o->magnetic_components[0].data<dd4hep::CartesianField::Object>());
    if (!s || typeid(*s) != typeid(dd4hep::SolenoidField)) return false;
    const double mm = dd4hep::mm;
    if (print)
      std::printf("G5_ZEROFIELD solenoid inner %g T r %.17g mm, outer %g T r %.17g mm, z %.17g to %.17g mm\n", s->innerField / dd4hep::tesla,
                  s->innerRadius / mm, s->outerField / dd4hep::tesla, s->outerRadius / mm, s->minZ / mm, s->maxZ / mm);
    g_region.r = std::max(s->outerRadius, s->innerRadius) / mm;
    g_region.z = std::max(std::fabs(s->minZ), std::fabs(s->maxZ)) / mm;
    return g_region.r > 0 && g_region.z > 0;
  }
}  // namespace
