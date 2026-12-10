// Time limit on tracks for the readout window of decision 0010 (docs/benchmarks/readout_window.md).
//
// The retarded time of a point is t - |x| / c, with x from the detector origin. It never decreases along a track
// or from a track to its secondaries, so a track past the limit cannot contribute inside the window any more.
//
//   G5WindowStepAction   a track is stopped at the end of the step that takes it past Limit (ns)
//   G5WindowStackAction  a track born past Limit is dropped before its first step
//
// Both need the same Limit and Defer. Defer=1 is a test mode, not a production mode: the same tracks are put on
// the waiting stack and tracked after all others. Prompt transport then consumes the same random numbers with
// Defer=0 and Defer=1, so everything inside the window must be identical in the two modes (bench/window/same_window.py).
//
// The deferral has a blind spot. DD4hep merges the steps of one track in one sensor to one tracker hit and closes the
// hit when another track follows. A deferred track therefore starts a new hit when it resumes, where stock Geant4
// would have continued the old one, so a hit that straddles the limit is cut in both modes. G5WindowObserveAction
// measures this in stock transport: it changes nothing, repeats the merging rule of Geant4TrackerWeightedSD, and
// compares every straddling hit with its part up to the limit.
// It also reports a hit that starts past the limit and is stored inside the window.
//
// A track that is stopped deposits nothing of its remaining energy.
#include <DDG4/Factories.h>
#include <DDG4/Geant4SensDetAction.h>
#include <DDG4/Geant4StackingAction.h>
#include <DDG4/Geant4SteppingAction.h>

#include <CLHEP/Units/PhysicalConstants.h>
#include <G4Step.hh>
#include <G4StepPoint.hh>
#include <G4Track.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VSensitiveDetector.hh>

#include <atomic>
#include <cmath>
#include <cstdio>
#include <map>

namespace dd4hep {
  namespace sim {
    namespace {
      std::atomic<long> g_stopped{0}, g_born{0}, g_steps{0};
      std::atomic<long> g_hits{0}, g_straddle{0}, g_lateHits{0};  // G5WindowObserveAction
      std::atomic<double> g_lowest{1e9};
      std::atomic<double> g_limit{0};  // the limit an action really used, set in its first call
      // t - |x|/c > limit, without a square root for the bulk of the steps (t <= limit is enough to pass).
      inline bool late(double t, const G4ThreeVector& x, double limit) {
        const double d = t - limit;
        return d > 0 && d * d * CLHEP::c_squared > x.mag2();
      }
    }

    class G5WindowStepAction : public Geant4SteppingAction {
      double m_limit{0};
      int m_defer{0};
      bool m_seen{false};

    public:
      G5WindowStepAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {
        declareProperty("Limit", m_limit);
        declareProperty("Defer", m_defer);
      }
      void operator()(const G4Step* step, G4SteppingManager*) override {
        if (!m_seen) {
          m_seen = true;
          g_limit.store(m_limit);
          g_steps.fetch_add(1);
        }
        const G4StepPoint* post = step->GetPostStepPoint();
        if (!late(post->GetGlobalTime(), post->GetPosition(), m_limit)) return;
        G4Track* track = step->GetTrack();
        if (track->GetTrackStatus() != fAlive) return;
        if (m_defer) {
          // Only at the step that crosses the limit: a resumed track runs to its end. fSuspend and not
          // fSuspendAndWait, because the truth handler of DD4hep continues the record of a track only for fSuspend.
          const G4StepPoint* pre = step->GetPreStepPoint();
          if (late(pre->GetGlobalTime(), pre->GetPosition(), m_limit)) return;
          track->SetTrackStatus(fSuspend);
        } else {
          track->SetTrackStatus(fStopAndKill);
        }
        g_stopped.fetch_add(1, std::memory_order_relaxed);
      }
    };

    class G5WindowObserveAction : public Geant4SteppingAction {
      struct Part {
        double e{0}, et{0};
        G4ThreeVector first, last;  // DDSim places the hit half way between the start and the end
        int n{0};
        void add(const G4Step* s) {
          const auto *a = s->GetPreStepPoint(), *b = s->GetPostStepPoint();
          if (!n++) first = a->GetPosition();
          last = b->GetPosition();
          const double d = s->GetTotalEnergyDeposit();
          e += d;
          et += d * 0.5 * (a->GetGlobalTime() + b->GetGlobalTime());
        }
        double tau() const { return et / e - (0.5 * (first + last)).mag() / CLHEP::c_light; }
      };
      double m_limit{0}, m_window{25}, m_cut{0};
      int m_track{-1};
      const G4VPhysicalVolume* m_pv{nullptr};
      bool m_past{false}, m_startedLate{false};
      Part m_full, m_cutoff;
      std::map<const G4VSensitiveDetector*, bool> m_tracker;

      void close() {
        if (m_track >= 0 && m_full.n) {
          g_hits.fetch_add(1, std::memory_order_relaxed);
          if (m_startedLate) {
            // Gone with the limit. Its stored time must lie past the window, or the limit takes something from it.
            g_lateHits.fetch_add(1, std::memory_order_relaxed);
            double low = g_lowest.load();
            while (m_full.tau() < low && !g_lowest.compare_exchange_weak(low, m_full.tau())) {}
            if (m_full.tau() <= m_window) print("G5_LATE_HIT_INSIDE");
          } else if (m_full.n > m_cutoff.n) {
            g_straddle.fetch_add(1);
            print("G5_STRADDLE");
          }
        }
        m_track = -1; m_pv = nullptr; m_past = m_startedLate = false; m_full = Part(); m_cutoff = Part();
      }
      void print(const char* what) const {
        std::printf("%s tau_full=%.6f tau_cut=%.6f e_full_kev=%.4f e_cut_kev=%.4f t_full=%.6f t_cut=%.6f moved_mm=%.4f steps=%d/%d r_mm=%.1f\n", what, m_full.tau(),
                    m_cutoff.tau(), m_full.e / CLHEP::keV, m_cutoff.e / CLHEP::keV, m_full.et / m_full.e, m_cutoff.et / m_cutoff.e,
                    (0.5 * (m_full.first + m_full.last - m_cutoff.first - m_cutoff.last)).mag(), m_cutoff.n, m_full.n, m_full.first.mag());
      }

    public:
      G5WindowObserveAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {
        declareProperty("Limit", m_limit);
        declareProperty("Window", m_window);
        declareProperty("Cut", m_cut = 1 * CLHEP::keV);  // the energy filter of DDSim for tracker steps
      }
      void operator()(const G4Step* step, G4SteppingManager*) override {
        const auto *pre = step->GetPreStepPoint(), *post = step->GetPostStepPoint();
        const int id = step->GetTrack()->GetTrackID();
        const G4VPhysicalVolume* pv = pre->GetPhysicalVolume();
        if (m_track >= 0 && (id != m_track || pv != m_pv || step->GetTrack()->GetCurrentStepNumber() == 1)) close();
        const G4VSensitiveDetector* sd = pre->GetSensitiveDetector();
        if (!sd) return;
        auto it = m_tracker.find(sd);
        if (it == m_tracker.end()) {
          const auto* a = dynamic_cast<const Geant4ActionSD*>(sd);
          it = m_tracker.emplace(sd, a && a->sensitiveType() == "tracker").first;
        }
        const bool past = late(post->GetGlobalTime(), post->GetPosition(), m_limit);
        if (!it->second) return;
        // The step that crosses the limit is still recorded by the production action: the part up to the limit holds it.
        const bool counted = step->GetTotalEnergyDeposit() > m_cut;
        if (counted) {
          if (m_track < 0) m_startedLate = late(pre->GetGlobalTime(), pre->GetPosition(), m_limit);
          m_track = id; m_pv = pv;
          m_full.add(step);
          if (!m_past) m_cutoff.add(step);
        }
        if (past && m_track >= 0) m_past = true;
        if (step->GetTrack()->GetTrackStatus() != fAlive || post->GetPhysicalVolume() != pv) close();
      }
    };

    class G5WindowStackAction : public Geant4StackingAction {
      double m_limit{0};
      int m_defer{0};

    public:
      G5WindowStackAction(Geant4Context* ctx, const std::string& name) : Geant4StackingAction(ctx, name) {
        declareProperty("Limit", m_limit);
        declareProperty("Defer", m_defer);
      }
      TrackClassification classifyNewTrack(G4StackManager*, const G4Track* track) override {
        if (!late(track->GetGlobalTime(), track->GetPosition(), m_limit)) return TrackClassification();
        if (track->GetTrackStatus() != fSuspend) g_born.fetch_add(1, std::memory_order_relaxed);
        return TrackClassification(m_defer ? fWaiting : fKill);
      }
    };
  }
}
// The record of the limit in the log of a run, called by stack/ddsim_golden.py after the event loop. The actions of
// worker threads are not destroyed in every run, so a message from a destructor can be missing. limit_ns is the value
// the stepping action used, not the option; actions is the number of stepping actions that saw a step (one per thread).
extern "C" void g5_window_observe_report() {
  using namespace dd4hep::sim;
  std::printf("G5_OBSERVE tracker_hits=%ld straddling=%ld started_late=%ld lowest_tau_of_those=%.4f\n", g_hits.load(), g_straddle.load(), g_lateHits.load(), g_lowest.load());
  std::fflush(stdout);
}
extern "C" void g5_window_report() {
  using namespace dd4hep::sim;
  std::printf("G5_WINDOW limit_ns=%g actions=%ld stopped=%ld born_late=%ld\n", g_limit.load(), g_steps.load(), g_stopped.load(), g_born.load());
  std::fflush(stdout);
}
using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5WindowStepAction)
DECLARE_GEANT4ACTION(G5WindowObserveAction)
DECLARE_GEANT4ACTION(G5WindowStackAction)
