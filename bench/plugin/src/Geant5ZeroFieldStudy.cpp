// Study (docs/ideas.md, X34): can the field propagator be shortened where the field is zero, with the very same bits?
// Not for production. The run action puts a driver in front of the thread's integration driver. Every call is answered by
// the stock driver; the shortened code below gets the same input and kept state, and all results are compared bit for bit.
// Every RecordEvery-th call is also kept in memory and replayed after the last event, to time both versions.
//
// The shortened code holds where no field evaluation of the stock code can see a field: every evaluation point lies within
// the trial step of the start point, so it is enough that the start point is further than that from the field cylinder, or
// that it lies outside and the direction does not lead closer to it.
#include <DD4hep/Detector.h>
#include <DD4hep/FieldTypes.h>
#include <DD4hep/Fields.h>
#include <DDG4/Factories.h>
#include <DDG4/Geant4Context.h>
#include <DDG4/Geant4Kernel.h>
#include <DDG4/Geant4RunAction.h>

#include <G4ChordFinder.hh>
#include <G4FieldManager.hh>
#include <G4FieldTrack.hh>
#include <G4IntegrationDriver.hh>
#include <G4MagIntegratorStepper.hh>
#include <G4TransportationManager.hh>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <memory>
#include <vector>

namespace {
  using Stock = G4IntegrationDriver<G4MagIntegratorStepper>;
  enum Why { kDone, kInRegion, kMayEnter, kZeroComponent, kTinyStep, kChord, kInitial, kNWhy };
  const char* const whyName[kNWhy] = {"shortened", "start_in_field_region", "step_may_enter_region", "zero_momentum_component", "tiny_step", "chord", "initial_step_given"};

  struct Region { double r = 0, z = 0; } g_region;  // mm; the field is exactly zero for rho >= r or |z| >= z
  constexpr double kMargin = 1e-3;                  // mm; far above the rounding of positions and distances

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

  struct Record { G4FieldTrack in; double step, eps, extra, est, out[kN]; bool chord; };

  struct Counts {
    unsigned long long steps = 0, nonzero = 0, calls[2] = {}, why[2][kNWhy] = {}, outside[2] = {}, differ[2] = {}, field[kN] = {};
  };

  class Driver final : public G4VIntegrationDriver {
  public:
    Stock* s;
    Counts n;
    std::vector<Record> rec;
    unsigned every, cap, k = 0, shown = 0;
    Driver(Stock* stock, unsigned e, unsigned c) : s(stock), every(e), cap(c) { rec.reserve(c); }

    double call(bool chord, G4FieldTrack& t, double step, double eps, double extra) {
      G4FieldTrack in(t);
      double est = s->GetLastStepEstimateUnc(), est2 = est, ret2 = 0;
      const double est0 = est;
      const double ret = chord ? s->AdvanceChordLimited(t, step, eps, extra) : double(s->AccurateAdvance(t, step, eps, extra));
      est = s->GetLastStepEstimateUnc();
      G4FieldTrack t2(in);
      const Why w = chord ? shortChord(t2, step, eps, extra, est2, ret2) : shortAccurate(t2, step, eps, extra, s->GetMinimumStep(), ret2);
      const int c = chord ? 0 : 1;
      ++n.calls[c];
      ++n.why[c][w];
      if (w != kInRegion) ++n.outside[c];
      if (w == kInRegion) return ret;
      double a[kN], b[kN];
      values(t, est, ret, a);
      if (w == kDone) {
        const G4ThreeVector x0 = in.GetPosition(), x1 = t2.GetPosition(), xm = 0.5 * (x0 + x1);
        for (const auto& x : {x0, xm, x1}) {
          const double pt[4] = {x.x(), x.y(), x.z(), 0};
          double f[6] = {};
          s->GetEquationOfMotion()->GetFieldValue(pt, f);
          n.nonzero += f[0] != 0 || f[1] != 0 || f[2] != 0;
        }
        values(t2, est2, ret2, b);
        if (std::memcmp(a, b, sizeof a) || t2.GetCharge() != t.GetCharge() || t2.GetRestMass() != t.GetRestMass()) {
          ++n.differ[c];
          for (int i = 0; i < kN; ++i) {
            if (!std::memcmp(a + i, b + i, sizeof(double))) continue;
            ++n.field[i];
            if (shown++ < 5) std::printf("G5_ZEROFIELD first differences: chord=%d %s stock %a short %a step %a\n", int(chord), valueName[i], a[i], b[i], step);
          }
        }
      }
      if (rec.size() < cap && ++k % every == 0) {
        rec.push_back(Record{in, step, eps, extra, est0, {}, chord});
        std::memcpy(rec.back().out, a, sizeof a);
      }
      return ret;
    }

    G4double AdvanceChordLimited(G4FieldTrack& t, G4double h, G4double eps, G4double d) override { return call(true, t, h, eps, d); }
    G4bool AccurateAdvance(G4FieldTrack& t, G4double h, G4double eps, G4double hi) override { return call(false, t, h, eps, hi) != 0; }
    void SetEquationOfMotion(G4EquationOfMotion* e) override { s->SetEquationOfMotion(e); }
    G4EquationOfMotion* GetEquationOfMotion() override { return s->GetEquationOfMotion(); }
    void RenewStepperAndAdjust(G4MagIntegratorStepper* p) override { s->RenewStepperAndAdjust(p); }
    void SetVerboseLevel(G4int l) override { s->SetVerboseLevel(l); }
    G4int GetVerboseLevel() const override { return s->GetVerboseLevel(); }
    void OnComputeStep(const G4FieldTrack* t) override { ++n.steps; s->OnComputeStep(t); }
    void OnStartTracking() override { s->OnStartTracking(); }
    G4bool QuickAdvance(G4FieldTrack& t, const G4double* d, G4double h, G4double& c, G4double& e) override { return s->QuickAdvance(t, d, h, c, e); }
    void GetDerivatives(const G4FieldTrack& t, G4double* d) const override { s->GetDerivatives(t, d); }
    void GetDerivatives(const G4FieldTrack& t, G4double* d, G4double* f) const override { s->GetDerivatives(t, d, f); }
    const G4MagIntegratorStepper* GetStepper() const override { return s->GetStepper(); }
    G4MagIntegratorStepper* GetStepper() override { return s->GetStepper(); }
    G4double ComputeNewStepSize(G4double e, G4double h) override { return s->ComputeNewStepSize(e, h); }
    G4bool DoesReIntegrate() const override { return s->DoesReIntegrate(); }
    void StreamInfo(std::ostream& os) const override { s->StreamInfo(os); }
  };

  double now() { return std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now().time_since_epoch()).count(); }

  // mode 0: only the copies; 1: stock; 2: shortened, with the stock call where the guard refuses; 3: as 2, straight line as one would write it
  inline double one(Stock* s, const Record& r, G4FieldTrack& t, int mode, double& est) {
    t = r.in;
    s->SetLastStepEstimateUnc(r.est);
    double ret = 0;
    est = r.est;
    if (mode == 0) return ret;
    if (mode >= 2) {
      Why w;
      if (r.chord) w = mode == 2 ? shortChord(t, r.step, r.eps, r.extra, est, ret) : shortChord<true>(t, r.step, r.eps, r.extra, est, ret);
      else w = mode == 2 ? shortAccurate(t, r.step, r.eps, r.extra, s->GetMinimumStep(), ret) : shortAccurate<true>(t, r.step, r.eps, r.extra, s->GetMinimumStep(), ret);
      if (w == kDone) { s->SetLastStepEstimateUnc(est); return ret; }
    }
    ret = r.chord ? s->AdvanceChordLimited(t, r.step, r.eps, r.extra) : double(s->AccurateAdvance(t, r.step, r.eps, r.extra));
    est = s->GetLastStepEstimateUnc();
    return ret;
  }

  void replay(Stock* s, const std::vector<Record>& rec) {
    constexpr size_t B = 256;
    constexpr int reps = 6;
    const double keep = s->GetLastStepEstimateUnc();
    double ns[3] = {}, sum = 0;
    unsigned long long calls[2] = {}, diff[4] = {};
    double kind[2][3] = {};
    for (int chord = 0; chord < 2; ++chord) {
      std::vector<const Record*> v;
      for (const auto& r : rec) if (r.chord == bool(chord)) v.push_back(&r);
      calls[chord] = v.size();
      for (size_t b = 0; b + B <= v.size(); b += B)
        for (int rep = -1; rep < reps; ++rep)  // the first pass warms the cache
          for (int m0 = 0; m0 < 3; ++m0) {
            const int m = (m0 + rep + 1) % 3;
            G4FieldTrack t(v[b]->in);
            double est;
            const double t0 = now();
            for (size_t i = b; i < b + B; ++i) sum += one(s, *v[i], t, m, est) + t.GetPosition().x();
            if (rep >= 0) kind[chord][m] += (now() - t0) / reps;
          }
      const double used = double(v.size() / B * B);
      for (int m = 0; m < 3; ++m) { ns[m] += kind[chord][m]; kind[chord][m] /= std::max(1.0, used); }
    }
    for (const auto& r : rec)
      for (int m = 1; m < 4; ++m) {
        G4FieldTrack t(r.in);
        double est, v[kN];
        // The equation of motion keeps the charge of the last track; a replayed call that enters the field needs its own.
        s->GetEquationOfMotion()->SetChargeMomentumMass(*r.in.GetChargeState(), r.in.GetMomentum().mag(), r.in.GetRestMass());
        const double ret = one(s, r, t, m, est);
        values(t, est, ret, v);
        diff[m] += std::memcmp(v, r.out, sizeof v) != 0;
      }
    s->SetLastStepEstimateUnc(keep);
    std::printf("G5_ZEROFIELD_REPLAY records=%zu chord=%llu accurate=%llu differ_stock=%llu differ_short=%llu differ_straight_line=%llu "
                "ns_chord_copy=%.2f ns_chord_stock=%.2f ns_chord_short=%.2f ns_accurate_copy=%.2f ns_accurate_stock=%.2f ns_accurate_short=%.2f total_ratio=%.4f sum=%g\n",
                rec.size(), calls[1], calls[0], diff[1], diff[2], diff[3], kind[1][0], kind[1][1], kind[1][2], kind[0][0], kind[0][1], kind[0][2],
                (ns[2] - ns[0]) / (ns[1] - ns[0]), sum);
  }

  // The region from the field description itself. Anything but solenoids with a constant value: refuse.
  bool region(dd4hep::Detector& d) {
    auto f = d.field();
    if (!f.isValid()) return false;
    auto* o = f.data<dd4hep::OverlayedField::Object>();
    if (!o || o->electric_components.size() || o->magnetic_components.empty()) return false;
    Region g;
    for (auto& c : o->magnetic_components) {
      auto* s = dynamic_cast<dd4hep::SolenoidField*>(c.data<dd4hep::CartesianField::Object>());
      if (!s) return false;
      const double mm = dd4hep::mm;
      std::printf("G5_ZEROFIELD solenoid inner %g T r %.17g mm, outer %g T r %.17g mm, z %.17g to %.17g mm\n", s->innerField / dd4hep::tesla,
                  s->innerRadius / mm, s->outerField / dd4hep::tesla, s->outerRadius / mm, s->minZ / mm, s->maxZ / mm);
      g.r = std::max({g.r, s->outerRadius / mm, s->innerRadius / mm});
      g.z = std::max({g.z, std::fabs(s->minZ) / mm, std::fabs(s->maxZ) / mm});
    }
    g_region = g;
    return true;
  }
}  // namespace

namespace dd4hep {
  namespace sim {
    class G5ZeroFieldStudyRunAction : public Geant4RunAction {
      int m_every = 7, m_cap = 400000;
      Driver* m_driver = nullptr;
      G4ChordFinder* m_finder = nullptr;

    public:
      G5ZeroFieldStudyRunAction(Geant4Context* c, const std::string& n) : Geant4RunAction(c, n) {
        declareProperty("RecordEvery", m_every);
        declareProperty("RecordMax", m_cap);
      }
      void begin(const G4Run*) override {
        auto* fm = G4TransportationManager::GetTransportationManager()->GetFieldManager();
        m_finder = fm ? fm->GetChordFinder() : nullptr;
        auto* s = m_finder ? dynamic_cast<Stock*>(m_finder->GetIntegrationDriver()) : nullptr;
        if (!s || s->GetStepper()->GetNumberOfVariables() != 6 || s->GetStepper()->IntegratorOrder() != 4 || s->GetFirstFraction() != 0.999 || !region(context()->detectorDescription()))
          except("G5ZeroFieldStudy", "unexpected driver, stepper or field");
        std::printf("G5_ZEROFIELD driver %s stepper %s min step %g delta chord %g delta one step %g eps %g to %g; region r < %.17g |z| < %.17g mm\n",
                    typeid(*s).name(), typeid(*s->GetStepper()).name(), s->GetMinimumStep(), m_finder->GetDeltaChord(), fm->GetDeltaOneStep(),
                    fm->GetMinimumEpsilonStep(), fm->GetMaximumEpsilonStep(), g_region.r, g_region.z);
        m_driver = new Driver(s, m_every, m_cap);
        m_finder->SetIntegrationDriver(m_driver);
      }
      void end(const G4Run*) override {
        if (!m_driver) return;
        m_finder->SetIntegrationDriver(m_driver->s);
        const Counts& n = m_driver->n;
        for (int c = 0; c < 2; ++c) {
          std::printf("G5_ZEROFIELD_CALLS kind=%s propagator_steps=%llu calls=%llu outside=%llu differ=%llu field_seen=%llu", c ? "accurate" : "chord", n.steps, n.calls[c], n.outside[c], n.differ[c], n.nonzero);
          for (int w = 0; w < kNWhy; ++w) std::printf(" %s=%llu", whyName[w], n.why[c][w]);
          std::printf("\n");
        }
        for (int i = 0; i < kN; ++i) if (n.field[i]) std::printf("G5_ZEROFIELD_DIFFER %s %llu\n", valueName[i], n.field[i]);
        replay(m_driver->s, m_driver->rec);
        std::fflush(stdout);
        delete m_driver;
        m_driver = nullptr;
      }
    };
  }  // namespace sim
}  // namespace dd4hep
using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5ZeroFieldStudyRunAction)
