// Time limit on tracks for the readout window of decision 0010 (docs/benchmarks/readout_window.md).
//
// The retarded time of a point is t - |x| / c, with x from the detector origin. It does not decrease along the path of a
// particle or from it to its secondaries, so a track past the limit cannot contribute inside the window any more. The end
// points of Geant4 steps can fall back a little, because multiple scattering moves them after the time is computed. The
// largest fall seen at the limit is 0.0004 ns, and the limit is 0.5 ns wider than the window.
//
//   G5WindowStepAction   a track is stopped at the end of the step that takes it past Limit (ns)
//   G5WindowStackAction  a track born past Limit is dropped before its first step
//
// Both need the same Limit and Defer. Defer=1 is a test mode, not a production mode: the same tracks are put on
// the waiting stack and tracked after all others. Prompt transport then consumes the same random numbers with
// Defer=0 and Defer=1, so everything inside the window must be identical in the two modes (bench/window/same_window.py).
//
// Finish (with Defer=0) lets a track complete its tracker and muon hits. DD4hep merges the steps of a track in a sensor to
// one hit, so a stop in the middle changes the energy and the time of a hit inside the window.
//   0  stop at once
//   1  stop at the first step after which the track is no longer in the sensor where it has a counted step from before Limit
//   2  stop when Geant4TrackerWeightedSD has closed every hit of the track from before Limit. It closes a hit only in a step that
//      passes the energy filter of DDSim (Cut). A track that leaves with a smaller step and comes back continues the same hit.
// Secondaries made in the added steps are born past Limit and are dropped.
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
#include <G4VSolid.hh>
#include <G4VTouchable.hh>

#include <atomic>
#include <cmath>
#include <cstdio>
#include <map>
#include <vector>

namespace dd4hep {
  namespace sim {
    namespace {
      std::atomic<long> g_stopped{0}, g_born{0}, g_steps{0};
      std::atomic<long> g_hits{0}, g_straddle{0}, g_lateHits{0};  // G5WindowObserveAction
      std::atomic<double> g_lowest{1e9};
      std::atomic<double> g_limit{0};  // the limit an action really used, set in its first call
      std::atomic<long> g_finTracks{0}, g_finSteps{0};
      std::atomic<int> g_finish{0};
      // t - |x|/c > limit, without a square root for the bulk of the steps (t <= limit is enough to pass).
      inline bool late(double t, const G4ThreeVector& x, double limit) {
        const double d = t - limit;
        return d > 0 && d * d * CLHEP::c_squared > x.mag2();
      }
    }

    class G5WindowStepAction : public Geant4SteppingAction {
      double m_limit{0}, m_cut{1 * CLHEP::keV};
      int m_defer{0}, m_finish{0};
      bool m_seen{false};

      // For Finish. The sensors in which the current track has an unfinished hit from before the limit.
      struct Unfinished { const G4VSensitiveDetector* sd; const G4VPhysicalVolume* pv; };
      std::vector<Unfinished> m_unfinished;
      std::map<const G4VSensitiveDetector*, bool> m_tracker;
      int m_track{-1};
      bool m_past{false};

      bool tracker(const G4VSensitiveDetector* sd) {
        auto it = m_tracker.find(sd);
        if (it == m_tracker.end()) {
          const auto* a = dynamic_cast<const Geant4ActionSD*>(sd);
          it = m_tracker.emplace(sd, a && a->sensitiveType() == "tracker").first;
        }
        return it->second;
      }
      // Does this step close the hit, by the rules of Geant4TrackerWeightedSD? started: the step is the first of the hit.
      static bool closes(const G4Step* step, const G4VSensitiveDetector* sd, bool started) {
        const G4StepPoint *pre = step->GetPreStepPoint(), *post = step->GetPostStepPoint();
        if (step->GetTrack()->GetTrackStatus() != fAlive) return true;
        const G4VPhysicalVolume* next = post->GetPhysicalVolume();
        if (!next || next->GetLogicalVolume()->GetSensitiveDetector() != sd) return true;
        if (started && next != pre->GetPhysicalVolume()) return true;
        const G4ThreeVector p = pre->GetTouchableHandle()->GetHistory()->GetTopTransform().TransformPoint(post->GetPosition());
        const EInside where = post->GetTouchableHandle()->GetSolid()->Inside(p);
        return where == kSurface || (!started && where == kOutside);
      }
      // Follows the hits of the track. Returns true while one from before the limit is unfinished.
      bool unfinished(const G4Step* step) {
        const G4Track* track = step->GetTrack();
        const G4StepPoint* pre = step->GetPreStepPoint();
        if (track->GetTrackID() != m_track || track->GetCurrentStepNumber() == 1) {
          m_track = track->GetTrackID();
          m_past = false;  // a track born past the limit was dropped by the stacking action
          m_unfinished.clear();
        }
        const G4VPhysicalVolume* pv = pre->GetPhysicalVolume();
        const G4VSensitiveDetector* sd = pre->GetSensitiveDetector();
        const bool counted = sd && step->GetTotalEnergyDeposit() > m_cut && step->GetControlFlag() != AvoidHitInvocation && tracker(sd);
        if (m_finish == 1) {
          const bool stays = step->GetPostStepPoint()->GetPhysicalVolume() == pv;
          if (!stays || (!m_unfinished.empty() && m_unfinished[0].pv != pv)) m_unfinished.clear();
          if (stays && counted && !m_past && m_unfinished.empty()) m_unfinished.push_back({sd, pv});
        } else if (counted) {
          size_t i = 0;
          while (i < m_unfinished.size() && m_unfinished[i].sd != sd) ++i;
          bool started = false;
          if (i < m_unfinished.size() && m_unfinished[i].pv != pv) m_unfinished.erase(m_unfinished.begin() + i), i = m_unfinished.size();
          if (i == m_unfinished.size()) {
            if (m_past) return !m_unfinished.empty();  // a hit that starts past the limit
            m_unfinished.push_back({sd, pv});
            i = m_unfinished.size() - 1;
            started = true;
          }
          if (closes(step, sd, started)) m_unfinished.erase(m_unfinished.begin() + i);
        }
        return !m_unfinished.empty();
      }

    public:
      G5WindowStepAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {
        declareProperty("Limit", m_limit);
        declareProperty("Defer", m_defer);
        declareProperty("Finish", m_finish);
        declareProperty("Cut", m_cut);
      }
      void operator()(const G4Step* step, G4SteppingManager*) override {
        if (!m_seen) {
          m_seen = true;
          g_limit.store(m_limit);
          g_steps.fetch_add(1);
          g_finish.store(m_finish);
          if (m_finish && m_defer) except("Finish and Defer exclude each other");
        }
        const bool keep = m_finish && unfinished(step);
        const G4StepPoint* post = step->GetPostStepPoint();
        if (!late(post->GetGlobalTime(), post->GetPosition(), m_limit)) return;
        G4Track* track = step->GetTrack();
        const bool crossed = !m_past;  // for Finish only
        m_past = true;
        if (track->GetTrackStatus() != fAlive) return;
        if (keep) {
          if (crossed) g_finTracks.fetch_add(1, std::memory_order_relaxed);
          g_finSteps.fetch_add(1, std::memory_order_relaxed);  // the track makes one more step
          return;
        }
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
  if (g_finish.load()) std::printf("G5_WINDOW_FINISH rule=%d tracks=%ld steps=%ld\n", g_finish.load(), g_finTracks.load(), g_finSteps.load());
  std::fflush(stdout);
}
using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5WindowStepAction)
DECLARE_GEANT4ACTION(G5WindowObserveAction)
DECLARE_GEANT4ACTION(G5WindowStackAction)
