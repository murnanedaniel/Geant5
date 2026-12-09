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
// A track that is stopped deposits nothing of its remaining energy.
#include <DDG4/Factories.h>
#include <DDG4/Geant4StackingAction.h>
#include <DDG4/Geant4SteppingAction.h>

#include <CLHEP/Units/PhysicalConstants.h>
#include <G4Step.hh>
#include <G4StepPoint.hh>
#include <G4Track.hh>

#include <atomic>
#include <cstdio>

namespace dd4hep {
  namespace sim {
    namespace {
      std::atomic<long> g_stopped{0}, g_born{0};
      // t - |x|/c > limit, without a square root for the bulk of the steps (t <= limit is enough to pass).
      inline bool late(double t, const G4ThreeVector& x, double limit) {
        const double d = t - limit;
        return d > 0 && d * d * CLHEP::c_squared > x.mag2();
      }
    }

    class G5WindowStepAction : public Geant4SteppingAction {
      double m_limit{0};
      int m_defer{0};

    public:
      G5WindowStepAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {
        declareProperty("Limit", m_limit);
        declareProperty("Defer", m_defer);
      }
      ~G5WindowStepAction() override {
        std::printf("G5_WINDOW limit_ns=%g defer=%d stopped=%ld born_late=%ld\n", m_limit, m_defer, g_stopped.load(), g_born.load());
      }
      void operator()(const G4Step* step, G4SteppingManager*) override {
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
using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5WindowStepAction)
DECLARE_GEANT4ACTION(G5WindowStackAction)
