// Which tracker and muon hits does the time limit change? (docs/benchmarks/readout_window.md)
//
//   G5HitRecordAction   changes nothing. It repeats how Geant4TrackerWeightedSD of DD4hep merges the steps of a track to
//                       a hit, and writes every hit twice: with all its steps, and with the steps up to and including the one that
//                       takes the track past Limit (ns). The second is what the limit leaves of this track's hit.
//
// bench/window/hit_record_check.py compares the first one with the hits in the file of the same run. Without that check
// the record proves nothing.
//
// The rules, taken from the pinned DD4hep (DDG4/plugins/Geant4TrackerWeightedSD.cpp, DDG4/src/Geant4Data.cpp):
//   - only steps that pass the energy filter of DDSim (deposit above Cut) reach the sensitive detector;
//   - one hit is open per sensitive detector. A step of another track, or of the same track in another volume, closes it. So does
//     the end of the track, and a step that ends at the surface, outside the volume or in another volume;
//   - the start time is the global time of the track in the first step. Geant4 has already moved it to the end of that step;
//   - the time is the mean, weighted with the deposit, of (start time + end time of the step) / 2;
//   - the position is half way between the start of the first and the end of the last step.
//
// The stepping action runs right after the sensitive detector and sees the same state. It has to come before an action
// that stops the track. Output: one file of doubles per thread in OutDir.
//
// Finish is the rule of G5WindowStepAction (Geant5Window.cpp) for the end of a track past Limit. 0: at once. 1: when it leaves the
// sensor in which it has a counted step from before the limit. 2: when the writer has closed all its hits from before the limit.
// The rule is coded here a second time, so that a run with the limit on tests the action: no track may make a step after its stop by
// the rule (after), and none may end alive before it (early). The comparison with Limit and the track status are those of the action.
#include <DDG4/Factories.h>
#include <DDG4/Geant4EventAction.h>
#include <DDG4/Geant4SensDetAction.h>
#include <DDG4/Geant4SteppingAction.h>

#include <CLHEP/Units/PhysicalConstants.h>
#include <G4Event.hh>
#include <G4EventManager.hh>
#include <G4Step.hh>
#include <G4Track.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VSensitiveDetector.hh>
#include <G4VSolid.hh>
#include <G4VTouchable.hh>

#include <algorithm>
#include <atomic>
#include <cstdio>
#include <cstring>
#include <map>
#include <mutex>
#include <string>
#include <vector>

namespace dd4hep {
  namespace sim {
    namespace {
      std::atomic<int> g_files[3];
      std::atomic<long> g_hitsWritten{0}, g_returned{0};
      struct Extra { long tracks{0}, steps{0}, most{0}; double latest{0}; };
      std::mutex g_mutex;
      std::map<int, Extra> g_extra[3];  // by particle: steps past the limit that the rule allows
      std::atomic<long> g_made[3], g_stop[3], g_early[3], g_after[3];  // steps up to the stop, tracks stopped, see above
      inline bool isLate(double t, const G4ThreeVector& x, double limit) {  // as in Geant5Window.cpp
        const double d = t - limit;
        return d > 0 && d * d * CLHEP::c_squared > x.mag2();
      }

      struct Sum {
        double e{0}, et{0}, length{0}, t0{0};
        G4ThreeVector first, last;
        int n{0};
        void add(const G4Step* s) {
          const double d = s->GetTotalEnergyDeposit(), t = s->GetTrack()->GetGlobalTime();
          if (!n++) { first = s->GetPreStepPoint()->GetPosition(); t0 = t; }
          last = s->GetPostStepPoint()->GetPosition();
          e += d;
          et += (t + t0) * 0.5 * d;
          length += s->GetStepLength();
        }
      };
      struct Open {
        int track{-1}, pdg{0}, collection{-1};
        const G4VPhysicalVolume* pv{nullptr};
        bool early{false};              // the first step began inside the limit
        double tauStart{0}, tauEnd{0};  // retarded time at the start of the first and the end of the last step
        Sum full, cut;
      };
    }

    class G5HitRecordAction : public Geant4SteppingAction {
      double m_limit{25.5}, m_cut{1 * CLHEP::keV};
      std::string m_dir;
      FILE* m_out{nullptr};
      int m_track{-1}, m_pdg{0}, m_finish{0};
      bool m_past{false}, m_gone{false};       // past the limit; stopped by the rule
      const G4VPhysicalVolume* m_visit{nullptr};  // rule 1: the sensor the track is in, with a counted step from before the limit
      bool m_alive{false}, m_stopped{false};
      int m_traceEvent{-1}, m_traceTrack{-1};
      long m_steps{0}, m_made{0}, m_stop{0}, m_early{0}, m_after{0};
      double m_latest{0};
      std::map<int, Extra> m_extra;
      std::map<const G4VSensitiveDetector*, Open> m_open;  // collection -2: not a tracker
      std::vector<std::string> m_names;
      std::vector<double> m_rows;

      static double tau(double t, const G4ThreeVector& x) { return t - x.mag() / CLHEP::c_light; }

      void extract(Open& h) {
        if (h.track < 0) return;
        const G4ThreeVector a = (h.full.last + h.full.first) / 2.0, b = (h.cut.last + h.cut.first) / 2.0;
        const bool c = h.cut.n > 0;
        const double row[] = {double(h.collection), double(h.track), double(h.pdg), double(h.full.n), double(h.cut.n), h.tauStart, h.tauEnd,
                              h.full.e, h.full.et / h.full.e, a.x(), a.y(), a.z(), h.full.length,
                              h.cut.e, c ? h.cut.et / h.cut.e : 0, b.x(), b.y(), b.z(), h.cut.length};
        static_assert(sizeof(row) / sizeof(double) == 19);
        m_rows.insert(m_rows.end(), std::begin(row), std::end(row));
        const int collection = h.collection;
        h = Open();
        h.collection = collection;
      }

    public:
      G5HitRecordAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {
        declareProperty("Limit", m_limit);
        declareProperty("Cut", m_cut);
        declareProperty("OutDir", m_dir);
        declareProperty("Finish", m_finish);
        declareProperty("TraceEvent", m_traceEvent);  // prints every step of one track
        declareProperty("TraceTrack", m_traceTrack);
        context()->eventAction().callAtEnd(this, &G5HitRecordAction::endEvent);
      }
      virtual ~G5HitRecordAction() { if (m_out) std::fclose(m_out); }

      void endTrack() {
        if (m_steps) {
          Extra& x = m_extra[m_pdg];
          ++x.tracks; x.steps += m_steps; x.most = std::max(x.most, m_steps); x.latest = std::max(x.latest, m_latest);
        }
        if (m_track >= 0 && m_gone && m_stopped) ++m_stop;
        if (m_track >= 0 && !m_gone && m_alive) ++m_early;
        m_steps = 0; m_latest = 0; m_visit = nullptr; m_stopped = false;
      }

      void operator()(const G4Step* step, G4SteppingManager*) override {
        const G4StepPoint *pre = step->GetPreStepPoint(), *post = step->GetPostStepPoint();
        const G4Track* track = step->GetTrack();
        const int id = track->GetTrackID();
        // Was the track stopped before this step? Then a run with the limit doesn't make the step.
        if (id != m_track || track->GetCurrentStepNumber() == 1) {
          endTrack();
          m_track = id;
          m_pdg = track->GetDefinition()->GetPDGEncoding();
          m_gone = m_past = isLate(pre->GetGlobalTime(), pre->GetPosition(), m_limit);  // born past the limit: dropped by the stacking action
        }
        const double end = tau(post->GetGlobalTime(), post->GetPosition());
        const bool now = isLate(post->GetGlobalTime(), post->GetPosition(), m_limit);
        const int event = m_traceEvent >= 0 || (m_past && !now) ? G4EventManager::GetEventManager()->GetConstCurrentEvent()->GetEventID() : -1;
        if (m_past && !now) {
          g_returned.fetch_add(1, std::memory_order_relaxed);
          std::printf("G5_RETURNED finish=%d event=%d track=%d pdg=%d step=%d status=%d volume=%s sensitive=%d start_minus_limit_ns=%.6e end_minus_limit_ns=%.6e "
                      "end_late_by_difference=%d t_ns=%.17g r_mm=%.17g step_mm=%.6e edep_kev=%.6g\n", m_finish, event, id, m_pdg, track->GetCurrentStepNumber(),
                      int(track->GetTrackStatus()), pre->GetPhysicalVolume()->GetName().c_str(), pre->GetSensitiveDetector() != nullptr,
                      tau(pre->GetGlobalTime(), pre->GetPosition()) - m_limit, end - m_limit, end > m_limit, post->GetGlobalTime(), post->GetPosition().mag(),
                      step->GetStepLength(), step->GetTotalEnergyDeposit() / CLHEP::keV);
        }
        if (event >= 0 && event == m_traceEvent && id == m_traceTrack) {
          // The copy numbers from the sensor up to the world name the sensor itself; its placed volume (id) can be in the detector many times.
          std::string copies;
          const G4VTouchable* touch = pre->GetTouchable();
          for (int i = 0; i <= touch->GetHistoryDepth(); ++i) copies += (i ? "." : "") + std::to_string(touch->GetReplicaNumber(i));
          const G4ThreeVector& x = post->GetPosition();
          std::printf("G5_TRACE finish=%d event=%d track=%d pdg=%d step=%d volume=%s id=%d copies=%s sensitive=%d edep_kev=%.6g tau_start=%.4f tau_end=%.4f e_mev=%.6g x=%.3f y=%.3f z=%.3f step_mm=%.4g gone=%d\n",
                      m_finish, event, id, m_pdg, track->GetCurrentStepNumber(), pre->GetPhysicalVolume()->GetName().c_str(), pre->GetPhysicalVolume()->GetInstanceID(), copies.c_str(),
                      pre->GetSensitiveDetector() != nullptr, step->GetTotalEnergyDeposit() / CLHEP::keV, tau(pre->GetGlobalTime(), pre->GetPosition()), end, post->GetKineticEnergy(),
                      x.x(), x.y(), x.z(), step->GetStepLength(), m_gone);
        }
        m_alive = track->GetTrackStatus() == fAlive;
        if (m_gone) ++m_after;
        if (!m_gone) {
          ++m_made;
          if (m_past) { ++m_steps; m_latest = std::max(m_latest, end); }
        }
        record(step, m_gone, m_past);
        m_past = m_past || now;
        if (now && !m_gone && m_alive) {  // as the action: a track that still has to act at rest is left alone
          bool keep = false;
          if (m_finish == 1) keep = m_visit != nullptr;
          if (m_finish == 2) for (const auto& x : m_open) keep = keep || (x.second.track == id && x.second.early);
          m_gone = m_stopped = !keep;
        }
      }

      // gone: the rule has stopped the track before this step. past: the track was past the limit before it.
      void record(const G4Step* step, bool gone, bool past) {
        const G4StepPoint *pre = step->GetPreStepPoint(), *post = step->GetPostStepPoint();
        const G4Track* track = step->GetTrack();
        const int id = track->GetTrackID();
        const bool stays = post->GetPhysicalVolume() == pre->GetPhysicalVolume();
        if (!stays || m_visit != pre->GetPhysicalVolume()) m_visit = nullptr;
        const G4VSensitiveDetector* sd = pre->GetSensitiveDetector();
        if (!sd || !(step->GetTotalEnergyDeposit() > m_cut) || step->GetControlFlag() == AvoidHitInvocation) return;
        Open& h = m_open[sd];
        if (h.collection == -1) {
          const auto* a = dynamic_cast<const Geant4ActionSD*>(sd);
          h.collection = -2;
          if (a && a->sensitiveType() == "tracker") {
            h.collection = int(m_names.size());
            m_names.push_back(const_cast<G4VSensitiveDetector*>(sd)->GetCollectionName(0));
          }
        }
        if (h.collection == -2) return;
        if (stays && !past) m_visit = pre->GetPhysicalVolume();

        const G4VPhysicalVolume *pv = pre->GetTouchableHandle()->GetVolume(), *next = post->GetTouchableHandle()->GetVolume();
        const G4VPhysicalVolume* nextPhys = post->GetPhysicalVolume();
        const bool leavesSD = !nextPhys || nextPhys->GetLogicalVolume()->GetSensitiveDetector() != sd;
        const G4VSolid* solid = next ? post->GetTouchableHandle()->GetSolid() : nullptr;
        // As in DD4hep: the point in the frame of the first volume, the solid of the second.
        const EInside where = solid ? solid->Inside(pre->GetTouchableHandle()->GetHistory()->GetTopTransform().TransformPoint(post->GetPosition())) : kOutside;
        const bool dead = track->GetTrackStatus() != fAlive;

        bool sameHit = h.track == id && h.pv == pv;
        if (h.track >= 0 && !sameHit) extract(h);
        if (!sameHit) {
          h.track = id; h.pv = pv; h.early = !past; h.pdg = track->GetDefinition()->GetPDGEncoding();
          h.tauStart = tau(pre->GetGlobalTime(), pre->GetPosition());
        }
        h.full.add(step);
        if (!gone) h.cut.add(step);
        h.tauEnd = tau(post->GetGlobalTime(), post->GetPosition());
        // A hit that this step started ends outside only if the volume changes; one that it continued also if the solid says so.
        if (dead || leavesSD || where == kSurface || (sameHit ? where == kOutside : pv != next)) extract(h);
      }

      void endEvent(const G4Event* event) {
        for (auto& x : m_open) extract(x.second);
        if (!m_out) {
          const std::string f = m_dir + "/hits_" + std::to_string(g_files[m_finish].fetch_add(1));
          m_out = std::fopen((f + ".bin").c_str(), "wb");
          if (!m_out) except("cannot write %s", f.c_str());
        }
        // One block per event: -1, event, rows, number of names, and the names of the collections, each in 8 doubles.
        std::vector<double> head{-1, double(event->GetEventID()), double(m_rows.size() / 19), double(m_names.size())};
        std::vector<char> names(64 * m_names.size(), 0);
        for (size_t i = 0; i < m_names.size(); ++i) std::strncpy(&names[64 * i], m_names[i].c_str(), 63);
        const size_t n = std::fwrite(head.data(), 8, head.size(), m_out) + std::fwrite(names.data(), 1, names.size(), m_out)
                         + std::fwrite(m_rows.data(), 8, m_rows.size(), m_out);
        if (n != head.size() + names.size() + m_rows.size() || std::fflush(m_out)) except("the hit record was not written");
        g_hitsWritten.fetch_add(m_rows.size() / 19);
        m_rows.clear();
        endTrack();
        m_track = -1;
        std::lock_guard<std::mutex> lock(g_mutex);
        for (const auto& x : m_extra) {
          Extra& t = g_extra[m_finish][x.first];
          t.tracks += x.second.tracks; t.steps += x.second.steps;
          t.most = std::max(t.most, x.second.most); t.latest = std::max(t.latest, x.second.latest);
        }
        m_extra.clear();
        g_made[m_finish].fetch_add(m_made);
        g_stop[m_finish].fetch_add(m_stop); g_early[m_finish].fetch_add(m_early); g_after[m_finish].fetch_add(m_after);
        m_made = m_stop = m_early = m_after = 0;
      }
    };
  }
}
// returned: steps of a track that end inside the limit although the track was past it before. Multiple scattering moves an end point after the
// time is computed, so a few are possible (docs/benchmarks/readout_window.md).
extern "C" void g5_hit_record_report() {
  using namespace dd4hep::sim;
  std::printf("G5_HIT_RECORD hits=%ld returned=%ld\n", g_hitsWritten.load(), g_returned.load());
  for (int f = 0; f < 3; ++f) {
    if (!g_files[f].load()) continue;
    std::printf("G5_HIT_RECORD_RULE finish=%d steps=%ld stopped=%ld early=%ld after=%ld\n", f, g_made[f].load(), g_stop[f].load(), g_early[f].load(), g_after[f].load());
    for (const auto& x : g_extra[f])
      std::printf("G5_HIT_RECORD_EXTRA finish=%d pdg=%d tracks=%ld steps=%ld most=%ld latest_ns=%.3f\n", f, x.first, x.second.tracks, x.second.steps, x.second.most, x.second.latest);
  }
  std::fflush(stdout);
}
using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5HitRecordAction)
