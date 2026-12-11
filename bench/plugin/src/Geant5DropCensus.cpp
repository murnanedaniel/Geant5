// What would be lost if some secondary electrons were not tracked (docs/benchmarks/em_settings.md, tuning of the drop).
//
// A dropped electron takes away its own deposits and those of everything it would have made, and nothing else: the other tracks keep their
// distribution. So an ordinary run can tell what any rule would remove. Every secondary e- that is made in an absorber plate below EMax is a
// candidate. All tracks that descend from it belong to it, and to the next candidate outwards if it has one. At the end of an event the
// contributions of every calorimeter cell are summed per candidate. bench/drop_census.py then applies a rule to the candidates and
// counts the cells that are left, cell by cell, without the noise of a comparison between two runs.
//
// The census changes no random number and no track. It needs the plate regions (--em-settings split values) and runs after the readout
// window, so the contributions are those that the output file holds.
//
// Files per thread, <OutDir>/drop_<thread>.bin, little endian, one block per event:
//   int32 magic 0x47354443, event, nCells, nCand, nDep
//   cells       int32 collection (0 ECalBarrel, 1 ECalEndcap, 2 HCalBarrel, 3 HCalEndcap), int32 number of contributions, uint64 cell, double GeV
//   candidates  those with a deposit, and the candidates around them: int32 outer (index in this list, -1 none), int32 calorimeter of the plate,
//               int32 process (line of drop_<thread>.txt), int32 plate (instance of the logical volume), float MeV, float distance mm, float range mm, float r mm, float z mm, float unused
//   deposits    int32 cell (index), int32 candidate (index), int32 number of contributions, int32 unused, double GeV
// At the end of the run <OutDir>/drop_<thread>.json has, for all candidates that were tracked, the tracks, steps and time by calorimeter,
// energy and distance over range. Time is that from the end of the last track to the end of this one, with the clock and the census in it.

#include <DDG4/Factories.h>
#include <DDG4/Geant4Data.h>
#include <DDG4/Geant4EventAction.h>
#include <DDG4/Geant4HitCollection.h>
#include <DDG4/Geant4RunAction.h>
#include <DDG4/Geant4StackingAction.h>
#include <DDG4/Geant4TrackingAction.h>

#include <CLHEP/Units/SystemOfUnits.h>
#include <G4Electron.hh>
#include <G4Event.hh>
#include <G4HCofThisEvent.hh>
#include <G4LogicalVolume.hh>
#include <G4Threading.hh>
#include <G4Track.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VProcess.hh>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <map>
#include <string>
#include <utility>
#include <vector>

int g5_plate_calo(const G4LogicalVolume* lv);
const std::vector<std::pair<int, std::string>>& g5_plate_names();
double g5_plate_distance(const G4Track& t);
double g5_plate_range(const G4Track& t);

namespace {
  struct Cand { int32_t outer, calo, process, plate; float e, d, range, r, z, unused; };
  struct Cell { int32_t coll, n; uint64_t id; double e; };
  struct Dep { int32_t cell, cand, n, unused; double e; };
  static_assert(sizeof(Cand) == 40 && sizeof(Cell) == 24 && sizeof(Dep) == 24);

  constexpr int kE = 30, kR = 12;                       // energy: 10 bins per decade from 10 keV to 10 MeV
  const double kRatio[kR - 1] = {0.1, 0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 5, 10};
  int ebin(double mev) { return std::clamp(int(std::floor((std::log10(mev) + 2) * 10)), 0, kE - 1); }   // 10 keV to 10 MeV, below in the first
  int rbin(double x) { int b = 0; while (b < kR - 1 && x >= kRatio[b]) ++b; return b; }

  struct State {
    std::vector<Cand> cand;
    std::vector<int32_t> tag;                           // by track id: innermost candidate, -1 none
    std::map<std::string, int> process;
    double tracks[4][kE][kR] = {}, steps[4][kE][kR] = {}, ns[4][kE][kR] = {}, allSteps = 0, allNs = 0, allTracks = 0;
    long events = 0;
    std::chrono::steady_clock::time_point last;
    FILE* out = nullptr;
    int of(int id) const { return id >= 0 && std::size_t(id) < tag.size() ? tag[id] : -1; }
    void set(int id, int c) {
      if (id < 0) return;
      if (std::size_t(id) >= tag.size()) tag.resize(std::max<std::size_t>(id + 1, tag.size() * 2), -1);
      tag[id] = c;
    }
    void clear() { cand.clear(); std::fill(tag.begin(), tag.end(), -1); last = std::chrono::steady_clock::now(); }
  };
  State& state() { static thread_local State s; return s; }
  void put(FILE* f, const void* p, std::size_t n) {
    if (n && std::fwrite(p, 1, n, f) != n) { std::printf("G5_DROP_CENSUS write error\n"); std::abort(); }
  }
}

namespace dd4hep::sim {
  class G5DropCensusStackAction : public Geant4StackingAction {
    double m_emax{3};
  public:
    G5DropCensusStackAction(Geant4Context* c, const std::string& n) : Geant4StackingAction(c, n) { declareProperty("EMax", m_emax); }
    TrackClassification classifyNewTrack(G4StackManager*, const G4Track* t) override {
      if (t->GetCurrentStepNumber() != 0) return TrackClassification();        // a suspended track keeps its tag
      State& s = state();
      const int outer = t->GetParentID() == 0 ? -1 : s.of(t->GetParentID());
      int tag = outer;
      const double e = t->GetKineticEnergy() / CLHEP::MeV;
      if (t->GetParentID() != 0 && t->GetDefinition() == G4Electron::Definition() && e < m_emax && t->GetVolume()) {
        const G4LogicalVolume* lv = t->GetVolume()->GetLogicalVolume();
        if (const int calo = g5_plate_calo(lv); calo >= 0) {
          const std::string name = t->GetCreatorProcess() ? t->GetCreatorProcess()->GetProcessName() : "none";
          const auto x = t->GetPosition();
          tag = int(s.cand.size());
          s.cand.push_back({outer, calo, s.process.emplace(name, int(s.process.size())).first->second, lv->GetInstanceID(), float(e),
                            float(g5_plate_distance(*t) / CLHEP::mm), float(g5_plate_range(*t) / CLHEP::mm), float(x.perp() / CLHEP::mm), float(x.z() / CLHEP::mm), 0.f});
        }
      }
      s.set(t->GetTrackID(), tag);
      return TrackClassification();
    }
  };

  class G5DropCensusTrackAction : public Geant4TrackingAction {
  public:
    G5DropCensusTrackAction(Geant4Context* c, const std::string& n) : Geant4TrackingAction(c, n) {}
    void begin(const G4Track*) override {}
    void end(const G4Track* t) override {
      State& s = state();
      const auto now = std::chrono::steady_clock::now();
      const double ns = std::chrono::duration<double, std::nano>(now - s.last).count(), steps = t->GetCurrentStepNumber();
      s.last = now;
      ++s.allTracks; s.allSteps += steps; s.allNs += ns;
      const int c = s.of(t->GetTrackID());
      if (c < 0) return;
      const Cand& k = s.cand[c];
      const int e = ebin(k.e), r = rbin(k.d / k.range);
      ++s.tracks[k.calo][e][r]; s.steps[k.calo][e][r] += steps; s.ns[k.calo][e][r] += ns;
    }
  };

  class G5DropCensusEventAction : public Geant4EventAction {
    std::string m_dir{"."};
  public:
    G5DropCensusEventAction(Geant4Context* c, const std::string& n) : Geant4EventAction(c, n) { declareProperty("OutDir", m_dir); }
    void begin(const G4Event*) override { state().clear(); }
    void end(const G4Event* event) override {
      State& s = state();
      if (!s.out) {
        s.out = std::fopen((m_dir + "/drop_" + std::to_string(std::max(0, G4Threading::G4GetThreadId())) + ".bin").c_str(), "wb");
        if (!s.out) except("cannot write to %s", m_dir.c_str());
      }
      std::vector<Cell> cells; std::vector<Dep> deps;
      std::vector<std::pair<int, float>> mine;
      static const char* const kColl[4] = {"ECalBarrelCollection", "ECalEndcapCollection", "HCalBarrelCollection", "HCalEndcapCollection"};
      G4HCofThisEvent* hce = event->GetHCofThisEvent();
      int found = 0;
      for (int i = 0; i < (hce ? int(hce->GetCapacity()) : 0); ++i) {
        auto* coll = hce->GetHC(i) ? dynamic_cast<Geant4HitCollection*>(hce->GetHC(i)) : nullptr;
        if (!coll) continue;
        const int c = int(std::find(kColl, kColl + 4, std::string(coll->GetName())) - kColl);
        if (c == 4) continue;
        ++found;
        for (std::size_t j = 0; j < coll->GetSize(); ++j) {
          const Geant4Calorimeter::Hit* h = coll->hit(j);
          mine.clear();
          for (const auto& k : h->truth) if (const int t = s.of(k.trackID); t >= 0) mine.emplace_back(t, float(k.deposit / CLHEP::GeV));
          cells.push_back({c, int32_t(h->truth.size()), uint64_t(h->cellID), h->energyDeposit / CLHEP::GeV});
          std::stable_sort(mine.begin(), mine.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
          for (std::size_t a = 0; a < mine.size();) {
            Dep d{int32_t(cells.size() - 1), mine[a].first, 0, 0, 0};
            for (; a < mine.size() && mine[a].first == d.cand; ++a) { ++d.n; d.e += mine[a].second; }
            deps.push_back(d);
          }
        }
      }
      if (found != 4) except("%d of the four calorimeter collections found", found);
      // Keep the candidates with a deposit and those around them, in their old order: an outer one always comes first.
      std::vector<int32_t> to(s.cand.size(), -1);
      for (const Dep& d : deps) for (int c = d.cand; c >= 0 && to[c] < 0; c = s.cand[c].outer) to[c] = 0;
      std::vector<Cand> kept;
      for (std::size_t c = 0; c < to.size(); ++c) if (to[c] == 0) {
        to[c] = int32_t(kept.size());
        kept.push_back(s.cand[c]);
        if (kept.back().outer >= 0) kept.back().outer = to[kept.back().outer];
      }
      for (Dep& d : deps) d.cand = to[d.cand];
      const int32_t head[5] = {0x47354443, event->GetEventID(), int32_t(cells.size()), int32_t(kept.size()), int32_t(deps.size())};
      put(s.out, head, sizeof head);
      put(s.out, cells.data(), cells.size() * sizeof(Cell)); put(s.out, kept.data(), kept.size() * sizeof(Cand)); put(s.out, deps.data(), deps.size() * sizeof(Dep));
      ++s.events;
      std::fflush(s.out);
    }
  };

  class G5DropCensusRunAction : public Geant4RunAction {
    std::string m_dir{"."};
  public:
    G5DropCensusRunAction(Geant4Context* c, const std::string& n) : Geant4RunAction(c, n) { declareProperty("OutDir", m_dir); }
    void begin(const G4Run*) override {}
    void end(const G4Run*) override {
      State& s = state();
      if (!s.out) return;                               // the master of a multi-threaded run
      std::fclose(s.out); s.out = nullptr;
      const std::string id = std::to_string(std::max(0, G4Threading::G4GetThreadId()));
      FILE* f = std::fopen((m_dir + "/drop_" + id + ".json").c_str(), "w");
      if (!f) except("cannot write to %s", m_dir.c_str());
      std::fprintf(f, "{\"events\": %ld, \"all\": [%.0f, %.0f, %.0f], \"process\": {", s.events, s.allTracks, s.allSteps, s.allNs);
      const char* sep = "";
      for (const auto& p : s.process) { std::fprintf(f, "%s\"%d\": \"%s\"", sep, p.second, p.first.c_str()); sep = ", "; }
      std::fprintf(f, "}, \"plates\": {");
      sep = "";
      for (const auto& p : g5_plate_names()) { std::fprintf(f, "%s\"%d\": \"%s\"", sep, p.first, p.second.c_str()); sep = ", "; }
      std::fprintf(f, "}, \"ratio_edges\": [");
      for (int r = 0; r < kR - 1; ++r) std::fprintf(f, "%s%g", r ? ", " : "", kRatio[r]);
      std::fprintf(f, "]");
      for (const auto& [name, t] : {std::pair<const char*, double(*)[kE][kR]>{"tracks", s.tracks}, {"steps", s.steps}, {"ns", s.ns}}) {
        std::fprintf(f, ",\n\"%s\": [", name);
        for (int i = 0; i < 4 * kE * kR; ++i) std::fprintf(f, "%s%.0f", i ? ", " : "", t[i / (kE * kR)][i / kR % kE][i % kR]);
        std::fprintf(f, "]");
      }
      std::fprintf(f, "}\n");
      if (std::fclose(f) != 0) except("write error in %s", m_dir.c_str());
    }
  };
}

using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5DropCensusStackAction)
DECLARE_GEANT4ACTION(G5DropCensusTrackAction)
DECLARE_GEANT4ACTION(G5DropCensusEventAction)
DECLARE_GEANT4ACTION(G5DropCensusRunAction)
