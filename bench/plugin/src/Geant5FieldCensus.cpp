// Field and navigation census (WP9).
//
// Counts, per subdetector (the daughter of the world that holds the pre-step point):
//   - steps by particle class, by whether the magnetic field is zero at the pre-step
//     point, and by whether the step ended on a geometry boundary;
//   - calls to the magnetic field made by Geant4 during those steps;
//   - the depth of the touchable history at the post-step point of boundary steps;
//   - boundary crossings by the mother volume in which the next volume was located.
// It also writes, once, a table of the logical volumes: depth, daughters, voxel header,
// smartless value and field manager.
//
// Field calls are counted by a wrapper around the field of the thread's global field
// manager. The wrapper is installed on the first step of each worker thread, in the
// field manager and in the equation of motion of its chord finder, so the calls of that
// first step are not counted. Calls are charged to the step that the stepping action
// closes next. The field value at the pre-step point is read from the wrapped field
// directly, so that read is not counted.
//
// The census changes no physics: the wrapper returns the values of the field it wraps.
// It slows the run and is for counting only.
//
// Output: one JSON file, property OutputJson of G5CensusRunAction (attached together with
// G5CensusStepAction and G5CensusEventAction by stack/ddsim_golden.py --census).

#include <DDG4/Factories.h>
#include <DDG4/Geant4EventAction.h>
#include <DDG4/Geant4RunAction.h>
#include <DDG4/Geant4SteppingAction.h>

#include <G4ChordFinder.hh>
#include <G4EquationOfMotion.hh>
#include <G4FieldManager.hh>
#include <G4LogicalVolume.hh>
#include <G4MagneticField.hh>
#include <G4ParticleDefinition.hh>
#include <G4SmartVoxelHeader.hh>
#include <G4Step.hh>
#include <G4StepPoint.hh>
#include <G4Track.hh>
#include <G4TransportationManager.hh>
#include <G4VIntegrationDriver.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VTouchable.hh>

#include <G4Navigator.hh>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <unordered_map>
#include <vector>

namespace {

  constexpr int kClasses = 6;  // gamma, e-, e+, neutron, other charged, other neutral
  const char* kClassNames[kClasses] = {"gamma", "e-", "e+", "neutron", "other_charged", "other_neutral"};
  constexpr int kMaxDepth = 24;

  struct Cell {
    uint64_t steps = 0;
    uint64_t fieldCalls = 0;
  };
  // [class][bzero][boundary]
  using CellBlock = std::array<std::array<std::array<Cell, 2>, 2>, kClasses>;

  struct SubdetStats {
    CellBlock cells{};
    std::array<uint64_t, kMaxDepth + 1> depthBoundary{};
    std::array<uint64_t, kMaxDepth + 1> depthAll{};
  };

  struct Global {
    std::mutex mtx;
    std::map<std::string, SubdetStats> subdets;
    std::map<std::string, uint64_t> boundaryByMother;
    std::map<std::string, size_t> motherDaughters;
    uint64_t callsZero = 0, callsNonZero = 0, callsInCyl = 0, callsOutCyl = 0;
    uint64_t events = 0;
    uint64_t unwrapped = 0;
    std::string volumeTable;
    bool tableDone = false;
  };
  Global& global() {
    static Global g;
    return g;
  }

  struct ThreadCounters {
    uint64_t callsZero = 0, callsNonZero = 0, callsInCyl = 0, callsOutCyl = 0;
  };
  ThreadCounters& tcount() {
    thread_local ThreadCounters c;
    return c;
  }

  class CountingField : public G4MagneticField {
    G4MagneticField* m_inner;

  public:
    explicit CountingField(G4MagneticField* inner) : m_inner(inner) {}
    void GetFieldValue(const G4double p[4], G4double* b) const override {
      m_inner->GetFieldValue(p, b);
      ThreadCounters& c = tcount();
      if (b[0] == 0.0 && b[1] == 0.0 && b[2] == 0.0) ++c.callsZero;
      else ++c.callsNonZero;
      const double r2 = p[0] * p[0] + p[1] * p[1];
      if (r2 < 1200.0 * 1200.0 && std::abs(p[2]) < 3000.0) ++c.callsInCyl;
      else ++c.callsOutCyl;
    }
    G4MagneticField* inner() const { return m_inner; }
  };

  struct ThreadState {
    bool installed = false;
    G4MagneticField* inner = nullptr;
    uint64_t lastCalls = 0;
    std::unordered_map<const G4VPhysicalVolume*, SubdetStats> subdets;
    std::unordered_map<const G4LogicalVolume*, uint64_t> boundaryByMother;
  };
  ThreadState& tstate() {
    thread_local ThreadState s;
    return s;
  }

  int particleClass(const G4ParticleDefinition* d) {
    const int pdg = d->GetPDGEncoding();
    if (pdg == 22) return 0;
    if (pdg == 11) return 1;
    if (pdg == -11) return 2;
    if (pdg == 2112) return 3;
    return d->GetPDGCharge() != 0.0 ? 4 : 5;
  }

  void buildVolumeTable() {
    Global& g = global();
    if (g.tableDone) return;
    G4VPhysicalVolume* world = G4TransportationManager::GetTransportationManager()->GetNavigatorForTracking()->GetWorldVolume();
    if (!world) return;
    G4FieldManager* globalFm = G4TransportationManager::GetTransportationManager()->GetFieldManager();
    std::map<const G4LogicalVolume*, int> minDepth;
    std::vector<std::pair<const G4LogicalVolume*, int>> stack{{world->GetLogicalVolume(), 0}};
    while (!stack.empty()) {
      auto [lv, d] = stack.back();
      stack.pop_back();
      auto it = minDepth.find(lv);
      if (it != minDepth.end()) {
        if (d < it->second) it->second = d;
        continue;
      }
      minDepth[lv] = d;
      for (size_t i = 0; i < lv->GetNoDaughters(); ++i) stack.push_back({lv->GetDaughter(i)->GetLogicalVolume(), d + 1});
    }
    std::string out = "[";
    bool first = true;
    for (auto& [lv, d] : minDepth) {
      const G4FieldManager* fm = lv->GetFieldManager();
      const char* fmKind = fm == nullptr ? "none" : (fm == globalFm ? "global" : "local");
      char buf[512];
      std::snprintf(buf, sizeof(buf), "%s\n{\"name\":\"%s\",\"depth\":%d,\"daughters\":%zu,\"voxels\":%s,\"smartless\":%.3f,\"field_manager\":\"%s\",\"solid\":\"%s\"}",
                    first ? "" : ",", lv->GetName().c_str(), d, lv->GetNoDaughters(), lv->GetVoxelHeader() ? "true" : "false",
                    lv->GetSmartless(), fmKind, lv->GetSolid() ? lv->GetSolid()->GetEntityType().c_str() : "none");
      out += buf;
      first = false;
    }
    out += "\n]";
    g.volumeTable = out;
    g.tableDone = true;
  }

  void install(ThreadState& s) {
    s.installed = true;
    G4FieldManager* fm = G4TransportationManager::GetTransportationManager()->GetFieldManager();
    if (!fm) return;
    auto* field = const_cast<G4MagneticField*>(dynamic_cast<const G4MagneticField*>(fm->GetDetectorField()));
    if (!field) return;
    if (auto* cf = dynamic_cast<CountingField*>(field)) {
      s.inner = cf->inner();
      return;
    }
    auto* wrapper = new CountingField(field);
    s.inner = field;
    fm->SetDetectorField(wrapper);
    bool eqDone = false;
    if (G4ChordFinder* chord = fm->GetChordFinder()) {
      if (G4VIntegrationDriver* drv = chord->GetIntegrationDriver()) {
        if (G4EquationOfMotion* eq = drv->GetEquationOfMotion()) {
          eq->SetFieldObj(wrapper);
          eqDone = true;
        }
      }
    }
    if (!eqDone) {
      std::lock_guard<std::mutex> lk(global().mtx);
      ++global().unwrapped;
    }
  }

  void mergeThread() {
    ThreadState& s = tstate();
    ThreadCounters& c = tcount();
    Global& g = global();
    std::lock_guard<std::mutex> lk(g.mtx);
    for (auto& [pv, st] : s.subdets) {
      SubdetStats& dst = g.subdets[pv ? std::string(pv->GetName()) : std::string("none")];
      for (int k = 0; k < kClasses; ++k)
        for (int z = 0; z < 2; ++z)
          for (int b = 0; b < 2; ++b) {
            dst.cells[k][z][b].steps += st.cells[k][z][b].steps;
            dst.cells[k][z][b].fieldCalls += st.cells[k][z][b].fieldCalls;
          }
      for (int d = 0; d <= kMaxDepth; ++d) {
        dst.depthBoundary[d] += st.depthBoundary[d];
        dst.depthAll[d] += st.depthAll[d];
      }
    }
    s.subdets.clear();
    for (auto& [lv, n] : s.boundaryByMother) {
      const std::string name = lv ? std::string(lv->GetName()) : std::string("none");
      g.boundaryByMother[name] += n;
      if (lv) g.motherDaughters[name] = lv->GetNoDaughters();
    }
    s.boundaryByMother.clear();
    g.callsZero += c.callsZero;
    g.callsNonZero += c.callsNonZero;
    g.callsInCyl += c.callsInCyl;
    g.callsOutCyl += c.callsOutCyl;
    // Calls already charged to steps are subtracted through lastCalls; reset both together.
    s.lastCalls = 0;
    c = ThreadCounters{};
    ++g.events;
  }

  void writeJson(const std::string& path) {
    Global& g = global();
    std::lock_guard<std::mutex> lk(g.mtx);
    if (path.empty()) return;
    FILE* f = std::fopen(path.c_str(), "w");
    if (!f) return;
    std::fprintf(f, "{\n\"schema\":\"g5-field-census-1\",\n\"events\":%llu,\n\"threads_unwrapped\":%llu,\n",
                 (unsigned long long)g.events, (unsigned long long)g.unwrapped);
    std::fprintf(f, "\"field_calls\":{\"zero\":%llu,\"nonzero\":%llu,\"inside_r1200_z3000\":%llu,\"outside\":%llu},\n",
                 (unsigned long long)g.callsZero, (unsigned long long)g.callsNonZero, (unsigned long long)g.callsInCyl,
                 (unsigned long long)g.callsOutCyl);
    std::fprintf(f, "\"cells\":[");
    bool first = true;
    for (auto& [name, st] : g.subdets)
      for (int k = 0; k < kClasses; ++k)
        for (int z = 0; z < 2; ++z)
          for (int b = 0; b < 2; ++b) {
            const Cell& c = st.cells[k][z][b];
            if (!c.steps && !c.fieldCalls) continue;
            std::fprintf(f, "%s\n{\"subdet\":\"%s\",\"class\":\"%s\",\"b_zero\":%s,\"boundary\":%s,\"steps\":%llu,\"field_calls\":%llu}",
                         first ? "" : ",", name.c_str(), kClassNames[k], z ? "true" : "false", b ? "true" : "false",
                         (unsigned long long)c.steps, (unsigned long long)c.fieldCalls);
            first = false;
          }
    std::fprintf(f, "\n],\n\"depth\":{");
    first = true;
    for (auto& [name, st] : g.subdets) {
      std::fprintf(f, "%s\n\"%s\":{\"boundary\":[", first ? "" : ",", name.c_str());
      for (int d = 0; d <= kMaxDepth; ++d) std::fprintf(f, "%s%llu", d ? "," : "", (unsigned long long)st.depthBoundary[d]);
      std::fprintf(f, "],\"all\":[");
      for (int d = 0; d <= kMaxDepth; ++d) std::fprintf(f, "%s%llu", d ? "," : "", (unsigned long long)st.depthAll[d]);
      std::fprintf(f, "]}");
      first = false;
    }
    std::fprintf(f, "\n},\n\"boundary_by_mother\":[");
    first = true;
    for (auto& [name, n] : g.boundaryByMother) {
      std::fprintf(f, "%s\n{\"mother\":\"%s\",\"crossings\":%llu,\"daughters\":%zu}", first ? "" : ",", name.c_str(),
                   (unsigned long long)n, g.motherDaughters[name]);
      first = false;
    }
    std::fprintf(f, "\n],\n\"volumes\":%s\n}\n", g.volumeTable.empty() ? "[]" : g.volumeTable.c_str());
    std::fclose(f);
  }

}  // namespace

namespace dd4hep {
  namespace sim {

    class G5CensusStepAction : public Geant4SteppingAction {
    public:
      G5CensusStepAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {}
      void operator()(const G4Step* step, G4SteppingManager*) override {
        ThreadState& s = tstate();
        if (!s.installed) {
          install(s);
          std::lock_guard<std::mutex> lk(global().mtx);
          buildVolumeTable();
        }
        const G4StepPoint* pre = step->GetPreStepPoint();
        const G4StepPoint* post = step->GetPostStepPoint();
        const G4VTouchable* touch = pre->GetTouchable();
        const int depth = touch ? touch->GetHistoryDepth() : 0;
        const G4VPhysicalVolume* top = touch && depth >= 1 ? touch->GetVolume(depth - 1) : nullptr;
        SubdetStats& st = s.subdets[top];
        const int k = particleClass(step->GetTrack()->GetDefinition());
        int bzero = 1;
        if (s.inner) {
          const G4ThreeVector& x = pre->GetPosition();
          const G4double p[4] = {x.x(), x.y(), x.z(), pre->GetGlobalTime()};
          G4double b[6] = {0, 0, 0, 0, 0, 0};
          s.inner->GetFieldValue(p, b);
          bzero = (b[0] == 0.0 && b[1] == 0.0 && b[2] == 0.0) ? 1 : 0;
        }
        const bool boundary = post->GetStepStatus() == fGeomBoundary;
        const ThreadCounters& c = tcount();
        const uint64_t calls = c.callsZero + c.callsNonZero;
        Cell& cell = st.cells[k][bzero][boundary ? 1 : 0];
        ++cell.steps;
        cell.fieldCalls += calls - s.lastCalls;
        s.lastCalls = calls;
        st.depthAll[std::min(depth, kMaxDepth)]++;
        if (boundary) {
          const G4VTouchable* pt = post->GetTouchable();
          if (pt && post->GetPhysicalVolume()) {
            const int pd = pt->GetHistoryDepth();
            st.depthBoundary[std::min(pd, kMaxDepth)]++;
            const G4VPhysicalVolume* mother = pd >= 1 ? pt->GetVolume(1) : nullptr;
            s.boundaryByMother[mother ? mother->GetLogicalVolume() : nullptr]++;
          }
        }
      }
    };

    class G5CensusEventAction : public Geant4EventAction {
    public:
      G5CensusEventAction(Geant4Context* ctx, const std::string& name) : Geant4EventAction(ctx, name) {}
      void begin(const G4Event*) override {
        // Calls made between events (none expected) are not charged to any step.
        ThreadCounters& c = tcount();
        tstate().lastCalls = c.callsZero + c.callsNonZero;
      }
      void end(const G4Event*) override { mergeThread(); }
    };

    class G5CensusRunAction : public Geant4RunAction {
      std::string m_output;

    public:
      G5CensusRunAction(Geant4Context* ctx, const std::string& name) : Geant4RunAction(ctx, name) {
        declareProperty("OutputJson", m_output);
      }
      void end(const G4Run*) override { writeJson(m_output); }
    };

  }  // namespace sim
}  // namespace dd4hep

using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5CensusStepAction)
DECLARE_GEANT4ACTION(G5CensusEventAction)
DECLARE_GEANT4ACTION(G5CensusRunAction)
