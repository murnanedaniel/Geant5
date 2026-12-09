// Geant5 benchmark plugin for DDG4.
//
// Five actions, attached by stack/ddsim_golden.py:
//   G5BenchEventAction  per-event wall and CPU time, primaries, tracks, steps, memory
//   G5BenchTrackAction  tracks by particle type and creator process
//   G5BenchStepAction   steps and time by volume, particle type, physics process, energy
//   G5BenchRunAction    writes everything to one JSON file at the end of the run
//   G5KillCaloAction    kill test (issue 1): stops every track that enters a calorimeter
//                       envelope, and counts what was stopped and what reached the muon system
//   G5SuspendTestAction test of truth bookkeeping: suspends every N-th secondary once (fSuspendAndWait)
//   G5TimeCutAction     neutron study (docs/benchmarks/neutrons.md): stops neutrons, or all tracks, after a
//                       global time, and neutrons below a kinetic energy
//
// How time is attributed. The stepping action reads the CPU time-stamp counter when it
// is entered and when it returns. The time between the return of the previous call and
// the entry of this call is charged to this step. That interval holds everything Geant4
// did for the step: physics, navigation, field propagation, the sensitive detector, and,
// for the first step of a track, the track's set-up. The profiler's own work is outside
// the interval. What the stepping action cannot see (event set-up, the end-of-event work
// of the particle handler, output writing, input reading) is reported per event as the
// difference between the event cycle time and the sum over steps.
//
// The event action alone costs nothing per step and is safe to attach to timing runs.
// The stepping action slows the run and is for cost maps only.
//
// All state is kept per thread and merged under a mutex at the end of each event, so the
// plugin works for the serial run manager and for any number of worker threads.

#include <DDG4/Factories.h>
#include <DDG4/Geant4EventAction.h>
#include <DDG4/Geant4RunAction.h>
#include <DDG4/Geant4SteppingAction.h>
#include <DDG4/Geant4TrackingAction.h>

#include <G4Event.hh>
#include <G4LogicalVolume.hh>
#include <G4Material.hh>
#include <G4Neutron.hh>
#include <G4Region.hh>
#include <DDG4/Geant4StackingAction.h>
#include <G4StackManager.hh>
#include <cfloat>
#include <set>
#include <G4RegionStore.hh>
#include <G4EventManager.hh>
#include <G4ParticleDefinition.hh>
#include <G4PrimaryVertex.hh>
#include <G4Run.hh>
#include <G4Step.hh>
#include <G4StepPoint.hh>
#include <G4Threading.hh>
#include <G4Track.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VProcess.hh>
#include <G4VSensitiveDetector.hh>
#include <G4TouchableHistory.hh>

#include <atomic>
#include <chrono>
#include <dlfcn.h>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <ctime>
#include <fstream>
#include <mutex>
#include <string>
#include <unordered_map>
#include <vector>
#include <x86intrin.h>

namespace {

  using Clock = std::chrono::steady_clock;

  double threadCpuSeconds() {
    struct timespec ts {};
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts);
    return double(ts.tv_sec) + 1e-9 * double(ts.tv_nsec);
  }

  double processCpuSeconds() {
    struct timespec ts {};
    clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &ts);
    return double(ts.tv_sec) + 1e-9 * double(ts.tv_nsec);
  }

  // The allocation counter of bench/telemetry, when it is preloaded, samples call stacks
  // only from the start of the event loop on. This tells it where the loop starts; the
  // analysis cuts the samples to the loop with the time stamps written here.
  void markEventLoop(int on) {
    using Fn = void (*)(int);
    static Fn fn = reinterpret_cast<Fn>(dlsym(RTLD_DEFAULT, "g5malloc_event_loop"));
    if (fn) fn(on);
  }

  void readRssKb(long& rss, long& hwm) {
    rss = hwm = 0;
    std::ifstream in("/proc/self/status");
    std::string line;
    while (std::getline(in, line)) {
      if (line.rfind("VmRSS:", 0) == 0) rss = std::atol(line.c_str() + 6);
      else if (line.rfind("VmHWM:", 0) == 0) hwm = std::atol(line.c_str() + 6);
    }
  }

  struct Cell {
    uint64_t steps = 0;
    uint64_t ticks = 0;
    double length_mm = 0;
    double edep_mev = 0;
  };

  struct TrackCell {
    uint64_t tracks = 0;
    double ekin_mev = 0;
  };

  struct EventRec {
    int event = -1;
    int thread = 0;
    uint64_t primaries = 0;
    uint64_t tracks = 0;
    uint64_t steps = 0;
    uint64_t step_ticks = 0;
    double wall_s = 0;        // begin of event action to end of event action
    double cpu_s = 0;         // same interval, thread CPU time
    double cycle_wall_s = 0;  // previous end of event on this thread to this one
    double cycle_cpu_s = 0;
    double edep_mev = 0;
    long rss_kb = 0;
    long hwm_kb = 0;
  };

  // Energy bins: decades of pre-step kinetic energy, 1 keV to 100 GeV.
  constexpr int kNumEnergyBins = 10;
  const char* const kEnergyBinNames[kNumEnergyBins] = {
      "<1keV", "1-10keV", "10-100keV", "0.1-1MeV", "1-10MeV",
      "10-100MeV", "0.1-1GeV", "1-10GeV", "10-100GeV", ">100GeV"};

  inline int energyBin(double ekin_mev) {
    if (ekin_mev < 1e-3) return 0;
    int b = int(std::floor(std::log10(ekin_mev))) + 4;
    return b < 1 ? 1 : (b > kNumEnergyBins - 1 ? kNumEnergyBins - 1 : b);
  }

  // Time bins: decades of pre-step global time, 1 ns to 1 s. Filled only with the time
  // profile on (g5_bench_time_profile), in a table of its own keyed by region, particle,
  // time bin and energy bin.
  constexpr int kNumTimeBins = 11;
  const char* const kTimeBinNames[kNumTimeBins] = {
      "<1ns", "1-10ns", "10-100ns", "0.1-1us", "1-10us", "10-100us",
      "0.1-1ms", "1-10ms", "10-100ms", "0.1-1s", ">1s"};

  inline int timeBin(double t_ns) {
    if (!(t_ns >= 1.0)) return 0;
    int b = int(std::floor(std::log10(t_ns))) + 1;
    return b > kNumTimeBins - 1 ? kNumTimeBins - 1 : b;
  }

  std::atomic<bool> g_timeProfile{false};

  struct Names {
    std::vector<std::string> list;
    std::unordered_map<std::string, uint32_t> ids;
    uint32_t intern(const std::string& s) {
      auto it = ids.find(s);
      if (it != ids.end()) return it->second;
      uint32_t id = uint32_t(list.size());
      list.push_back(s);
      ids.emplace(s, id);
      return id;
    }
  };

  struct Global {
    std::mutex mtx;
    std::string output;
    Names regions, particles, processes;
    std::unordered_map<uint64_t, Cell> cells;
    std::unordered_map<uint64_t, Cell> timeCells;
    std::unordered_map<uint64_t, TrackCell> tracks;
    // Kill test: key (volume name id << 32 | particle id), separate maps for tracks stopped at a
    // calorimeter envelope and for tracks that entered the muon system.
    Names killVolumes;
    std::unordered_map<uint64_t, TrackCell> kills, muonEntries;
    bool killActive = false;
    std::vector<EventRec> events;
    bool started = false;
    bool stepProfile = false;
    Clock::time_point firstBegin{}, lastEnd{};
    double cpuFirstBegin = 0, cpuLastEnd = 0;
    double calibTicks = 0, calibSeconds = 0;
    int runEnds = 0;

    void write();
  };

  Global& global() {
    static Global g;
    return g;
  }

  struct ThreadState {
    std::unordered_map<uint64_t, Cell> cells;
    std::unordered_map<uint64_t, Cell> timeCells;
    std::unordered_map<uint64_t, TrackCell> tracks;
    std::unordered_map<uint64_t, uint32_t> volumeCache;
    std::unordered_map<const G4VProcess*, uint32_t> processCache;
    std::unordered_map<const G4ParticleDefinition*, uint32_t> particleCache;
    std::unordered_map<uint64_t, TrackCell> kills, muonEntries;
    // Kill test: world daughter -> (0 other, 1 calorimeter, 2 muon system) and its name id.
    std::unordered_map<const G4VPhysicalVolume*, std::pair<int, uint32_t>> topClass;
    uint64_t lastTsc = 0;
    uint64_t evSteps = 0, evTracks = 0, evTicks = 0;
    double evEdep = 0;
    Clock::time_point evBegin{}, prevEnd{};
    double evCpuBegin = 0, prevCpuEnd = 0;
    uint64_t evTscBegin = 0;
    bool havePrev = false;
  };

  ThreadState& threadState() {
    thread_local ThreadState s;
    return s;
  }

  inline uint64_t cellKey(uint32_t region, uint32_t particle, uint32_t process, int ebin) {
    return (uint64_t(region) << 32) | (uint64_t(particle) << 16) | (uint64_t(process) << 4) | uint64_t(ebin);
  }

  uint32_t particleId(ThreadState& ts, const G4ParticleDefinition* def) {
    auto it = ts.particleCache.find(def);
    if (it != ts.particleCache.end()) return it->second;
    // Nuclei beyond the light ions are grouped, otherwise the table has one row per isotope.
    std::string name = def ? std::string(def->GetParticleName()) : std::string("unknown");
    if (def && def->GetParticleType() == "nucleus" && def->GetAtomicMass() > 4) name = "ion";
    uint32_t id;
    {
      std::lock_guard<std::mutex> lk(global().mtx);
      id = global().particles.intern(name);
    }
    ts.particleCache.emplace(def, id);
    return id;
  }

  uint32_t processId(ThreadState& ts, const G4VProcess* proc) {
    auto it = ts.processCache.find(proc);
    if (it != ts.processCache.end()) return it->second;
    std::string name = proc ? std::string(proc->GetProcessName()) : std::string("primary");
    uint32_t id;
    {
      std::lock_guard<std::mutex> lk(global().mtx);
      id = global().processes.intern(name);
    }
    ts.processCache.emplace(proc, id);
    return id;
  }

  // A region is the daughter of the world that contains the step, the material of the
  // volume the step is in, and whether that volume is sensitive.
  uint32_t regionId(ThreadState& ts, const G4StepPoint* pre) {
    const G4VTouchable* touch = pre->GetTouchable();
    const G4VPhysicalVolume* pv = pre->GetPhysicalVolume();
    const G4LogicalVolume* lv = pv ? pv->GetLogicalVolume() : nullptr;
    const G4VPhysicalVolume* top = nullptr;
    if (touch) {
      int depth = touch->GetHistoryDepth();
      top = depth >= 1 ? touch->GetVolume(depth - 1) : touch->GetVolume(0);
    }
    const uint64_t key = (reinterpret_cast<uint64_t>(lv) * 11400714819323198485ULL) ^ reinterpret_cast<uint64_t>(top);
    auto it = ts.volumeCache.find(key);
    if (it != ts.volumeCache.end()) return it->second;
    std::string name = top ? std::string(top->GetName()) : std::string("none");
    name += "|";
    name += (lv && lv->GetMaterial()) ? std::string(lv->GetMaterial()->GetName()) : std::string("none");
    name += (lv && lv->GetSensitiveDetector()) ? "|sensitive" : "|passive";
    uint32_t id;
    {
      std::lock_guard<std::mutex> lk(global().mtx);
      id = global().regions.intern(name);
    }
    ts.volumeCache.emplace(key, id);
    return id;
  }

  std::string jsonString(const std::string& s) {
    std::string o = "\"";
    for (char c : s) {
      if (c == '"' || c == '\\') { o += '\\'; o += c; }
      else if (static_cast<unsigned char>(c) < 0x20) o += ' ';
      else o += c;
    }
    o += "\"";
    return o;
  }

  void Global::write() {
    // Caller holds the mutex.
    if (output.empty()) return;
    const std::string tmp = output + ".tmp";
    FILE* f = std::fopen(tmp.c_str(), "w");
    if (!f) return;
    const double ticksPerSecond = calibSeconds > 0 ? calibTicks / calibSeconds : 0.0;
    long rss = 0, hwm = 0;
    readRssKb(rss, hwm);
    std::fprintf(f, "{\n");
    std::fprintf(f, "  \"schema\": \"geant5-bench-plugin/1\",\n");
    std::fprintf(f, "  \"n_events\": %zu,\n", events.size());
    std::fprintf(f, "  \"step_profile\": %s,\n", stepProfile ? "true" : "false");
    std::fprintf(f, "  \"event_loop_wall_s\": %.6f,\n", std::chrono::duration<double>(lastEnd - firstBegin).count());
    std::fprintf(f, "  \"event_loop_process_cpu_s\": %.6f,\n", cpuLastEnd - cpuFirstBegin);
    // CLOCK_MONOTONIC seconds, to cut a perf profile down to the event loop.
    std::fprintf(f, "  \"first_begin_monotonic_s\": %.6f,\n",
                 std::chrono::duration<double>(firstBegin.time_since_epoch()).count());
    std::fprintf(f, "  \"last_end_monotonic_s\": %.6f,\n",
                 std::chrono::duration<double>(lastEnd.time_since_epoch()).count());
    std::fprintf(f, "  \"ticks_per_second\": %.1f,\n", ticksPerSecond);
    std::fprintf(f, "  \"process_rss_kb\": %ld,\n  \"process_hwm_kb\": %ld,\n", rss, hwm);
    std::fprintf(f, "  \"energy_bins\": [");
    for (int i = 0; i < kNumEnergyBins; ++i) std::fprintf(f, "%s\"%s\"", i ? ", " : "", kEnergyBinNames[i]);
    std::fprintf(f, "],\n");
    auto dumpNames = [&](const char* key, const Names& n) {
      std::fprintf(f, "  \"%s\": [", key);
      for (size_t i = 0; i < n.list.size(); ++i) std::fprintf(f, "%s%s", i ? ", " : "", jsonString(n.list[i]).c_str());
      std::fprintf(f, "],\n");
    };
    dumpNames("regions", regions);
    dumpNames("particles", particles);
    dumpNames("processes", processes);
    std::fprintf(f, "  \"events\": [\n");
    for (size_t i = 0; i < events.size(); ++i) {
      const EventRec& e = events[i];
      std::fprintf(f,
                   "    {\"event\": %d, \"thread\": %d, \"primaries\": %llu, \"tracks\": %llu, \"steps\": %llu, "
                   "\"step_ticks\": %llu, \"wall_s\": %.6f, \"cpu_s\": %.6f, \"cycle_wall_s\": %.6f, "
                   "\"cycle_cpu_s\": %.6f, \"edep_mev\": %.3f, \"rss_kb\": %ld, \"hwm_kb\": %ld}%s\n",
                   e.event, e.thread, (unsigned long long)e.primaries, (unsigned long long)e.tracks,
                   (unsigned long long)e.steps, (unsigned long long)e.step_ticks, e.wall_s, e.cpu_s, e.cycle_wall_s,
                   e.cycle_cpu_s, e.edep_mev, e.rss_kb, e.hwm_kb, i + 1 < events.size() ? "," : "");
    }
    std::fprintf(f, "  ],\n");
    // Columns: region, particle, process, energy bin, steps, ticks, length_mm, edep_mev
    std::fprintf(f, "  \"step_cells_columns\": [\"region\", \"particle\", \"process\", \"energy_bin\", \"steps\", \"ticks\", \"length_mm\", \"edep_mev\"],\n");
    std::fprintf(f, "  \"step_cells\": [\n");
    size_t n = 0;
    for (const auto& kv : cells) {
      const uint64_t k = kv.first;
      const Cell& c = kv.second;
      std::fprintf(f, "    [%u, %u, %u, %u, %llu, %llu, %.6g, %.6g]%s\n", unsigned(k >> 32), unsigned((k >> 16) & 0xffff),
                   unsigned((k >> 4) & 0xfff), unsigned(k & 0xf), (unsigned long long)c.steps,
                   (unsigned long long)c.ticks, c.length_mm, c.edep_mev, ++n < cells.size() ? "," : "");
    }
    std::fprintf(f, "  ],\n");
    if (g_timeProfile.load()) {
      std::fprintf(f, "  \"time_bins\": [");
      for (int i = 0; i < kNumTimeBins; ++i) std::fprintf(f, "%s\"%s\"", i ? ", " : "", kTimeBinNames[i]);
      std::fprintf(f, "],\n");
      std::fprintf(f, "  \"time_cells_columns\": [\"region\", \"particle\", \"time_bin\", \"energy_bin\", \"steps\", \"ticks\", \"length_mm\", \"edep_mev\"],\n");
      std::fprintf(f, "  \"time_cells\": [\n");
      n = 0;
      for (const auto& kv : timeCells) {
        const uint64_t k = kv.first;
        const Cell& c = kv.second;
        std::fprintf(f, "    [%u, %u, %u, %u, %llu, %llu, %.6g, %.6g]%s\n", unsigned(k >> 32), unsigned((k >> 16) & 0xffff),
                     unsigned((k >> 4) & 0xfff), unsigned(k & 0xf), (unsigned long long)c.steps,
                     (unsigned long long)c.ticks, c.length_mm, c.edep_mev, ++n < timeCells.size() ? "," : "");
      }
      std::fprintf(f, "  ],\n");
    }
    // Columns: particle, creator process, tracks, summed kinetic energy at creation
    std::fprintf(f, "  \"track_cells_columns\": [\"particle\", \"creator_process\", \"tracks\", \"ekin_mev\"],\n");
    std::fprintf(f, "  \"track_cells\": [\n");
    n = 0;
    for (const auto& kv : tracks) {
      std::fprintf(f, "    [%u, %u, %llu, %.6g]%s\n", unsigned(kv.first >> 32), unsigned(kv.first & 0xffffffff),
                   (unsigned long long)kv.second.tracks, kv.second.ekin_mev, ++n < tracks.size() ? "," : "");
    }
    std::fprintf(f, "  ],\n");
    dumpNames("kill_volumes", killVolumes);
    std::fprintf(f, "  \"kill_active\": %s,\n", killActive ? "true" : "false");
    // Columns: volume (kill_volumes), particle, tracks, summed kinetic energy at the boundary
    auto dumpKill = [&](const char* key, const std::unordered_map<uint64_t, TrackCell>& m, bool last) {
      std::fprintf(f, "  \"%s\": [\n", key);
      size_t k = 0;
      for (const auto& kv : m)
        std::fprintf(f, "    [%u, %u, %llu, %.6g]%s\n", unsigned(kv.first >> 32), unsigned(kv.first & 0xffffffff),
                     (unsigned long long)kv.second.tracks, kv.second.ekin_mev, ++k < m.size() ? "," : "");
      std::fprintf(f, "  ]%s\n", last ? "" : ",");
    };
    dumpKill("killed_tracks", kills, false);
    dumpKill("muon_entries", muonEntries, true);
    std::fprintf(f, "}\n");
    std::fclose(f);
    std::rename(tmp.c_str(), output.c_str());
  }

}  // namespace

// Switches the time table on; called by stack/ddsim_golden.py (--profile-time) before the run.
extern "C" void g5_bench_time_profile(int on) { g_timeProfile.store(on != 0); }

namespace dd4hep {
  namespace sim {

    class G5BenchEventAction : public Geant4EventAction {
    public:
      G5BenchEventAction(Geant4Context* ctx, const std::string& name) : Geant4EventAction(ctx, name) {}

      void begin(const G4Event*) override {
        ThreadState& ts = threadState();
        ts.evSteps = ts.evTracks = ts.evTicks = 0;
        ts.evEdep = 0;
        ts.evBegin = Clock::now();
        ts.evCpuBegin = threadCpuSeconds();
        Global& g = global();
        {
          std::lock_guard<std::mutex> lk(g.mtx);
          if (!g.started) {
            g.started = true;
            g.firstBegin = ts.evBegin;
            g.cpuFirstBegin = processCpuSeconds();
            markEventLoop(1);
          }
        }
        ts.evTscBegin = __rdtsc();
        ts.lastTsc = ts.evTscBegin;
      }

      void end(const G4Event* event) override {
        const uint64_t tscEnd = __rdtsc();
        ThreadState& ts = threadState();
        const Clock::time_point now = Clock::now();
        const double cpu = threadCpuSeconds();
        EventRec r;
        r.event = event->GetEventID();
        r.thread = G4Threading::G4GetThreadId();
        for (int i = 0; i < event->GetNumberOfPrimaryVertex(); ++i)
          if (const G4PrimaryVertex* v = event->GetPrimaryVertex(i)) r.primaries += v->GetNumberOfParticle();
        r.tracks = ts.evTracks;
        r.steps = ts.evSteps;
        r.step_ticks = ts.evTicks;
        r.edep_mev = ts.evEdep;
        r.wall_s = std::chrono::duration<double>(now - ts.evBegin).count();
        r.cpu_s = cpu - ts.evCpuBegin;
        r.cycle_wall_s = ts.havePrev ? std::chrono::duration<double>(now - ts.prevEnd).count() : r.wall_s;
        r.cycle_cpu_s = ts.havePrev ? cpu - ts.prevCpuEnd : r.cpu_s;
        ts.prevEnd = now;
        ts.prevCpuEnd = cpu;
        ts.havePrev = true;
        readRssKb(r.rss_kb, r.hwm_kb);

        Global& g = global();
        std::lock_guard<std::mutex> lk(g.mtx);
        g.lastEnd = now;
        g.cpuLastEnd = processCpuSeconds();
        g.calibTicks += double(tscEnd - ts.evTscBegin);
        g.calibSeconds += r.wall_s;
        g.events.push_back(r);
        for (const auto& kv : ts.cells) {
          Cell& c = g.cells[kv.first];
          c.steps += kv.second.steps;
          c.ticks += kv.second.ticks;
          c.length_mm += kv.second.length_mm;
          c.edep_mev += kv.second.edep_mev;
        }
        ts.cells.clear();
        for (const auto& kv : ts.timeCells) {
          Cell& c = g.timeCells[kv.first];
          c.steps += kv.second.steps;
          c.ticks += kv.second.ticks;
          c.length_mm += kv.second.length_mm;
          c.edep_mev += kv.second.edep_mev;
        }
        ts.timeCells.clear();
        for (const auto& kv : ts.tracks) {
          TrackCell& c = g.tracks[kv.first];
          c.tracks += kv.second.tracks;
          c.ekin_mev += kv.second.ekin_mev;
        }
        ts.tracks.clear();
        for (const auto& kv : ts.kills) {
          TrackCell& c = g.kills[kv.first];
          c.tracks += kv.second.tracks;
          c.ekin_mev += kv.second.ekin_mev;
        }
        ts.kills.clear();
        for (const auto& kv : ts.muonEntries) {
          TrackCell& c = g.muonEntries[kv.first];
          c.tracks += kv.second.tracks;
          c.ekin_mev += kv.second.ekin_mev;
        }
        ts.muonEntries.clear();
      }
    };

    class G5BenchTrackAction : public Geant4TrackingAction {
    public:
      G5BenchTrackAction(Geant4Context* ctx, const std::string& name) : Geant4TrackingAction(ctx, name) {}

      void begin(const G4Track* track) override {
        ThreadState& ts = threadState();
        ++ts.evTracks;
        const uint32_t part = particleId(ts, track->GetDefinition());
        const uint32_t proc = processId(ts, track->GetCreatorProcess());
        TrackCell& c = ts.tracks[(uint64_t(part) << 32) | proc];
        ++c.tracks;
        c.ekin_mev += track->GetKineticEnergy();
      }
    };

    class G5BenchStepAction : public Geant4SteppingAction {
    public:
      G5BenchStepAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {
        std::lock_guard<std::mutex> lk(global().mtx);
        global().stepProfile = true;
      }

      void operator()(const G4Step* step, G4SteppingManager*) override {
        const uint64_t enter = __rdtsc();
        ThreadState& ts = threadState();
        const uint64_t dt = enter - ts.lastTsc;
        const G4Track* track = step->GetTrack();
        const G4StepPoint* pre = step->GetPreStepPoint();
        const G4StepPoint* post = step->GetPostStepPoint();
        const uint32_t region = regionId(ts, pre);
        const uint32_t part = particleId(ts, track->GetDefinition());
        const uint32_t proc = processId(ts, post->GetProcessDefinedStep());
        const double edep = step->GetTotalEnergyDeposit();
        Cell& c = ts.cells[cellKey(region, part, proc, energyBin(pre->GetKineticEnergy()))];
        ++c.steps;
        c.ticks += dt;
        c.length_mm += step->GetStepLength();
        c.edep_mev += edep;
        if (g_timeProfile.load(std::memory_order_relaxed)) {
          const uint64_t key = (uint64_t(region) << 32) | (uint64_t(part & 0xffff) << 16) |
                               (uint64_t(timeBin(pre->GetGlobalTime())) << 4) | uint64_t(energyBin(pre->GetKineticEnergy()));
          Cell& t = ts.timeCells[key];
          ++t.steps;
          t.ticks += dt;
          t.length_mm += step->GetStepLength();
          t.edep_mev += edep;
        }
        ++ts.evSteps;
        ts.evTicks += dt;
        ts.evEdep += edep;
        ts.lastTsc = __rdtsc();
      }
    };


    // Kill test of issue 1. A track is stopped (fStopAndKill) at the end of the step that
    // takes it onto the boundary of a calorimeter envelope, that is a daughter of the world
    // whose name contains one of KillPatterns (default ECal and HCal). The step that reaches
    // the boundary is simulated in full and belongs to the volume it started in, so no step
    // and no hit is made inside the calorimeters. A track whose first step starts inside an
    // envelope (a secondary made on the boundary) is stopped as well. Tracks that enter a
    // daughter of the world whose name starts with MuonPattern are counted, not stopped.
    // Only steps that end on a geometry boundary and first steps are looked at, so the action
    // costs little per step.
    class G5KillCaloAction : public Geant4SteppingAction {
      std::vector<std::string> m_patterns{"ECal", "HCal"};
      std::string m_muon{"MuonSpectrometer"};

      static const G4VPhysicalVolume* topVolume(const G4VTouchable* touch) {
        if (!touch) return nullptr;
        const int depth = touch->GetHistoryDepth();
        if (depth < 1) return nullptr;  // the world itself
        return touch->GetVolume(depth - 1);
      }

      std::pair<int, uint32_t> classify(ThreadState& ts, const G4VPhysicalVolume* top) {
        auto it = ts.topClass.find(top);
        if (it != ts.topClass.end()) return it->second;
        const std::string name = top->GetName();
        int cls = 0;
        for (const auto& p : m_patterns)
          if (name.find(p) != std::string::npos) cls = 1;
        if (cls == 0 && name.rfind(m_muon, 0) == 0) cls = 2;
        uint32_t id;
        {
          std::lock_guard<std::mutex> lk(global().mtx);
          id = global().killVolumes.intern(name);
        }
        auto r = std::make_pair(cls, id);
        ts.topClass.emplace(top, r);
        return r;
      }

    public:
      G5KillCaloAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {
        declareProperty("KillPatterns", m_patterns);
        declareProperty("MuonPattern", m_muon);
        std::lock_guard<std::mutex> lk(global().mtx);
        global().killActive = true;
      }

      void operator()(const G4Step* step, G4SteppingManager*) override {
        G4Track* track = step->GetTrack();
        if (track->GetTrackStatus() == fStopAndKill) return;
        const G4StepPoint* post = step->GetPostStepPoint();
        const G4VPhysicalVolume* top = nullptr;
        if (post->GetStepStatus() == fGeomBoundary) top = topVolume(post->GetTouchable());
        if (!top && track->GetCurrentStepNumber() == 1) {
          const G4VPhysicalVolume* t0 = topVolume(step->GetPreStepPoint()->GetTouchable());
          if (t0 && classify(threadState(), t0).first == 1) top = t0;
        }
        if (!top) return;
        ThreadState& ts = threadState();
        const auto cls = classify(ts, top);
        if (cls.first == 0) return;
        const uint32_t part = particleId(ts, track->GetDefinition());
        TrackCell& c = (cls.first == 1 ? ts.kills : ts.muonEntries)[(uint64_t(cls.second) << 32) | part];
        ++c.tracks;
        c.ekin_mev += post->GetKineticEnergy();
        if (cls.first == 1) track->SetTrackStatus(fStopAndKill);
      }
    };

    // Neutron study (docs/benchmarks/neutrons.md). A track is stopped at the end of the first step whose
    // post-step point meets a condition:
    //   NeutronTime (ns)  a neutron later than this global time. This is what G4NeutronKiller does with
    //                     /physics_engine/neutron/timeLimit (stock FTFP_BERT: 10 microseconds).
    //   NeutronEkin (MeV) a neutron below this kinetic energy (/physics_engine/neutron/energyLimit).
    //   AllTime (ns)      any track later than this global time, together with the secondaries of that step.
    //   RetardedTime (ns) any track whose retarded time t - |x|/c at the post-step point is later than this,
    //                     with the secondaries of that step. The retarded time is the time after a particle
    //                     flying straight from the origin at the speed of light would reach x; it never
    //                     decreases along a track or from a track to its secondaries.
    //   CaloRetardedTime (ns) with CaloRegions: the retarded-time limit inside these regions instead.
    // A value of 0 switches a condition off. With Regions set, a track is stopped only where the post-step
    // volume belongs to one of these detector regions. The kinetic energy of a stopped track is not deposited.
    class G5TimeCutAction : public Geant4SteppingAction {
      double m_neutronTime{0}, m_neutronEkin{0}, m_allTime{0}, m_retarded{0}, m_caloRetarded{0};
      std::vector<std::string> m_regions, m_caloRegions;
      const G4ParticleDefinition* m_neutron{nullptr};
      struct Totals { std::atomic<long> neutrons{0}, others{0}; std::atomic<double> ekin{0}; };
      static Totals& totals() { static Totals t; return t; }

    public:
      G5TimeCutAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {
        declareProperty("NeutronTime", m_neutronTime);
        declareProperty("NeutronEkin", m_neutronEkin);
        declareProperty("AllTime", m_allTime);
        declareProperty("Regions", m_regions);
        declareProperty("RetardedTime", m_retarded);
        declareProperty("CaloRetardedTime", m_caloRetarded);
        declareProperty("CaloRegions", m_caloRegions);
      }
      static bool named(const G4StepPoint* p, const std::vector<std::string>& names) {
        const G4VPhysicalVolume* pv = p->GetPhysicalVolume();
        const G4Region* region = pv ? pv->GetLogicalVolume()->GetRegion() : nullptr;
        if (!region) return false;
        for (const auto& r : names)
          if (region->GetName() == r) return true;
        return false;
      }
      ~G5TimeCutAction() override {
        std::printf("G5_TIME_CUT neutron_time_ns=%g neutron_ekin_mev=%g all_time_ns=%g regions=%zu stopped_neutrons=%ld "
                    "stopped_others=%ld stopped_ekin_mev=%.6g\n", m_neutronTime, m_neutronEkin, m_allTime, m_regions.size(),
                    totals().neutrons.load(), totals().others.load(), totals().ekin.load());
      }
      void operator()(const G4Step* step, G4SteppingManager*) override {
        G4Track* track = step->GetTrack();
        if (track->GetTrackStatus() != fAlive) return;
        const G4StepPoint* post = step->GetPostStepPoint();
        const double t = post->GetGlobalTime();
        if (!m_neutron) m_neutron = G4Neutron::Definition();
        const bool neutron = track->GetDefinition() == m_neutron;
        bool all = m_allTime > 0 && t > m_allTime;
        if (!all && m_retarded > 0) {
          const double limit = (!m_caloRegions.empty() && named(post, m_caloRegions)) ? m_caloRetarded : m_retarded;
          all = t - post->GetPosition().mag() / CLHEP::c_light > limit;
        }
        if (!all && !(neutron && ((m_neutronTime > 0 && t > m_neutronTime) ||
                                  (m_neutronEkin > 0 && post->GetKineticEnergy() < m_neutronEkin))))
          return;
        if (!m_regions.empty()) {
          const G4VPhysicalVolume* pv = post->GetPhysicalVolume();
          const G4Region* region = pv ? pv->GetLogicalVolume()->GetRegion() : nullptr;
          if (!region) return;
          bool in = false;
          for (const auto& r : m_regions)
            if (region->GetName() == r) in = true;
          if (!in) return;
        }
        track->SetTrackStatus(all ? fKillTrackAndSecondaries : fStopAndKill);
        (neutron ? totals().neutrons : totals().others).fetch_add(1, std::memory_order_relaxed);
        double e = totals().ekin.load(std::memory_order_relaxed);
        while (!totals().ekin.compare_exchange_weak(e, e + post->GetKineticEnergy(), std::memory_order_relaxed)) {}
      }
    };

    // Shadow of retarded-time rules on unmodified transport (docs/benchmarks/neutrons.md). It changes nothing.
    // For each rule it marks where the rule would stop a track (the post-step point of the first step past the
    // rule's limit, as G5TimeCutAction does it with RetardedTime), marks the secondaries of that step and of
    // every later step, follows the marked tracks and their descendants, and counts:
    //   the energy deposits in sensitive volumes after the marks, and among them those that the readout would
    //   accept under its own time rule: tracker, t - r/c below each window (25, 50, 100, 150 ns) and with no
    //   window; calorimeter, DDCaloDigi with SimpleTimingCut, -1 < t - (r/300 mm/ns - 0.1 ns) < 10 ns;
    //   the CPU time of the steps after the marks (time stamp counter between successive steps).
    // t and r are the time and position DD4hep gives a hit contribution: post-step time, step mid-point.
    // Rules: G<W>, every track at retarded time W; R<W>, W outside the calorimeter regions and Wc inside;
    // C, Wc inside the calorimeter regions only.
    class G5RetardedShadowAction : public Geant4SteppingAction {
    public:
      static constexpr int kRules = 9, kCols = 9;
      // Columns: tracker hits accepted with no window, within 25, 50, 100, 150 ns; calorimeter contributions
      // accepted (count, energy MeV); calorimeter contributions all (count, energy MeV).
    private:
      double m_caloWindow{10.5};
      std::vector<std::string> m_caloRegions{"ECalBarrelRegion", "ECalEndcapRegion", "HCalBarrelRegion", "HCalEndcapRegion"};
      double m_limit[kRules][2];  // [rule][0 outside, 1 inside calorimeter regions]
      const char* m_ruleName[kRules] = {"G25", "G50", "G100", "G150", "R25", "R50", "R100", "R150", "C"};
      struct Totals {
        std::atomic<double> total[kCols]{}, lost[kRules][kCols]{};
        std::atomic<unsigned long long> ticks{0}, lostTicks[kRules]{}, neutronTicks{0}, lostNeutronTicks[kRules]{};
        std::atomic<long> steps{0}, lostSteps[kRules]{}, lostTracks[kRules]{};
      };
      static Totals& totals() { static Totals t; return t; }
      static void add(std::atomic<double>& a, double v) {
        double e = a.load(std::memory_order_relaxed);
        while (!a.compare_exchange_weak(e, e + v, std::memory_order_relaxed)) {}
      }
      // Per thread: the marks of the current track and of secondaries not yet tracked.
      struct ThreadState {
        const G4Track* current{nullptr};
        uint16_t flags{0};
        std::unordered_map<const G4Track*, uint16_t> pending;
        int event{-1};
        unsigned long long last{0};
        std::set<const G4Region*> calo;
        bool init{false};
      };
      static ThreadState& ts() { static thread_local ThreadState s; return s; }

    public:
      G5RetardedShadowAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {
        declareProperty("CaloWindow", m_caloWindow);
        declareProperty("CaloRegions", m_caloRegions);
      }
      ~G5RetardedShadowAction() override {
        const Totals& t = totals();
        std::printf("G5_SHADOW_TOTAL steps=%ld ticks=%llu neutron_ticks=%llu calo_window=%g", t.steps.load(), t.ticks.load(),
                    t.neutronTicks.load(), m_caloWindow);
        for (int c = 0; c < kCols; ++c) std::printf(" c%d=%.9g", c, t.total[c].load());
        std::printf("\n");
        for (int r = 0; r < kRules; ++r) {
          std::printf("G5_SHADOW rule=%s lost_steps=%ld lost_tracks=%ld lost_ticks=%llu lost_neutron_ticks=%llu", m_ruleName[r],
                      t.lostSteps[r].load(), t.lostTracks[r].load(), t.lostTicks[r].load(), t.lostNeutronTicks[r].load());
          for (int c = 0; c < kCols; ++c) std::printf(" c%d=%.9g", c, t.lost[r][c].load());
          std::printf("\n");
        }
      }
      void operator()(const G4Step* step, G4SteppingManager*) override {
        ThreadState& s = ts();
        Totals& t = totals();
        const unsigned long long now = __rdtsc();
        const unsigned long long dt = s.last ? now - s.last : 0;
        s.last = now;
        if (!s.init) {
          s.init = true;
          for (const auto& n : m_caloRegions)
            if (const G4Region* reg = G4RegionStore::GetInstance()->GetRegion(n, false)) s.calo.insert(reg);
          const double w[4] = {25, 50, 100, 150};
          for (int i = 0; i < 4; ++i) {
            m_limit[i][0] = m_limit[i][1] = w[i];
            m_limit[4 + i][0] = w[i]; m_limit[4 + i][1] = m_caloWindow;
          }
          m_limit[8][0] = DBL_MAX; m_limit[8][1] = m_caloWindow;
        }
        const G4Event* ev = G4EventManager::GetEventManager()->GetConstCurrentEvent();
        const int evid = ev ? ev->GetEventID() : -1;
        if (evid != s.event) { s.event = evid; s.pending.clear(); s.current = nullptr; }
        const G4Track* track = step->GetTrack();
        if (track != s.current || track->GetCurrentStepNumber() == 1) {
          s.current = track;
          auto it = s.pending.find(track);
          s.flags = it == s.pending.end() ? 0 : it->second;
          if (it != s.pending.end()) s.pending.erase(it);
          for (int r = 0; r < kRules; ++r)
            if (s.flags & (1u << r)) t.lostTracks[r].fetch_add(1, std::memory_order_relaxed);
        }
        const bool neutron = track->GetDefinition() == G4Neutron::Definition();
        const uint16_t before = s.flags;
        t.steps.fetch_add(1, std::memory_order_relaxed);
        t.ticks.fetch_add(dt, std::memory_order_relaxed);
        if (neutron) t.neutronTicks.fetch_add(dt, std::memory_order_relaxed);
        // Deposit and its acceptance.
        const G4StepPoint* pre = step->GetPreStepPoint();
        const G4StepPoint* post = step->GetPostStepPoint();
        double cols[kCols] = {0, 0, 0, 0, 0, 0, 0, 0, 0};
        const double edep = step->GetTotalEnergyDeposit();
        const G4VPhysicalVolume* prePV = pre->GetPhysicalVolume();
        if (edep > 0 && prePV && prePV->GetLogicalVolume()->GetSensitiveDetector()) {
          const double tns = post->GetGlobalTime() / CLHEP::ns;
          const double rmm = (0.5 * (pre->GetPosition() + post->GetPosition())).mag() / CLHEP::mm;
          if (s.calo.count(prePV->GetLogicalVolume()->GetRegion())) {
            const double tc = tns - (rmm / 300.0 - 0.1);
            if (tc > -1.0 && tc < 10.0) { cols[5] = 1; cols[6] = edep / CLHEP::MeV; }
            cols[7] = 1; cols[8] = edep / CLHEP::MeV;
          } else {
            const double tr = tns - rmm / (CLHEP::c_light / (CLHEP::mm / CLHEP::ns));
            cols[0] = 1;
            const double w[4] = {25, 50, 100, 150};
            for (int i = 0; i < 4; ++i) cols[1 + i] = tr < w[i] ? 1 : 0;
          }
          for (int c = 0; c < kCols; ++c)
            if (cols[c] != 0) add(t.total[c], cols[c]);
        }
        for (int r = 0; r < kRules; ++r) {
          if (!(before & (1u << r))) continue;
          t.lostSteps[r].fetch_add(1, std::memory_order_relaxed);
          t.lostTicks[r].fetch_add(dt, std::memory_order_relaxed);
          if (neutron) t.lostNeutronTicks[r].fetch_add(dt, std::memory_order_relaxed);
          for (int c = 0; c < kCols; ++c)
            if (cols[c] != 0) add(t.lost[r][c], cols[c]);
        }
        // Marks set at this post-step point.
        const G4VPhysicalVolume* postPV = post->GetPhysicalVolume();
        const G4VPhysicalVolume* where = postPV ? postPV : prePV;
        const bool inCalo = where && s.calo.count(where->GetLogicalVolume()->GetRegion());
        const double tret = (post->GetGlobalTime() - post->GetPosition().mag() / CLHEP::c_light) / CLHEP::ns;
        uint16_t after = before;
        for (int r = 0; r < kRules; ++r)
          if (tret > m_limit[r][inCalo ? 1 : 0]) after |= uint16_t(1u << r);
        s.flags = after;
        if (after)
          if (const std::vector<const G4Track*>* sec = step->GetSecondaryInCurrentStep())
            for (const G4Track* x : *sec) s.pending[x] = after;
      }
    };

    // Deferral of late tracks (docs/benchmarks/neutrons.md). A track whose retarded time t - |x|/c passes
    // Limit (ns) is, with Mode 0, suspended to the waiting stack and tracked after every prompt track of the
    // event; with Mode 1, stopped. New tracks born past the limit go to the waiting stack (Mode 0) or are
    // dropped (Mode 1). Prompt transport is the same in both modes, random numbers included, so the prompt
    // hits of the two modes are the same; Mode 0 then tracks the late part, Mode 1 does not.
    // G5DeferStepAction and G5DeferStackAction must be given the same Limit and Mode.
    struct DeferCounts { std::atomic<long> deferred{0}, born{0}; };
    inline DeferCounts& deferCounts() { static DeferCounts c; return c; }
    inline double retardedNs(const G4ThreeVector& x, double t) { return (t - x.mag() / CLHEP::c_light) / CLHEP::ns; }

    class G5DeferStepAction : public Geant4SteppingAction {
      double m_limit{0};
      int m_mode{0};
    public:
      G5DeferStepAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {
        declareProperty("Limit", m_limit);
        declareProperty("Mode", m_mode);
      }
      ~G5DeferStepAction() override {
        std::printf("G5_DEFER limit_ns=%g mode=%d stopped_tracks=%ld late_new_tracks=%ld\n", m_limit, m_mode,
                    deferCounts().deferred.load(), deferCounts().born.load());
      }
      void operator()(const G4Step* step, G4SteppingManager*) override {
        G4Track* track = step->GetTrack();
        if (track->GetTrackStatus() != fAlive) return;
        const G4StepPoint* post = step->GetPostStepPoint();
        if (retardedNs(post->GetPosition(), post->GetGlobalTime()) <= m_limit) return;
        track->SetTrackStatus(m_mode == 0 ? fSuspendAndWait : fStopAndKill);
        deferCounts().deferred.fetch_add(1, std::memory_order_relaxed);
      }
    };

    class G5DeferStackAction : public Geant4StackingAction {
      double m_limit{0};
      int m_mode{0};
    public:
      G5DeferStackAction(Geant4Context* ctx, const std::string& name) : Geant4StackingAction(ctx, name) {
        declareProperty("Limit", m_limit);
        declareProperty("Mode", m_mode);
      }
      TrackClassification classifyNewTrack(G4StackManager*, const G4Track* track) override {
        if (retardedNs(track->GetPosition(), track->GetGlobalTime()) <= m_limit) return TrackClassification();
        if (track->GetTrackStatus() != fSuspendAndWait) deferCounts().born.fetch_add(1, std::memory_order_relaxed);
        return TrackClassification(m_mode == 0 ? fWaiting : fKill);
      }
    };

    // Test of truth bookkeeping with resumed tracks, not a physics run: every N-th secondary
    // track (track id divisible by N) is suspended with fSuspendAndWait after its first step,
    // once. Geant4 then tracks all other tracks, its own secondaries among them, before it
    // resumes the track. A resumed track continues its step count, so the first-step
    // condition suspends each track at most once.
    class G5SuspendTestAction : public Geant4SteppingAction {
      int m_every{50};
      static std::atomic<long>& suspended() { static std::atomic<long> n{0}; return n; }

    public:
      G5SuspendTestAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {
        declareProperty("Every", m_every);
      }
      ~G5SuspendTestAction() override {
        std::printf("G5_SUSPEND_TEST every=%d suspended=%ld\n", m_every, suspended().load());
      }
      void operator()(const G4Step* step, G4SteppingManager*) override {
        G4Track* track = step->GetTrack();
        if (m_every <= 0 || track->GetParentID() == 0 || track->GetCurrentStepNumber() != 1) return;
        if (track->GetTrackStatus() != fAlive || track->GetTrackID() % m_every != 0) return;
        track->SetTrackStatus(fSuspendAndWait);
        ++suspended();
      }
    };

    class G5BenchRunAction : public Geant4RunAction {
      std::string m_output;

    public:
      G5BenchRunAction(Geant4Context* ctx, const std::string& name) : Geant4RunAction(ctx, name) {
        declareProperty("OutputJson", m_output);
      }

      void end(const G4Run*) override {
        Global& g = global();
        std::lock_guard<std::mutex> lk(g.mtx);
        if (!m_output.empty()) g.output = m_output;
        ++g.runEnds;
        g.write();
      }
    };

  }  // namespace sim
}  // namespace dd4hep

using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5BenchEventAction)
DECLARE_GEANT4ACTION(G5BenchTrackAction)
DECLARE_GEANT4ACTION(G5BenchStepAction)
DECLARE_GEANT4ACTION(G5BenchRunAction)
DECLARE_GEANT4ACTION(G5KillCaloAction)
DECLARE_GEANT4ACTION(G5SuspendTestAction)
DECLARE_GEANT4ACTION(G5TimeCutAction)
DECLARE_GEANT4ACTION(G5RetardedShadowAction)
DECLARE_GEANT4ACTION(G5DeferStepAction)
DECLARE_GEANT4ACTION(G5DeferStackAction)
