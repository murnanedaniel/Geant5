// Shadow trace of the steps in the ECal, for the bound on a layered-slab navigator
// (docs/benchmarks/calo_steps.md, "Slab navigator bound").
//
// G5SlabTraceAction is a stepping action. It does not change the run. For every step whose
// pre-step point is in a volume of one of the regions named in Regions (default the two ECal
// regions) it counts, by particle, the steps, the steps that end on a geometry boundary, and
// the boundary steps whose post-step point is in another "container" than the pre-step point.
// The container of a point is the volume at depth ContainerDepth of its navigation history
// (world 0, subdetector envelope 1, the volume below the envelope 2), the unit in which a slab
// navigator would hold the layer planes.
//
// For a sample of tracks (track id % SampleEvery == 0) it also writes one record per step:
//   int32 event, int32 track, int32 parent, int16 particle (0 gamma, 1 neutron, 2 e-, 3 e+,
//   4 other), int8 status (G4StepStatus of the post-step point), int8 limiting process id,
//   int32 pre container id, int32 post container id (-1: outside the regions),
//   int16 pre copy numbers of depth 3 and 4 (-1 if none), the same for the post-step point,
//   float pre position in the frame of the pre container [3], float direction in that frame [3],
//   float step length (mm), float kinetic energy at the pre-step point (MeV),
//   double post position in the frame of the pre container [3]
// 88 bytes, little-endian, no padding (packed), in <OutDir>/slab_<pid>_<tid>.bin.
// <OutDir>/slab_names_<pid>.txt lists "C <id> <name of the container volume> <copy number>",
// "P <id> <process name>" and the per-particle counters "N <particle> <steps> <boundary steps>
// <boundary steps that change container>".

#include <DDG4/Factories.h>
#include <DDG4/Geant4SteppingAction.h>

#include <G4AffineTransform.hh>
#include <G4Event.hh>
#include <G4EventManager.hh>
#include <G4LogicalVolume.hh>
#include <G4NavigationHistory.hh>
#include <G4ParticleDefinition.hh>
#include <G4Region.hh>
#include <G4Step.hh>
#include <G4StepPoint.hh>
#include <G4Track.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VProcess.hh>
#include <G4VTouchable.hh>

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <mutex>
#include <string>
#include <unistd.h>
#include <unordered_map>
#include <vector>

namespace {

#pragma pack(push, 1)
  struct SlabRecord {
    int32_t event, track, parent;
    int16_t particle;
    int8_t status, process;
    int32_t preContainer, postContainer;
    int16_t preCopy3, preCopy4, postCopy3, postCopy4;
    float pos[3], dir[3];
    float length, ekin;
    double post[3];
  };
#pragma pack(pop)
  static_assert(sizeof(SlabRecord) == 88, "record layout");

  struct Counter { uint64_t steps = 0, boundary = 0, changed = 0; };

  struct ThreadState {
    FILE* out = nullptr;
    std::unordered_map<const G4LogicalVolume*, bool> inRegion;
    std::map<std::pair<const G4VPhysicalVolume*, int>, int> containers;
    std::unordered_map<const G4VProcess*, int> processes;
    Counter counts[5];
    std::vector<SlabRecord> buffer;
  };
  // A trace with missing records would look like a smaller sample: stop the run.
  [[noreturn]] void traceFailed(const char* what) {
    std::perror(what);
    std::fprintf(stderr, "G5SlabTraceAction: the trace cannot be written\n");
    std::abort();
  }
  void writeRecords(FILE* out, std::vector<SlabRecord>& buffer) {
    if (!buffer.empty() && std::fwrite(buffer.data(), sizeof(SlabRecord), buffer.size(), out) != buffer.size())
      traceFailed("write");
    buffer.clear();
  }

  struct Shared {
    std::mutex mtx;
    std::map<std::pair<const G4VPhysicalVolume*, int>, int> containers;
    std::vector<std::string> containerNames;
    std::map<std::string, int> processes;
    Counter counts[5];
    std::vector<ThreadState*> states;
    std::string outDir;
    int pid = 0;
    int users = 0;
    bool done = false;
    // Writes what is buffered and the names file. Called when the last action instance is
    // destroyed and, if that never happens, when the program exits. The caller holds mtx.
    void finish() {
      if (done || states.empty()) return;
      done = true;
      for (ThreadState* t : states) {
        writeRecords(t->out, t->buffer);
        if (std::fclose(t->out) != 0) traceFailed("close");
        t->out = nullptr;
        for (int i = 0; i < 5; ++i) {
          counts[i].steps += t->counts[i].steps;
          counts[i].boundary += t->counts[i].boundary;
          counts[i].changed += t->counts[i].changed;
        }
      }
      char name[512];
      std::snprintf(name, sizeof(name), "%s/slab_names_%d.txt", outDir.c_str(), pid);
      if (FILE* f = std::fopen(name, "w")) {
        for (size_t i = 0; i < containerNames.size(); ++i) std::fprintf(f, "C %zu %s\n", i, containerNames[i].c_str());
        for (const auto& p : processes) std::fprintf(f, "P %d %s\n", p.second, p.first.c_str());
        const char* parts[5] = {"gamma", "neutron", "e-", "e+", "other"};
        for (int i = 0; i < 5; ++i)
          std::fprintf(f, "N %s %llu %llu %llu\n", parts[i], (unsigned long long)counts[i].steps,
                       (unsigned long long)counts[i].boundary, (unsigned long long)counts[i].changed);
        std::fclose(f);
      }
    }
    ~Shared() { std::lock_guard<std::mutex> lk(mtx); finish(); }
  };
  Shared& shared() { static Shared s; return s; }

  thread_local ThreadState* t_state = nullptr;

  int particleCode(const G4ParticleDefinition* p) {
    const int pdg = p->GetPDGEncoding();
    if (pdg == 22) return 0;
    if (pdg == 2112) return 1;
    if (pdg == 11) return 2;
    if (pdg == -11) return 3;
    return 4;
  }
}  // namespace

namespace dd4hep {
  namespace sim {

    class G5SlabTraceAction : public Geant4SteppingAction {
      std::vector<std::string> m_regions{"ECalBarrelRegion", "ECalEndcapRegion"};
      std::string m_outDir{"."};
      int m_sampleEvery{32};
      int m_depth{2};

      ThreadState& state() {
        if (!t_state) {
          t_state = new ThreadState();
          char name[512];
          std::snprintf(name, sizeof(name), "%s/slab_%d_%ld.bin", m_outDir.c_str(), int(getpid()), long(gettid()));
          t_state->out = std::fopen(name, "wb");
          if (!t_state->out) traceFailed(name);
          Shared& s = shared();
          std::lock_guard<std::mutex> lk(s.mtx);
          s.states.push_back(t_state);
          s.outDir = m_outDir;
          s.pid = int(getpid());
        }
        return *t_state;
      }

      bool inRegion(ThreadState& ts, const G4LogicalVolume* lv) {
        auto it = ts.inRegion.find(lv);
        if (it != ts.inRegion.end()) return it->second;
        bool in = false;
        if (const G4Region* r = lv->GetRegion())
          for (const auto& n : m_regions) in = in || r->GetName() == n;
        ts.inRegion.emplace(lv, in);
        return in;
      }

      int containerId(ThreadState& ts, const G4NavigationHistory* h) {
        if (!h || int(h->GetDepth()) < m_depth) return -1;
        const auto key = std::make_pair(static_cast<const G4VPhysicalVolume*>(h->GetVolume(m_depth)), int(h->GetReplicaNo(m_depth)));
        auto it = ts.containers.find(key);
        if (it != ts.containers.end()) return it->second;
        Shared& s = shared();
        std::lock_guard<std::mutex> lk(s.mtx);
        auto g = s.containers.find(key);
        int id;
        if (g == s.containers.end()) {
          id = int(s.containerNames.size());
          s.containers.emplace(key, id);
          s.containerNames.push_back(key.first->GetName() + " " + std::to_string(key.second));
        } else {
          id = g->second;
        }
        ts.containers.emplace(key, id);
        return id;
      }

      int processId(ThreadState& ts, const G4VProcess* p) {
        auto it = ts.processes.find(p);
        if (it != ts.processes.end()) return it->second;
        const std::string name = p ? std::string(p->GetProcessName()) : std::string("none");
        Shared& s = shared();
        std::lock_guard<std::mutex> lk(s.mtx);
        auto g = s.processes.find(name);
        int id = g == s.processes.end() ? int(s.processes.size()) : g->second;
        if (g == s.processes.end()) s.processes.emplace(name, id);
        ts.processes.emplace(p, id);
        return id;
      }

      static int16_t copyAt(const G4NavigationHistory* h, int level) {
        return (h && int(h->GetDepth()) >= level) ? int16_t(h->GetReplicaNo(level)) : int16_t(-1);
      }

      // Called from the thread that owns ts, while the run is going.
      static void flush(ThreadState& ts) {
        writeRecords(ts.out, ts.buffer);
      }

    public:
      G5SlabTraceAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {
        declareProperty("Regions", m_regions);
        declareProperty("OutDir", m_outDir);
        declareProperty("SampleEvery", m_sampleEvery);
        declareProperty("ContainerDepth", m_depth);
        std::lock_guard<std::mutex> lk(shared().mtx);
        ++shared().users;
      }

      ~G5SlabTraceAction() override {
        Shared& s = shared();
        std::lock_guard<std::mutex> lk(s.mtx);
        if (--s.users == 0) s.finish();
      }

      void operator()(const G4Step* step, G4SteppingManager*) override {
        const G4StepPoint* pre = step->GetPreStepPoint();
        const G4VPhysicalVolume* pv = pre->GetPhysicalVolume();
        if (!pv) return;
        ThreadState& ts = state();
        if (!inRegion(ts, pv->GetLogicalVolume())) return;
        const G4Track* track = step->GetTrack();
        const G4StepPoint* post = step->GetPostStepPoint();
        const int part = particleCode(track->GetDefinition());
        Counter& c = ts.counts[part];
        ++c.steps;
        const bool boundary = post->GetStepStatus() == fGeomBoundary;
        const G4NavigationHistory* hpre = pre->GetTouchable() ? pre->GetTouchable()->GetHistory() : nullptr;
        const G4NavigationHistory* hpost = nullptr;
        int postId = -1, preId = -1;
        if (boundary) {
          ++c.boundary;
          const G4VPhysicalVolume* pvPost = post->GetPhysicalVolume();
          hpost = post->GetTouchable() ? post->GetTouchable()->GetHistory() : nullptr;
          preId = containerId(ts, hpre);
          postId = (pvPost && inRegion(ts, pvPost->GetLogicalVolume())) ? containerId(ts, hpost) : -1;
          if (postId != preId) ++c.changed;
        }
        if (m_sampleEvery <= 0 || track->GetTrackID() % m_sampleEvery != 0) return;
        if (!boundary) {
          preId = containerId(ts, hpre);
          postId = preId;
          hpost = hpre;
        }
        SlabRecord r{};
        const G4Event* ev = G4EventManager::GetEventManager()->GetConstCurrentEvent();
        r.event = ev ? ev->GetEventID() : -1;
        r.track = track->GetTrackID();
        r.parent = track->GetParentID();
        r.particle = int16_t(part);
        r.status = int8_t(post->GetStepStatus());
        r.process = int8_t(processId(ts, post->GetProcessDefinedStep()));
        r.preContainer = preId;
        r.postContainer = postId;
        r.preCopy3 = copyAt(hpre, m_depth + 1);
        r.preCopy4 = copyAt(hpre, m_depth + 2);
        r.postCopy3 = copyAt(hpost, m_depth + 1);
        r.postCopy4 = copyAt(hpost, m_depth + 2);
        G4ThreeVector p = pre->GetPosition(), d = pre->GetMomentumDirection(), q = post->GetPosition();
        if (hpre && int(hpre->GetDepth()) >= m_depth) {
          const G4AffineTransform& t = hpre->GetTransform(m_depth);
          p = t.TransformPoint(p);
          d = t.TransformAxis(d);
          q = t.TransformPoint(q);
        }
        for (int i = 0; i < 3; ++i) {
          r.pos[i] = float(p[i]);
          r.dir[i] = float(d[i]);
          r.post[i] = q[i];
        }
        r.length = float(step->GetStepLength());
        r.ekin = float(pre->GetKineticEnergy());
        ts.buffer.push_back(r);
        if (ts.buffer.size() >= 65536) flush(ts);
      }
    };

  }  // namespace sim
}  // namespace dd4hep

using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5SlabTraceAction)
