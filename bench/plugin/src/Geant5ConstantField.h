// Field integration inside the solenoid, where the field is one constant vector, with the very same bits as Geant4 11.3.2
// (docs/benchmarks/constant_field.md). Used by Geant5ZeroFieldDriver.cpp.
//
// The operations are those of G4IntegrationDriver, G4MagErrorStepper, G4ClassicalRK4 and G4Mag_UsualEqRhs for six variables, in the same
// order. Only the value of the field is not asked again: for a point inside the constant region it is the known vector, and for every
// other point the field object of Geant4 is asked. So a step may cross the edge of the region. Calls in which the stock code makes a second trial are left to it.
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

  enum Trial { tDone, tChord, tError, tInitial, tNotPositive, kNTrial };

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

  // G4ChordFinderDelegate::AdvanceChordLimitedImpl, if the first trial step is accepted
  inline Trial constantChord(Rk4& rk, G4FieldTrack& t, double stepMax, double eps, double chord, double& est, double& ret) {
    double y[G4FieldTrack::ncompSVEC], out[G4FieldTrack::ncompSVEC], d[6], mid[6], err[6];
    const double h = std::min(stepMax, 0.999 * est);
    if (!(h > 0.0)) return tNotPositive;
    t.DumpToArray(y);
    rk.rhs(y, d);
    std::memcpy(out + 6, y + 6, sizeof out - 6 * sizeof(double));
    rk.step(y, d, h, mid, out, err);
    const double dist = distChord(mid, y, out);
    if (!(dist < chord)) return tChord;
    if (!(field_utils::absoluteError(out, err, h) < eps * h)) return tError;
    if (dist > 0.0) {
      const double e = h * std::sqrt(chord / dist);
      if (e > 0.0) est = e;
    }
    const double length = t.GetCurveLength() + h;
    t.LoadFromArray(out, 6);
    t.SetCurveLength(length);
    ret = h;
    return tDone;
  }

  // G4IntegrationDriver::AccurateAdvance, if one step does it
  inline Trial constantAccurate(Rk4& rk, G4FieldTrack& t, double h, double eps, double hinitial, double hmin, double& ret) {
    if (!(h > 0.0)) return tNotPositive;
    if (hinitial > 0.0) return tInitial;
    double y[G4FieldTrack::ncompSVEC], out[G4FieldTrack::ncompSVEC], d[6], mid[6], err[6];
    t.DumpToArray(y);
    rk.rhs(y, d);
    std::memcpy(out + 6, y + 6, sizeof out - 6 * sizeof(double));
    rk.step(y, d, h, mid, out, err);
    if (h > hmin && !(field_utils::relativeError2(y, err, h, eps) <= 1.0)) return tError;
    const double length = t.GetCurveLength() + h;
    t.LoadFromArray(out, 6);
    t.SetCurveLength(length);
    ret = 1;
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
