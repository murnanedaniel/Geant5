// Field integration inside the solenoid, where the field is one constant vector, with the very same bits as Geant4 11.3.2
// (docs/benchmarks/constant_field.md). Used by Geant5ZeroFieldDriver.cpp.
//
// The operations are those of G4IntegrationDriver, G4MagErrorStepper, G4ClassicalRK4 and G4Mag_UsualEqRhs for six variables, in the same
// order, with the loops around them. Only the value of the field is not asked again: for a point inside the constant region it is the known vector, and for every
// other point the field object of Geant4 is asked. So a step may cross the edge of the region. The
// step sizes, the errors and the state of the track come from the functions of Geant4. Cases that end with a warning there are left to the stock driver.
#pragma once
#include "Geant5ZeroField.h"

#include <G4FieldUtils.hh>
#include <G4Mag_UsualEqRhs.hh>

namespace {
  // rho < r and zlo < z < zhi, in mm: kMargin inside the edge of the inner field, where DD4hep compares with < on all sides.
  struct Constant {
    double r2 = 0, r = 0, zlo = 0, zhi = 0, b[3] = {0, 0, 0};
    bool holds(const double* x) const { return x[0] * x[0] + x[1] * x[1] < r2 && x[2] > zlo && x[2] < zhi; }
  } g_constant;

  enum Trial { tDone, tLoop, tOther, kNTrial };   // done in one step, done with the loop for the accuracy, left to the stock driver

  struct Rk4 {
    const G4Mag_EqRhs* const eq;
    const double cof;
    unsigned long long asked = 0;   // evaluation points outside the region
    explicit Rk4(const G4Mag_EqRhs* e) : eq(e), cof(e->FCof()) {}

    // G4EquationOfMotion::RightHandSide with G4Mag_UsualEqRhs::EvaluateRhsGivenB
    void rhs(const double* y, double* d) {
      double other[G4Field::MAX_NUMBER_OF_COMPONENTS];
      const double* B = g_constant.b;
      if (!g_constant.holds(y)) [[unlikely]] {
        const double p[4] = {y[0], y[1], y[2], 0.};   // the field does not depend on the time
        eq->GetFieldValue(p, other);
        B = other;
        ++asked;
      }
      const double inv = 1.0 / std::sqrt(y[3] * y[3] + y[4] * y[4] + y[5] * y[5]), c = cof * inv;
      d[0] = y[3] * inv;
      d[1] = y[4] * inv;
      d[2] = y[5] * inv;
      d[3] = c * (y[4] * B[2] - y[5] * B[1]);
      d[4] = c * (y[5] * B[0] - y[3] * B[2]);
      d[5] = c * (y[3] * B[1] - y[4] * B[0]);
    }
    // G4ClassicalRK4::DumbStepper
    void one(const double* y, const double* d, double h, double* out) {
      const double hh = h * 0.5, h6 = h / 6.0;
      double yt[6], dt[6], dm[6];
      for (int i = 0; i < 6; ++i) yt[i] = y[i] + hh * d[i];
      rhs(yt, dt);
      for (int i = 0; i < 6; ++i) yt[i] = y[i] + hh * dt[i];
      rhs(yt, dm);
      for (int i = 0; i < 6; ++i) { yt[i] = y[i] + h * dm[i]; dm[i] += dt[i]; }
      rhs(yt, dt);
      for (int i = 0; i < 6; ++i) out[i] = y[i] + h6 * (d[i] + dt[i] + 2.0 * dm[i]);
    }
    // G4MagErrorStepper::Stepper
    void step(const double* y, const double* d, double h, double* mid, double* out, double* err) {
      const double half = h * 0.5, correction = 1. / 15;
      double dmid[6], full[6];
      one(y, d, half, mid);
      rhs(mid, dmid);
      one(mid, dmid, half, out);
      one(y, d, h, full);
      for (int i = 0; i < 6; ++i) { err[i] = out[i] - full[i]; out[i] += err[i] * correction; }
    }
  };

  // The step size functions of the stock driver are protected, so they are called through member pointers of a derived class.
  struct Sizes : Stock {
    using Stock::GrowStepSize2;
    using Stock::ShrinkStepSize2;
    static double shrink(const Stock* s, double h, double e2) { return (s->*(&Sizes::ShrinkStepSize2))(h, e2); }
    static double grow(const Stock* s, double h, double e2) { return (s->*(&Sizes::GrowStepSize2))(h, e2); }
  };

  struct Path { double y[G4FieldTrack::ncompSVEC], length; };

  // The loop of G4IntegrationDriver::AccurateAdvance and OneGoodStep. d is the derivative at the start. tOther: a case that ends with a warning
  // in the stock code, or a step of zero, is left to it, and nothing has changed.
  inline Trial accurateLoop(Rk4& rk, Stock* s, Path& p, double* d, double total, double eps, double first, double hmin, bool& good) {
    const double start = p.length, end = start + total, small = std::min(eps * total, s->GetSmallestFraction() * start);
    double h = first > CLHEP::perMillion * total && first < total ? first : total;
    double mid[6], out[6], err[6];
    for (int n = 0, most = s->GetMaxNoSteps(); n < most; ++n) {
      if (n) rk.rhs(p.y, d);
      double did = h, next;
      if (h > hmin) {
        double e2 = DBL_MAX;
        for (int i = 0;; ++i) {
          if (i == 100) return tOther;
          rk.step(p.y, d, did, mid, out, err);
          e2 = field_utils::relativeError2(p.y, err, std::max(did, hmin), eps);
          if (e2 <= 1.0) break;
          did = Sizes::shrink(s, did, e2);
          if (p.length + did == p.length) return tOther;
        }
        next = Sizes::grow(s, did, e2);
      } else {
        if (!(h > 0.0)) return tOther;
        rk.step(p.y, d, h, mid, out, err);
        const double e = field_utils::absoluteError(out, err, h) / h;
        next = s->ComputeNewStepSize(e / eps, h);
      }
      p.length += did;
      std::memcpy(p.y, out, sizeof out);
      if (h < small || p.length >= end) break;
      h = std::max(next, hmin);
      if (p.length + h > end) h = end - p.length;
    }
    good = p.length >= end;
    return tDone;
  }

  inline void store(G4FieldTrack& t, const Path& p) {
    t.LoadFromArray(p.y, 6);
    t.SetCurveLength(p.length);
  }

  // G4ChordFinderDelegate::AdvanceChordLimitedImpl with FindNextChord and NewStep
  inline Trial constantChord(Rk4& rk, Stock* s, G4FieldTrack& t, double stepMax, double eps, double chord, double hmin, double& est, double& ret) {
    Path p;
    double d[6], mid[6], err[6], out[G4FieldTrack::ncompSVEC];
    double h = std::min(stepMax, 0.999 * est), unconstrained = 0.0, dist;
    if (!(h > 0.0)) return tOther;
    t.DumpToArray(p.y);
    p.length = t.GetCurveLength();
    rk.rhs(p.y, d);
    for (int n = 1;; ++n) {
      if (n == 75) return tOther;
      rk.step(p.y, d, h, mid, out, err);
      dist = distChord(mid, p.y, out);
      if (dist > 0.0) unconstrained = h * std::sqrt(chord / dist);
      if (dist < chord) break;
      const double next = s->GetFractionNextEstimate() * unconstrained;
      if (!(next > 0.001 * h && next <= h)) return tOther;
      h = std::min(next, s->GetFractionLast() * h);
    }
    const double dy = field_utils::absoluteError(out, err, h);
    if (dy < eps * h) {
      std::memcpy(p.y, out, 6 * sizeof(double));
      p.length += h;
      store(t, p);
      ret = h;
    } else {
      const double relative = dy / (eps * h), start = p.length;
      bool good;
      const Trial w = accurateLoop(rk, s, p, d, h, eps, relative > 1 ? s->ComputeNewStepSize(relative, h) : 0, hmin, good);
      if (w != tDone) return w;
      store(t, p);
      ret = good ? h : p.length - start;
    }
    if (unconstrained > 0.0) est = unconstrained;
    return dy < eps * h ? tDone : tLoop;
  }

  // G4IntegrationDriver::AccurateAdvance
  inline Trial constantAccurate(Rk4& rk, Stock* s, G4FieldTrack& t, double h, double eps, double first, double hmin, double& ret) {
    if (!(h > 0.0)) return tOther;
    Path p;
    double d[6];
    t.DumpToArray(p.y);
    p.length = t.GetCurveLength();
    rk.rhs(p.y, d);
    bool good;
    const Trial w = accurateLoop(rk, s, p, d, h, eps, first, hmin, good);
    if (w != tDone) return w;
    store(t, p);
    ret = good;
    return tDone;
  }

  // The region and its value from the field description, then the field object of Geant4 at 1.2 million points of the closed region.
  inline const char* constantRegion(dd4hep::Detector& det, const G4Field* f) {
    auto* o = det.field().data<dd4hep::OverlayedField::Object>();
    auto* s = dynamic_cast<dd4hep::SolenoidField*>(o->magnetic_components[0].data<dd4hep::CartesianField::Object>());
    const double mm = dd4hep::mm;
    Constant c;
    c.r = std::min(s->innerRadius, s->outerRadius) / mm - kMargin;
    c.r2 = c.r * c.r;
    c.zlo = s->minZ / mm + kMargin;
    c.zhi = s->maxZ / mm - kMargin;
    if (!(c.r > 0 && c.r < kMaxLength && c.zlo < 0 && c.zhi > 0 && c.zlo > -kMaxLength && c.zhi < kMaxLength)) return "the inner field of the solenoid has no finite region around the origin";
    auto ask = [f](double x, double y, double z, double* b) {
      const double p[4] = {x, y, z, 0.};
      double v[G4Field::MAX_NUMBER_OF_COMPONENTS] = {0.};
      f->GetFieldValue(p, v);
      std::memcpy(b, v, 3 * sizeof(double));
    };
    ask(0., 0., 0., c.b);
    if (c.b[2] == 0. || !std::isfinite(c.b[0] + c.b[1] + c.b[2])) return "the field in the middle of the solenoid is zero";
    constexpr int nr = 60, nphi = 100, nz = 200;
    for (int i = 0; i <= nr; ++i)
      for (int j = 0; j < nphi; ++j)
        for (int k = 0; k <= nz; ++k) {
          const double phi = 6.283185307179586 * j / nphi, rho = c.r * i / nr;
          double b[3];
          ask(rho * std::cos(phi), rho * std::sin(phi), k == nz ? c.zhi : c.zlo + (c.zhi - c.zlo) * k / nz, b);
          if (std::memcmp(b, c.b, sizeof b)) return "the field object of Geant4 is not constant inside the solenoid";
        }
#ifdef G5_CONSTANT_FIELD_BREAK
    c.b[2] = std::nextafter(c.b[2], 0.);   // test of the start-up check: one unit in the last place, and the run has to stop
#endif
    g_constant = c;
    std::printf("G5_CONSTANT_FIELD region r < %.17g mm, %.17g < z < %.17g mm, B = (%a, %a, %a), %d points agree\n", c.r, c.zlo, c.zhi, c.b[0], c.b[1], c.b[2], (nr + 1) * nphi * (nz + 1));
    return nullptr;
  }
}  // namespace
