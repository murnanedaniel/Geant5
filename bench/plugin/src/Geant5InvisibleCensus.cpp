// Oracle census of invisible subtrees (docs/benchmarks/invisible_subtrees.md, idea 7 of the moonshot list).
//
// A track is visible if it deposits energy in a volume with a sensitive detector, or takes a step there with a charge. It is
// recorded if it is a primary, or if it is made inside the tracking cylinder above the energy threshold of the truth record
// (Geant4FullTruthParticleHandler: a particle made outside the cylinder is kept only with a hit). A subtree that holds no visible or
// recorded track changes nothing in the output if it is not simulated. At the end of an event the census finds the largest such
// subtrees (an invisible root whose parent is not invisible) and sums the time of their tracks. This is an upper bound: it knows
// the future of each track.
//
// Time of a track: from the end of the track before to the end of this one, without the time of the census in its own actions.
// For e- roots the census also asks whether a conservative rule could know it at the birth of the track: no secondary above the
// production cuts is possible (E below the gamma cut energy and below twice the e- cut energy of the couple) and Factor times the
// CSDA range of the tables is below the distance to the surface of the volume, which has no daughters and no sensitive detector.
//
// Output: <OutDir>/invisible_<process>_<thread>.json at the end of the run, sums by root class. The census changes no random number and no track.
#include <DD4hep/Detector.h>
#include <DDG4/Geant4Context.h>
#include <DDG4/Factories.h>
#include <DDG4/Geant4EventAction.h>
#include <DDG4/Geant4RunAction.h>
#include <DDG4/Geant4SteppingAction.h>
#include <DDG4/Geant4TrackingAction.h>

#include <CLHEP/Units/SystemOfUnits.h>
#include <G4Electron.hh>
#include <G4Event.hh>
#include <G4Gamma.hh>
#include <G4LogicalVolume.hh>
#include <G4LossTableManager.hh>
#include <G4MaterialCutsCouple.hh>
#include <G4Neutron.hh>
#include <G4NavigationHistory.hh>
#include <G4Positron.hh>
#include <G4ProductionCutsTable.hh>
#include <G4Region.hh>
#include <G4Step.hh>
#include <G4Threading.hh>
#include <G4Track.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VSolid.hh>
#include <G4VTouchable.hh>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <string>
#include <unistd.h>
#include <vector>

namespace {
  using Clock = std::chrono::steady_clock;
  constexpr int kPart = 5, kWhere = 4, kE = 14, kRule = 3;     // e- e+ gamma neutron other; tracker ECal HCal other; 2 bins per decade from 10 keV
  const char* const kPartName[kPart] = {"e-", "e+", "gamma", "neutron", "other"};
  const char* const kWhereName[kWhere] = {"tracker", "ecal", "hcal", "other"};
  int ebin(double mev) { return std::clamp(int(std::floor((std::log10(std::max(mev, 1e-9)) + 2) * 2)), 0, kE - 1); }

  struct Track { int32_t parent = -1; uint8_t part = 4, where = 3, flags = 0, rule = 0; float e = 0; double ns = 0; int32_t steps = 0; };
  enum : uint8_t { kVisible = 1, kRecorded = 2, kSeen = 4 };
  struct Sum { double roots = 0, tracks = 0, steps = 0, ns = 0; };

  struct State {
    std::vector<Track> track;              // by track id
    Clock::time_point last;
    double own = 0;                        // census time since the last track end, ns
    // maximal invisible subtrees by root: particle, place of birth, energy, rule passed (0 none, 1 factor 1, 2 factor 2)
    Sum inv[kPart][kWhere][kE][kRule];
    Sum all[kPart][kWhere];                // every track, own time
    double events = 0, totalNs = 0, tracks = 0;
    bool open = false;
    Track& at(int id) {
      if (std::size_t(id) >= track.size()) track.resize(std::max<std::size_t>(id + 1, track.size() * 2));
      return track[id];
    }
  };
  State& state() { static thread_local State s; return s; }

  double rTracker = 0, zTracker = 0, eThreshold = 0.1 * CLHEP::GeV;
  std::vector<double> factors = {1, 2};

  // The daughter of the world that holds the start of the track, as in Geant5Telemetry.cpp.
  int whereOf(const G4Track* t) {
    const G4VTouchable* touch = t->GetTouchable();
    const G4NavigationHistory* h = touch ? touch->GetHistory() : nullptr;
    const std::string n = h && h->GetDepth() >= 1 ? h->GetVolume(1)->GetName() : "";
    if (n.find("ECal") != std::string::npos) return 1;
    if (n.find("HCal") != std::string::npos) return 2;
    const auto x = t->GetPosition();
    if (x.perp() <= rTracker && std::abs(x.z()) <= zTracker) return 0;
    return 3;
  }
  // 0: no rule holds, k: the rule with factors[k-1] holds and no stricter one
  int ruleOf(const G4Track* t) {
    if (t->GetDefinition() != G4Electron::Definition() || !t->GetVolume()) return 0;
    const G4LogicalVolume* lv = t->GetVolume()->GetLogicalVolume();
    if (lv->GetSensitiveDetector() || lv->GetNoDaughters() != 0) return 0;
    const G4MaterialCutsCouple* couple = lv->GetMaterialCutsCouple();
    if (!couple) return 0;
    const G4ProductionCutsTable* table = G4ProductionCutsTable::GetProductionCutsTable();
    const double e = t->GetKineticEnergy();
    const double gcut = (*table->GetEnergyCutsVector(idxG4GammaCut))[couple->GetIndex()];
    const double ecut = (*table->GetEnergyCutsVector(idxG4ElectronCut))[couple->GetIndex()];
    if (!(e < gcut && e < 2 * ecut)) return 0;
    const G4VTouchable* touch = t->GetTouchable();
    if (!touch) return 0;
    const G4ThreeVector local = touch->GetHistory()->GetTopTransform().TransformPoint(t->GetPosition());
    const double safety = lv->GetSolid()->DistanceToOut(local);
    const double range = G4LossTableManager::Instance()->GetRange(t->GetDefinition(), e, couple);
    int rule = 0;
    for (int k = int(factors.size()) - 1; k >= 0; --k) if (factors[k] * range < safety) { rule = k + 1; break; }
    return rule;
  }
}

namespace dd4hep::sim {
  class G5InvisibleTrackAction : public Geant4TrackingAction {
  public:
    G5InvisibleTrackAction(Geant4Context* c, const std::string& n) : Geant4TrackingAction(c, n) {
      declareProperty("EnergyThreshold", eThreshold);
    }
    void begin(const G4Track* t) override {
      const auto c0 = Clock::now();
      State& s = state();
      Track& k = s.at(t->GetTrackID());
      if (!(k.flags & kSeen)) {
        k.flags |= kSeen;
        k.parent = t->GetParentID();
        const G4ParticleDefinition* d = t->GetDefinition();
        k.part = d == G4Electron::Definition() ? 0 : d == G4Positron::Definition() ? 1 : d == G4Gamma::Definition() ? 2 : d == G4Neutron::Definition() ? 3 : 4;
        k.where = uint8_t(whereOf(t));
        k.e = float(t->GetKineticEnergy() / CLHEP::MeV);
        const auto x = t->GetVertexPosition();
        const bool inTracker = x.perp() <= rTracker && std::abs(x.z()) <= zTracker;
        if (k.parent == 0 || (inTracker && t->GetKineticEnergy() > eThreshold)) k.flags |= kRecorded;
        k.rule = uint8_t(ruleOf(t));
      }
      s.own += std::chrono::duration<double, std::nano>(Clock::now() - c0).count();
    }
    void end(const G4Track* t) override {
      const auto c0 = Clock::now();
      State& s = state();
      Track& k = s.at(t->GetTrackID());
      const double ns = std::chrono::duration<double, std::nano>(c0 - s.last).count() - s.own;
      k.ns += ns;
      const int steps = t->GetCurrentStepNumber();
      k.steps = steps;
      s.own = 0;
      s.last = Clock::now();
      s.own += std::chrono::duration<double, std::nano>(s.last - c0).count();
    }
  };

  class G5InvisibleStepAction : public Geant4SteppingAction {
  public:
    G5InvisibleStepAction(Geant4Context* c, const std::string& n) : Geant4SteppingAction(c, n) {}
    void operator()(const G4Step* step, G4SteppingManager*) override {
      const G4StepPoint* pre = step->GetPreStepPoint();
      const G4VPhysicalVolume* pv = pre->GetPhysicalVolume();
      if (!pv || !pv->GetLogicalVolume()->GetSensitiveDetector()) return;
      if (step->GetTotalEnergyDeposit() > 0 || step->GetTrack()->GetDefinition()->GetPDGCharge() != 0)
        state().at(step->GetTrack()->GetTrackID()).flags |= kVisible;
    }
  };

  class G5InvisibleEventAction : public Geant4EventAction {
  public:
    G5InvisibleEventAction(Geant4Context* c, const std::string& n) : Geant4EventAction(c, n) {}
    void begin(const G4Event*) override {
      State& s = state();
      std::fill(s.track.begin(), s.track.end(), Track());
      s.own = 0;
      s.last = Clock::now();
    }
    void end(const G4Event*) override {
      State& s = state();
      const int n = int(s.track.size());
      // Subtree sums: a child has a larger id than its parent.
      std::vector<uint8_t> shown(n, 0);
      std::vector<Sum> sub(n);
      for (int i = n - 1; i > 0; --i) {
        const Track& k = s.track[i];
        if (!(k.flags & kSeen)) continue;
        shown[i] |= (k.flags & (kVisible | kRecorded)) ? 1 : 0;
        sub[i].tracks += 1; sub[i].steps += k.steps; sub[i].ns += k.ns;
        s.all[k.part][k.where].tracks += 1; s.all[k.part][k.where].steps += k.steps; s.all[k.part][k.where].ns += k.ns;
        s.totalNs += k.ns; s.tracks += 1;
        if (k.parent > 0 && k.parent < n) {
          shown[k.parent] |= shown[i];
          sub[k.parent].tracks += sub[i].tracks; sub[k.parent].steps += sub[i].steps; sub[k.parent].ns += sub[i].ns;
        }
      }
      for (int i = 1; i < n; ++i) {
        const Track& k = s.track[i];
        if (!(k.flags & kSeen) || shown[i]) continue;
        if (k.parent > 0 && k.parent < n && !shown[k.parent]) continue;   // inside a larger invisible subtree
        Sum& x = s.inv[k.part][k.where][ebin(k.e)][k.rule];
        x.roots += 1; x.tracks += sub[i].tracks; x.steps += sub[i].steps; x.ns += sub[i].ns;
      }
      s.events += 1;
      s.open = true;
    }
  };

  class G5InvisibleRunAction : public Geant4RunAction {
    std::string m_dir{"."};
  public:
    G5InvisibleRunAction(Geant4Context* c, const std::string& n) : Geant4RunAction(c, n) {
      declareProperty("OutDir", m_dir);
      declareProperty("Factors", factors);
    }
    void begin(const G4Run*) override {
      // The tracking cylinder of the truth record (DDSim's ParticleHandler takes it from these constants).
      dd4hep::Detector& det = context()->detectorDescription();
      rTracker = det.constantAsDouble("tracker_region_rmax") / dd4hep::mm * CLHEP::mm;
      zTracker = det.constantAsDouble("tracker_region_zmax") / dd4hep::mm * CLHEP::mm;
    }
    void end(const G4Run*) override {
      State& s = state();
      if (!s.open) return;
      const std::string id = std::to_string(::getpid()) + "_" + std::to_string(std::max(0, G4Threading::G4GetThreadId()));
      FILE* f = std::fopen((m_dir + "/invisible_" + id + ".json").c_str(), "w");
      if (!f) except("cannot write to %s", m_dir.c_str());
      std::fprintf(f, "{\"events\": %.0f, \"tracks\": %.0f, \"ns\": %.0f, \"r_tracker_mm\": %g, \"z_tracker_mm\": %g, \"factors\": [%g, %g],\n",
                   s.events, s.tracks, s.totalNs, rTracker / CLHEP::mm, zTracker / CLHEP::mm, factors.size() > 0 ? factors[0] : 0., factors.size() > 1 ? factors[1] : 0.);
      std::fprintf(f, "\"all\": [");
      const char* sep = "";
      for (int p = 0; p < kPart; ++p) for (int w = 0; w < kWhere; ++w) {
        const Sum& x = s.all[p][w];
        std::fprintf(f, "%s\n [\"%s\", \"%s\", %.0f, %.0f, %.0f]", sep, kPartName[p], kWhereName[w], x.tracks, x.steps, x.ns); sep = ",";
      }
      std::fprintf(f, "],\n\"invisible\": [");
      sep = "";
      for (int p = 0; p < kPart; ++p) for (int w = 0; w < kWhere; ++w) for (int e = 0; e < kE; ++e) for (int r = 0; r < kRule; ++r) {
        const Sum& x = s.inv[p][w][e][r];
        if (x.roots == 0) continue;
        std::fprintf(f, "%s\n [\"%s\", \"%s\", %d, %d, %.0f, %.0f, %.0f, %.0f]", sep, kPartName[p], kWhereName[w], e, r, x.roots, x.tracks, x.steps, x.ns); sep = ",";
      }
      std::fprintf(f, "]}\n");
      if (std::fclose(f) != 0) except("write error in %s", m_dir.c_str());
    }
  };
}

using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5InvisibleTrackAction)
DECLARE_GEANT4ACTION(G5InvisibleStepAction)
DECLARE_GEANT4ACTION(G5InvisibleEventAction)
DECLARE_GEANT4ACTION(G5InvisibleRunAction)
