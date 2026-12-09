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
    // A value of 0 switches a condition off. With Regions set, a track is stopped only where the post-step
    // volume belongs to one of these detector regions. The kinetic energy of a stopped track is not deposited.
    class G5TimeCutAction : public Geant4SteppingAction {
      double m_neutronTime{0}, m_neutronEkin{0}, m_allTime{0};
      std::vector<std::string> m_regions;
      const G4ParticleDefinition* m_neutron{nullptr};
      struct Totals { std::atomic<long> neutrons{0}, others{0}; std::atomic<double> ekin{0}; };
      static Totals& totals() { static Totals t; return t; }

    public:
      G5TimeCutAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {
        declareProperty("NeutronTime", m_neutronTime);
        declareProperty("NeutronEkin", m_neutronEkin);
        declareProperty("AllTime", m_allTime);
        declareProperty("Regions", m_regions);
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
        const bool all = m_allTime > 0 && t > m_allTime;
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
