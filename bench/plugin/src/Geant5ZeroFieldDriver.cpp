// --zero-field on: the field integration of charged particles is shortened where the field is exactly zero, with the same bits
// (docs/ideas.md, X34; docs/benchmarks/zero_field_steps.md). --zero-field check: the stock driver answers every call, the
// shortened code runs next to it, and the results are compared bit for bit.
//
// The run action puts a driver in front of the integration driver of the global chord finder of each thread. The propagator and
// the intersection locator stay as they are. The step estimate that Geant4 keeps between calls stays in the stock driver, so
// that stock and shortened calls can follow each other in any order. The run stops at its start if
//  - the field is not one solenoid with constant values, or the field object of Geant4 is not zero right outside it, or the driver, the stepper or the equation is not the expected one,
//  - the library of the driver or the stepper has fused multiply-add instructions: the compiler then chooses which operations to
//    fuse, and the bits could differ,
//  - one of 20,000 made-up calls in zero field gives other bits than the stock driver.
#include "Geant5FusedScan.h"
#include "Geant5ZeroField.h"

#include <DDG4/Factories.h>
#include <DDG4/Geant4Context.h>
#include <DDG4/Geant4Field.h>
#include <DDG4/Geant4RunAction.h>

#include <G4FieldManager.hh>
#include <G4LineSection.hh>
#include <G4TransportationManager.hh>

#include <atomic>
#include <cstdint>
#include <dlfcn.h>
#include <link.h>
#include <mutex>
#include <set>
#include <string>

namespace {
  struct Total {
    std::atomic<unsigned long long> calls{0}, outside{0}, shortened{0}, differ{0};
    std::atomic<int> threads{0}, check{0};
    ~Total() {
      if (threads)
        std::printf("G5_ZERO_FIELD mode=%s threads=%d calls=%llu outside=%llu shortened=%llu differ=%llu\n", check ? "check" : "on",
                    threads.load(), calls.load(), outside.load(), shortened.load(), differ.load());
    }
  };
  Total& total() { static Total t; return t; }

  // Test of the start-up check: with -DG5_ZERO_FIELD_BREAK the compared code uses the plain straight line, and the run has to stop.
#ifdef G5_ZERO_FIELD_BREAK
  constexpr bool kBreak = true;
#else
  constexpr bool kBreak = false;
#endif

  class ZeroDriver final : public G4VIntegrationDriver {
  public:
    Stock* const s;
    const bool check;
    const double hmin;
    unsigned long long calls = 0, inside = 0, shortened = 0, differ = 0;
    ZeroDriver(Stock* stock, bool c) : s(stock), check(c), hmin(stock->GetMinimumStep()) {}

    G4double AdvanceChordLimited(G4FieldTrack& t, G4double h, G4double eps, G4double chord) override {
      ++calls;
      if (check) return both(true, t, h, eps, chord);
      const double old = s->GetLastStepEstimateUnc();
      double est = old, ret;
      const Why w = shortChord(t, h, eps, chord, est, ret);
      if (w == kDone) {
        ++shortened;
        s->SetLastStepEstimateUnc(est);
        return ret;
      }
      inside += w == kInRegion;
      return s->AdvanceChordLimited(t, h, eps, chord);
    }
    G4bool AccurateAdvance(G4FieldTrack& t, G4double h, G4double eps, G4double hinitial) override {
      ++calls;
      if (check) return both(false, t, h, eps, hinitial) != 0;
      double ret;
      const Why w = shortAccurate(t, h, eps, hinitial, hmin, ret);
      if (w == kDone) { ++shortened; return true; }
      inside += w == kInRegion;
      return s->AccurateAdvance(t, h, eps, hinitial);
    }

    double both(bool chord, G4FieldTrack& t, double h, double eps, double extra) {
      G4FieldTrack t2(t);
      double est = s->GetLastStepEstimateUnc(), ret2 = 0;
      const Why w = chord ? shortChord<kBreak>(t2, h, eps, extra, est, ret2) : shortAccurate<kBreak>(t2, h, eps, extra, hmin, ret2);
      const double ret = chord ? s->AdvanceChordLimited(t, h, eps, extra) : double(s->AccurateAdvance(t, h, eps, extra));
      inside += w == kInRegion;
      if (w != kDone) return ret;
      ++shortened;
      double a[kN], b[kN];
      values(t, s->GetLastStepEstimateUnc(), ret, a);
      values(t2, est, ret2, b);
      if (std::memcmp(a, b, sizeof a) || t.GetCharge() != t2.GetCharge() || t.GetRestMass() != t2.GetRestMass()) {
        if (differ++ < 3)
          for (int i = 0; i < kN; ++i)
            if (std::memcmp(a + i, b + i, sizeof(double))) std::printf("G5_ZERO_FIELD_DIFFER %s %s stock %a shortened %a step %a\n", chord ? "chord" : "accurate", valueName[i], a[i], b[i], h);
      }
      return ret;
    }

    void SetEquationOfMotion(G4EquationOfMotion* e) override { s->SetEquationOfMotion(e); }
    G4EquationOfMotion* GetEquationOfMotion() override { return s->GetEquationOfMotion(); }
    void RenewStepperAndAdjust(G4MagIntegratorStepper* p) override { s->RenewStepperAndAdjust(p); }
    void SetVerboseLevel(G4int l) override { s->SetVerboseLevel(l); }
    G4int GetVerboseLevel() const override { return s->GetVerboseLevel(); }
    void OnComputeStep(const G4FieldTrack* t) override { s->OnComputeStep(t); }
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

  struct Scan { ElfW(Addr) base; long found = 0; size_t bytes = 0; };
  int scanOne(dl_phdr_info* info, size_t, void* out) {
    auto& s = *static_cast<Scan*>(out);
    if (info->dlpi_addr != s.base) return 0;
    for (int i = 0; i < info->dlpi_phnum; ++i) {
      const auto& h = info->dlpi_phdr[i];
      if (h.p_type != PT_LOAD || !(h.p_flags & PF_X) || !(h.p_flags & PF_R)) continue;
      s.found += fused(reinterpret_cast<const unsigned char*>(info->dlpi_addr + h.p_vaddr), h.p_memsz);
      s.bytes += h.p_memsz;
    }
    return 1;
  }
  // Empty if the libraries with the stock code are free of fused multiply-add, else the reason.
  std::string builds(Stock* s) {
    std::set<std::string> seen;
    std::string text;
    auto look = [&](const void* f) -> std::string {
      Dl_info d;
      link_map* m = nullptr;
      if (!dladdr1(f, &d, reinterpret_cast<void**>(&m), RTLD_DL_LINKMAP) || !m) return "the library of the stock code is not known";
      if (!seen.insert(d.dli_fname).second) return "";
      Scan r{m->l_addr};
      dl_iterate_phdr(scanOne, &r);
      if (!r.bytes) return std::string("cannot read the code of ") + d.dli_fname;
      if (r.found) return std::to_string(r.found) + " fused multiply-add instructions in " + d.dli_fname;
      text += std::string(" ") + d.dli_fname;
      return "";
    };
    const void* const* driver = *reinterpret_cast<void***>(static_cast<G4VIntegrationDriver*>(s));
    const void* const* stepper = *reinterpret_cast<void***>(s->GetStepper());
    const void* const* equation = *reinterpret_cast<void***>(s->GetEquationOfMotion());
    auto distline = &G4LineSection::Distline;
    auto load = &G4FieldTrack::LoadFromArray;
    const void *f1, *f2;
    std::memcpy(&f1, &distline, sizeof f1);
    std::memcpy(&f2, &load, sizeof f2);
    for (const void* f : {driver[2], driver[3], stepper[2], equation[2], f1, f2})
      if (auto why = look(f); !why.empty()) return why;
    std::printf("G5_ZERO_FIELD no fused multiply-add in%s\n", text.c_str());
    return "";
  }

  // The field object that Geant4 asks: exactly zero right outside the cylinder, not zero in its middle.
  bool fieldAgrees(const G4Field* f) {
    const double r = g_region.r + kMargin, z = g_region.z + kMargin;
    auto zero = [f](double x, double y, double zz) {
      const double p[4] = {x, y, zz, 0.};
      double b[24] = {0.};
      f->GetFieldValue(p, b);
      return std::all_of(b, b + 6, [](double v) { return v == 0.; });
    };
    for (int i = 0; i < 100; ++i)
      for (int k = 0; k <= 100; ++k) {
        const double phi = 0.06283185307 * i, c = std::cos(phi), s = std::sin(phi), part = 0.01 * k;
        if (!zero(r * c, r * s, z * (2 * part - 1)) || !zero(r * part * c, r * part * s, z) || !zero(r * part * c, r * part * s, -z)) return false;
      }
    return !zero(0., 0., 0.);
  }

  // Made-up calls outside the field: 0 if all bits agree with the stock driver.
  int selfTest(Stock* s, double chord) {
    const double keep = s->GetLastStepEstimateUnc();
    ZeroDriver d(s, true);
    std::uint64_t x = 88172645463325252ULL;  // its own generator: the run keeps its random numbers
    auto u = [&x] { x ^= x << 13; x ^= x >> 7; x ^= x << 17; return double(x >> 11) * 0x1p-53; };
    const G4ChargeState charge(-1., 0.5, 0., 0., 0.);
    for (int i = 0; i < 20000; ++i) {
      const double phi = 6.283185 * u(), c = 2 * u() - 1, sn = std::sqrt(1 - c * c), psi = 6.283185 * u(), m = i % 2 ? 0.51099891 : 139.57;
      const double h = std::pow(10., i % 4 == 3 ? 7 * u() - 4 : 5 * u() - 2), r = g_region.r + h + 1 + 3000 * u(), e = std::pow(10., 6 * u() - 2);
      const G4ThreeVector pos(r * std::cos(phi), r * std::sin(phi), 12000 * (u() - 0.5)), dir(sn * std::cos(psi), sn * std::sin(psi), c);
      G4FieldTrack t(pos, 0., dir, e, m, -1., G4ThreeVector());
      s->GetEquationOfMotion()->SetChargeMomentumMass(charge, t.GetMomentum().mag(), m);
      if (i % 4 == 3) d.both(false, t, h, 5e-5, 0.);
      else d.both(true, t, h, std::clamp(0.01 / h, 5e-5, 1e-3), chord);
    }
    s->SetLastStepEstimateUnc(keep);
    return d.shortened < 19000 ? -1 : int(d.differ);
  }
}  // namespace

namespace dd4hep {
  namespace sim {
    class G5ZeroFieldRunAction : public Geant4RunAction {
      int m_check = 0;
      ZeroDriver* m_driver = nullptr;
      G4ChordFinder* m_finder = nullptr;

      [[noreturn]] void refuse(const std::string& why) {
        std::printf("G5_ZERO_FIELD REFUSED: %s\n", why.c_str());
        std::fflush(stdout);
        G4Exception("G5ZeroField", "g5z001", FatalException, why.c_str());
        std::_Exit(1);
      }

    public:
      G5ZeroFieldRunAction(Geant4Context* c, const std::string& n) : Geant4RunAction(c, n) { declareProperty("Check", m_check); }

      void begin(const G4Run*) override {
        auto* fm = G4TransportationManager::GetTransportationManager()->GetFieldManager();
        m_finder = fm ? fm->GetChordFinder() : nullptr;
        auto* s = m_finder ? dynamic_cast<Stock*>(m_finder->GetIntegrationDriver()) : nullptr;
        if (!s || typeid(*s) != typeid(Stock)) refuse("no global chord finder with G4IntegrationDriver<G4MagIntegratorStepper>");
        if (std::string(typeid(*s->GetStepper()).name()) != "14G4ClassicalRK4" || s->GetStepper()->GetNumberOfVariables() != 6 ||
            std::string(typeid(*s->GetEquationOfMotion()).name()) != "16G4Mag_UsualEqRhs" || s->GetFirstFraction() != 0.999)
          refuse("the stepper, the equation of motion or the first fraction is not the one this code repeats");
        const auto* field = s->GetEquationOfMotion()->GetFieldObj();
        if (!field || field != fm->GetDetectorField() || typeid(*field) != typeid(Geant4Field)) refuse("the field of Geant4 is not the one of DD4hep");
        {
          static std::mutex mtx;
          static bool first = true;
          std::lock_guard<std::mutex> lk(mtx);
          if (first) {
            if (!region(context()->detectorDescription(), true)) refuse("the field is not one solenoid with constant values");
            if (!fieldAgrees(field)) refuse("the field object of Geant4 does not agree with the solenoid");
            if (const auto why = builds(s); !why.empty()) refuse(why);
            const int bad = selfTest(s, m_finder->GetDeltaChord());
            if (bad) refuse(bad < 0 ? "the start-up test did not reach the shortened code" : std::to_string(bad) + " of 20000 made-up calls differ from the stock driver");
            first = false;
            total().check = m_check;
          }
        }
        m_driver = new ZeroDriver(s, m_check != 0);
        m_finder->SetIntegrationDriver(m_driver);
      }
      void end(const G4Run*) override {
        if (!m_driver) return;
        m_finder->SetIntegrationDriver(m_driver->s);
        auto& t = total();
        ++t.threads;
        t.calls += m_driver->calls;
        t.outside += m_driver->calls - m_driver->inside;
        t.shortened += m_driver->shortened;
        t.differ += m_driver->differ;
        delete m_driver;
        m_driver = nullptr;
      }
    };
  }  // namespace sim
}  // namespace dd4hep
using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5ZeroFieldRunAction)
