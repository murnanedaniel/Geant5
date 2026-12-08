// Step context log for the call-graph profile (bench/telemetry).
//
// perf samples carry a thread id and a CLOCK_MONOTONIC time stamp, but not the particle
// or the subdetector of the step they fall in. These three actions write, for every
// thread, a log of the moments when that context changes:
//
//   G5TagTrackAction  at the start of a track: (particle, subdetector of the track's
//                     first volume); at its end: "no track"
//   G5TagStepAction   at the end of a step: (particle, subdetector of the post-step
//                     point), which is the context of the next step
//   G5TagEventAction  at the start of an event: "no track"; at its end the log is flushed
//
// The step that ends in the stepping action ran in the context recorded before it, so a
// sample is charged to the last record at or before its time stamp. The subdetector is
// the daughter of the world that contains the point. A record is written only when the
// context changes, so the cost per step is one pointer comparison.
//
// Output, in the directory given by the property LogDir (or $G5_TAG_LOG):
//   tags_<pid>_<tid>.bin  records of 16 bytes: int64 monotonic ns, uint32 key, uint32 0
//                         key = particle id << 16 | subdetector id; 0xffffffff = no track
//   names_<pid>.txt       "P <id> <particle name>" and "S <id> <volume name>" lines
// The thread id is the kernel id (gettid), the one perf reports when the container shares
// the host's process id namespace (G5_RUN_ARGS="--pid=host --network=host").

#include <DDG4/Factories.h>
#include <DDG4/Geant4EventAction.h>
#include <DDG4/Geant4SteppingAction.h>
#include <DDG4/Geant4TrackingAction.h>

#include <G4ParticleDefinition.hh>
#include <G4Step.hh>
#include <G4StepPoint.hh>
#include <G4Track.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VTouchable.hh>

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <mutex>
#include <string>
#include <sys/syscall.h>
#include <unistd.h>
#include <unordered_map>

namespace {

  constexpr uint32_t kNoTrack = 0xffffffffu;

  struct TagGlobal {
    std::mutex mtx;
    std::string dir;
    FILE* names = nullptr;
    std::unordered_map<std::string, uint32_t> particles, volumes;

    void setDir(const std::string& d) {
      std::lock_guard<std::mutex> lk(mtx);
      if (!dir.empty()) return;
      dir = d;
      if (dir.empty()) {
        const char* e = std::getenv("G5_TAG_LOG");
        dir = e ? e : ".";
      }
    }
    FILE* namesFile() {
      // Caller holds the mutex.
      if (!names) {
        std::string p = dir + "/names_" + std::to_string(::getpid()) + ".txt";
        names = std::fopen(p.c_str(), "a");
      }
      return names;
    }
    uint32_t intern(std::unordered_map<std::string, uint32_t>& m, char kind, const std::string& name) {
      std::lock_guard<std::mutex> lk(mtx);
      auto it = m.find(name);
      if (it != m.end()) return it->second;
      uint32_t id = uint32_t(m.size());
      m.emplace(name, id);
      if (FILE* f = namesFile()) {
        std::fprintf(f, "%c %u %s\n", kind, id, name.c_str());
        std::fflush(f);
      }
      return id;
    }
  };

  TagGlobal& tagGlobal() {
    static TagGlobal g;
    return g;
  }

  struct TagThread {
    FILE* out = nullptr;
    uint32_t last = kNoTrack;
    uint32_t particle = 0;
    const G4ParticleDefinition* lastDef = nullptr;
    const G4VPhysicalVolume* lastTop = nullptr;
    uint32_t lastTopId = 0;
    std::unordered_map<const G4ParticleDefinition*, uint32_t> defs;
    std::unordered_map<const G4VPhysicalVolume*, uint32_t> tops;
    char buf[1 << 20];

    ~TagThread() {
      if (out) std::fclose(out);
    }
    void record(uint32_t key) {
      if (key == last) return;
      last = key;
      if (!out) {
        TagGlobal& g = tagGlobal();
        std::string p = g.dir + "/tags_" + std::to_string(::getpid()) + "_" + std::to_string(long(::syscall(SYS_gettid))) + ".bin";
        out = std::fopen(p.c_str(), "w");
        if (!out) return;
        std::setvbuf(out, buf, _IOFBF, sizeof(buf));
      }
      struct timespec ts {};
      clock_gettime(CLOCK_MONOTONIC, &ts);
      struct {
        int64_t t;
        uint32_t key;
        uint32_t pad;
      } r{int64_t(ts.tv_sec) * 1000000000LL + ts.tv_nsec, key, 0u};
      fwrite_unlocked(&r, sizeof(r), 1, out);
    }
    uint32_t particleId(const G4ParticleDefinition* def) {
      if (def == lastDef) return particle;
      auto it = defs.find(def);
      uint32_t id;
      if (it != defs.end()) id = it->second;
      else {
        id = tagGlobal().intern(tagGlobal().particles, 'P', def ? std::string(def->GetParticleName()) : std::string("unknown"));
        defs.emplace(def, id);
      }
      lastDef = def;
      particle = id;
      return id;
    }
    uint32_t topId(const G4VTouchable* touch) {
      if (!touch) return lastTopId;
      const int depth = touch->GetHistoryDepth();
      const G4VPhysicalVolume* top = depth >= 1 ? touch->GetVolume(depth - 1) : touch->GetVolume(0);
      if (top == lastTop) return lastTopId;
      auto it = tops.find(top);
      uint32_t id;
      if (it != tops.end()) id = it->second;
      else {
        id = tagGlobal().intern(tagGlobal().volumes, 'S', top ? std::string(top->GetName()) : std::string("none"));
        tops.emplace(top, id);
      }
      lastTop = top;
      lastTopId = id;
      return id;
    }
  };

  TagThread& tagThread() {
    thread_local TagThread t;
    return t;
  }

  inline uint32_t makeKey(uint32_t particle, uint32_t sub) { return ((particle & 0xffffu) << 16) | (sub & 0xffffu); }

}  // namespace

namespace dd4hep {
  namespace sim {

    class G5TagEventAction : public Geant4EventAction {
      std::string m_dir;

    public:
      G5TagEventAction(Geant4Context* ctx, const std::string& name) : Geant4EventAction(ctx, name) {
        declareProperty("LogDir", m_dir);
      }
      void begin(const G4Event*) override {
        tagGlobal().setDir(m_dir);
        tagThread().record(kNoTrack);
      }
      void end(const G4Event*) override {
        TagThread& t = tagThread();
        if (t.out) std::fflush(t.out);
      }
    };

    class G5TagTrackAction : public Geant4TrackingAction {
    public:
      G5TagTrackAction(Geant4Context* ctx, const std::string& name) : Geant4TrackingAction(ctx, name) {}
      void begin(const G4Track* track) override {
        TagThread& t = tagThread();
        const uint32_t p = t.particleId(track->GetDefinition());
        t.record(makeKey(p, t.topId(track->GetTouchable())));
      }
      void end(const G4Track*) override { tagThread().record(kNoTrack); }
    };

    class G5TagStepAction : public Geant4SteppingAction {
    public:
      G5TagStepAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {}
      void operator()(const G4Step* step, G4SteppingManager*) override {
        const G4StepPoint* post = step->GetPostStepPoint();
        if (!post->GetPhysicalVolume()) return;
        TagThread& t = tagThread();
        t.record(makeKey(t.particle, t.topId(post->GetTouchable())));
      }
    };

  }  // namespace sim
}  // namespace dd4hep

using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5TagEventAction)
DECLARE_GEANT4ACTION(G5TagTrackAction)
DECLARE_GEANT4ACTION(G5TagStepAction)
