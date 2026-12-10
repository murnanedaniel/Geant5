// Which tracker and muon hits does the time limit change? (docs/benchmarks/readout_window.md)
//
//   G5HitRecordAction   changes nothing. It repeats how Geant4TrackerWeightedSD of DD4hep merges the steps of a track to
//                       a hit, and writes every hit twice: with all its steps, and with the steps up to and including the one that
//                       takes the track past Limit (ns). The second is the hit that a run with the limit stores.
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
#include <DDG4/Factories.h>
#include <DDG4/Geant4EventAction.h>
#include <DDG4/Geant4SensDetAction.h>
#include <DDG4/Geant4SteppingAction.h>

#include <CLHEP/Units/PhysicalConstants.h>
#include <G4Event.hh>
#include <G4Step.hh>
#include <G4Track.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VSensitiveDetector.hh>
#include <G4VSolid.hh>
#include <G4VTouchable.hh>

#include <atomic>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <vector>

namespace dd4hep {
  namespace sim {
    namespace {
      std::atomic<int> g_files{0};
      std::atomic<long> g_hitsWritten{0}, g_returned{0};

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
        double tauStart{0}, tauEnd{0};  // retarded time at the start of the first and the end of the last step
        Sum full, cut;
      };
    }

    class G5HitRecordAction : public Geant4SteppingAction {
      double m_limit{25.5}, m_cut{1 * CLHEP::keV};
      std::string m_dir;
      FILE* m_out{nullptr};
      int m_track{-1};
      bool m_past{false};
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
        context()->eventAction().callAtEnd(this, &G5HitRecordAction::endEvent);
      }
      virtual ~G5HitRecordAction() { if (m_out) std::fclose(m_out); }

      void operator()(const G4Step* step, G4SteppingManager*) override {
        const G4StepPoint *pre = step->GetPreStepPoint(), *post = step->GetPostStepPoint();
        const G4Track* track = step->GetTrack();
        const int id = track->GetTrackID();
        auto late = [this](const G4StepPoint* p) { return tau(p->GetGlobalTime(), p->GetPosition()) > m_limit; };
        // Was the track past the limit before this step? Then a run with the limit doesn't make the step.
        if (id != m_track || track->GetCurrentStepNumber() == 1) {
          m_track = id;
          m_past = late(pre);
        }
        const bool gone = m_past, nowLate = late(post);
        if (gone && !nowLate) g_returned.fetch_add(1, std::memory_order_relaxed);
        m_past = gone || nowLate;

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
          h.track = id; h.pv = pv; h.pdg = track->GetDefinition()->GetPDGEncoding();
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
          const std::string f = m_dir + "/hits_" + std::to_string(g_files.fetch_add(1));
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
        m_track = -1;
      }
    };
  }
}
// returned: steps of a track that end inside the limit although the track was past it before. Causality says zero.
extern "C" void g5_hit_record_report() {
  using namespace dd4hep::sim;
  std::printf("G5_HIT_RECORD hits=%ld returned=%ld\n", g_hitsWritten.load(), g_returned.load());
  std::fflush(stdout);
}
using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5HitRecordAction)
