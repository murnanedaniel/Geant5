// Tracking manager for e- and e+ with a leaner step loop (docs/ideas.md, X25). Stage one: the navigator is the stock one.
//
// The loop does what G4TrackingManager and G4SteppingManager do: the same calls that change a state or draw a random
// number, in the same order, so that the output is equal bit for bit. Left out per step are only calls whose result is
// known beforehand:
//   - the step length of multiple scattering and of Transportation as discrete processes: always DBL_MAX, the second forced;
//   - G4StepLimiter and G4UserSpecialCuts in a volume without user limits: both return DBL_MAX;
//   - the electro-nuclear process below kNuclear, where G4ElectroNuclearCrossSection is exactly zero (the set-up checks this for
//     every material), but only once the process itself has found zero. G4HadronicProcess computes the cross section again
//     only after a loss of energy of some size: a track that comes from above kNuclear keeps a positive value for a while
//     below it and can still interact. A track that starts below kNuclear computes it at its first step and gets zero;
//   - an electromagnetic process (single Coulomb scattering) below the activation limit of all its models: the same;
//   - the second of two G4Step::UpdateTrack calls without a change in between, and the verbose and regional hooks.
// For both processes the condition is the same: the track started below the limit, or the process has returned DBL_MAX below it.
// The energy of an e- or e+ never rises along the track, so a process that is left out once stays out until the track ends;
// the run stops with an error if it does not. The next track starts with fresh counters (StartTracking).
// Steps at rest are made by the stock G4SteppingManager. The set-up stops the run with an error for a process list of another shape.
//
// Mode Shadow is Lean plus a comparison that changes nothing (docs/ideas.md, X23): for every step that starts in an ECal slab it
// computes the safety and the distance to the boundary from the solid of the slab alone, and the next volume from the slab table,
// and counts how often Transportation got the same bits from the navigator. Classes: 1 first step of the track, 2 the step
// before ended on a boundary, 4 start within 1e-9 mm of the surface.
//
// Mode Census is Lean plus counts that change nothing (Astra 6.3, ideas 3 and 5): per step path the number of steps and the
// time-stamp ticks of the step, and how far the decisions of the step are from a tie. A path is what the manager sees: particle,
// calorimeter (a region with ECal or HCal in its name), step status, the process that defined the step, the discrete processes asked, boundary, secondaries, survival,
// first step and the energy above 100 MeV. Ties: the shortest against the second shortest proposal of the discrete processes and
// ionisation; the step against the safety; the end of a step limited by geometry against the proposal of physics; the position of
// the energy before and after the step in the bins of the range table of ionisation.
//
// Mode Stock is the same manager with the stock step, for comparison. With a trace directory every step writes its
// length, its safety, the next volume and a hash of the track, the step and the random engine.

#include <DDG4/Factories.h>

#include <CLHEP/Units/SystemOfUnits.h>
#include <G4DynamicParticle.hh>
#include <G4AffineTransform.hh>
#include <G4Electron.hh>
#include <G4Event.hh>
#include <G4EventManager.hh>
#include <G4GeometryTolerance.hh>
#include <G4HadronicProcess.hh>
#include <G4LogicalVolume.hh>
#include <G4Material.hh>
#include <G4Positron.hh>
#include <G4ProcessManager.hh>
#include <G4ProcessVector.hh>
#include <G4Region.hh>
#include <G4RegionStore.hh>
#include <G4StackManager.hh>
#include <G4Step.hh>
#include <G4StepLimiter.hh>
#include <G4SteppingManager.hh>
#include <G4Track.hh>
#include <G4TrackingManager.hh>
#include <G4Transportation.hh>
#include <G4eBremsstrahlung.hh>
#include <G4eIonisation.hh>
#include <G4eMultipleScattering.hh>
#include <G4ParticleChangeForLoss.hh>
#include <G4ParticleChangeForMSC.hh>
#include <G4ParticleChangeForTransport.hh>
#include <G4NavigationHistory.hh>
#include <G4VSolid.hh>
#include <G4VTouchable.hh>
#include <G4UserLimits.hh>
#include <G4UserSpecialCuts.hh>
#include <G4UserSteppingAction.hh>
#include <G4UserTrackingAction.hh>
#include <G4VEmModel.hh>
#include <G4VEmProcess.hh>
#include <G4VMultipleScattering.hh>
#include <G4VMscModel.hh>
#include <G4EmParameters.hh>
#include <G4VEnergyLossProcess.hh>
#include <G4PhysicsVector.hh>
#include <G4PhysicsTable.hh>
#include <G4MaterialCutsCouple.hh>
#include <G4VParticleChange.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VPhysicsConstructor.hh>
#include <G4VSensitiveDetector.hh>
#include <G4VTrackingManager.hh>
#include <Randomize.hh>

#include <atomic>
#include <chrono>
#include <unordered_map>
#include <unistd.h>
#include <x86intrin.h>
#include <cfloat>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <typeinfo>
#include <string>
#include <unordered_map>
#include <vector>
#include <x86intrin.h>

struct G5SlabInfo { int axis, u, w; double half, a, b, h; const G4LogicalVolume *below, *above; };
bool g5_slab_info(const G4LogicalVolume* lv, G5SlabInfo& info);   // Geant5SlabWalk.cpp

namespace {
  enum Mode { Stock = 0, Lean = 1, Shadow = 2, Census = 3, Direct = 4 };   // Direct: Lean, with direct calls in the steps of e- that pass its guards
  struct Settings { int mode = Lean; std::string trace, programmes, fault; long faultStep = 0; };
  Settings& settings() { static Settings s; return s; }

  constexpr double kNuclear = 100 * CLHEP::MeV;   // G4ElectroNuclearCrossSection: zero up to here

  void fail(const char* code, const std::string& what) { G4Exception("G5ElectronManager", code, FatalException, what.c_str()); }

  // Shadow: per class the number of steps and of equal and unequal answers
  enum Metric { Steps = 0, SafetyOk, SafetyBad, Limited, DistanceOk, DistanceBad, EndOk, EndBad, PlaneExit, NextOk, NextBad, NoNeighbour, SafetyAbove, NoCrossing, AlsoCrossing, NextNoCrossing, NMetric };
  struct ShadowCounts {
    std::atomic<long> n[8][NMetric]{}, ecal{0}, slab{0}, printed[3]{};
    std::atomic<double> worst[3]{};
    void miss(int which, int cls, double got, double want, double extra) {
      double d = std::abs(got - want), w = worst[which].load();
      while (d > w && !worst[which].compare_exchange_weak(w, d)) {}
      if (printed[which].fetch_add(1) < 12)
        std::printf("G5_SLAB_SHADOW_MISS %s class=%d navigator=%.17g slab=%.17g difference=%.3g other=%.17g\n", which == 0 ? "safety" : which == 1 ? "distance" : "end", cls, got, want, got - want, extra);
    }
    void report() const {
      static const char* const name[NMetric] = {"steps", "safety_equal", "safety_differs", "limited_by_geometry", "distance_equal", "distance_differs", "end_equal", "end_differs",
                                                "plane_exits", "next_equal", "next_differs", "no_neighbour",
                                                "safety_navigator_larger", "limited_without_crossing", "crossing_not_limited", "next_differs_without_crossing"};
      std::printf("G5_SLAB_SHADOW steps_in_ecal=%ld in_slab=%ld worst_safety=%.3g worst_distance=%.3g worst_end=%.3g\n", ecal.load(), slab.load(), worst[0].load(), worst[1].load(), worst[2].load());
      for (int c = 0; c < 8; ++c) {
        if (!n[c][Steps]) continue;
        std::printf("G5_SLAB_SHADOW class=%d", c);
        for (int m = 0; m < NMetric; ++m) std::printf(" %s=%ld", name[m], n[c][m].load());
        std::printf("\n");
      }
    }
  };
  ShadowCounts& shadowCounts() { static ShadowCounts s; return s; }

  // Census: one per thread, kept until the end of the process and summed there
  enum Tie { TieCompetition = 0, TieSafety, TieGeometry, TieBinBefore, TieBinAfter, NTie };
  constexpr int kBuckets = 20;   // 0: exact tie, 1: below 1e-17, k: [1e(k-18), 1e(k-17)), 19: from 1e1
  struct CensusPath { long steps = 0; long long ticks = 0; };
  struct CensusData {
    std::unordered_map<std::uint64_t, CensusPath> paths;
    long ties[NTie][kBuckets]{}, single = 0, unknownGeometry = 0;
    long lookups[6]{};   // steps checked, DEDX twice, inverse range twice, inverse range three times, end mean free path twice, no lookup shared
    void tie(int what, double m) {
      int b = 0;
      if (m > 0) b = std::max(1, std::min(kBuckets - 1, int(std::floor(std::log10(m))) + 18));
      ++ties[what][b];
    }
  };
  struct CensusAll {
    std::mutex m;
    std::vector<CensusData*> all;
    CensusData* make() { std::lock_guard<std::mutex> l(m); all.push_back(new CensusData); return all.back(); }
    void report() {
      CensusData s;
      for (CensusData* d : all) {
        for (auto& [k, p] : d->paths) { s.paths[k].steps += p.steps; s.paths[k].ticks += p.ticks; }
        for (int i = 0; i < NTie; ++i) for (int b = 0; b < kBuckets; ++b) s.ties[i][b] += d->ties[i][b];
        s.single += d->single; s.unknownGeometry += d->unknownGeometry;
        for (int i = 0; i < 6; ++i) s.lookups[i] += d->lookups[i];
      }
      for (auto& [k, p] : s.paths)
        std::printf("G5_EM_CENSUS path kind=%d region=%d status=%d defined_by=%d asked=0x%x boundary=%d secondaries=%d alive=%d first=%d high=%d steps=%ld ticks=%lld\n",
                    int(k & 1), int(k >> 1 & 3), int(k >> 3 & 15), int(k >> 7 & 4095), unsigned(k >> 19 & 255), int(k >> 27 & 1), int(k >> 28 & 1), int(k >> 29 & 1), int(k >> 30 & 1), int(k >> 31 & 1), p.steps, p.ticks);
      static const char* const name[NTie] = {"competition", "safety", "geometry", "bin_before", "bin_after"};
      for (int i = 0; i < NTie; ++i) {
        std::printf("G5_EM_CENSUS tie %s", name[i]);
        for (int b = 0; b < kBuckets; ++b) std::printf(" %ld", s.ties[i][b]);
        std::printf("\n");
      }
      std::printf("G5_EM_CENSUS single_proposal=%ld geometry_not_known=%ld\n", s.single, s.unknownGeometry);
      std::printf("G5_EM_CENSUS lookups steps=%ld dedx_twice=%ld inverse_range_twice=%ld inverse_range_three_times=%ld end_mean_free_path_twice=%ld none_shared=%ld\n",
                  s.lookups[0], s.lookups[1], s.lookups[2], s.lookups[3], s.lookups[4], s.lookups[5]);
    }
  };
  CensusAll& censusAll() { static CensusAll c; return c; }
  // Position of log(E) in the bins of a log vector, as G4PhysicsVector::LogBin computes it (protected members read through member pointers)
  struct BinPeek : G4PhysicsVector {
    static double position(const G4PhysicsVector* v, double loge) { return (loge - v->*(&BinPeek::logemin)) * v->*(&BinPeek::invdBin); }
    static double width(const G4PhysicsVector* v) { return 1.0 / v->*(&BinPeek::invdBin); }
  };

  // With --electron-trace: how often the traced steps reach the cases a replay test has to cover, and the fault put in (G5_TRACE_FAULT)
  enum Cover { CoverSteps = 0, CoverPositron, CoverAtRest, CoverAnnihilation, CoverWorld, CoverBelowNuclear, CoverUserLimits, CoverBoundary, CoverBrem, CoverIoni, CoverMsc, CoverSecondaries, CoverFault, NCover };
  struct Coverage {
    std::atomic<long> n[NCover]{};
    void report() const {
      static const char* const name[NCover] = {"steps", "positron", "at_rest", "annihilation", "world_exit", "crossed_100MeV", "user_limits", "boundary", "eBrem", "eIoni", "msc",
                                               "with_secondaries", "faults_applied"};
      std::printf("G5_TRACE_COVERAGE");
      for (int i = 0; i < NCover; ++i) std::printf(" %s=%ld", name[i], n[i].load());
      std::printf("\n");
    }
  };
  Coverage& coverage() { static Coverage c; return c; }

  struct Counters {
    std::atomic<long> tracks[2]{}, steps[2]{}, rest[2]{}, asked[2]{}, left[2]{}, direct{};
    std::atomic<bool> used{false};
    Counters() { shadowCounts(); censusAll(); coverage(); }   // made first, so that they still exist in the destructor
    ~Counters() {
      if (!used) return;
      const char* name[2] = {"e-", "e+"};
      for (int i = 0; i < 2; ++i)
        std::printf("G5_ELECTRON_MANAGER %s mode=%s tracks=%ld steps=%ld steps_at_rest=%ld step_lengths_asked=%ld left_out=%ld\n", name[i],
                    settings().mode == Lean ? "lean" : settings().mode == Shadow ? "shadow" : settings().mode == Census ? "census" : settings().mode == Direct ? "direct" : "stock", tracks[i].load(), steps[i].load(), rest[i].load(), asked[i].load(), left[i].load());
      if (settings().mode == Shadow) shadowCounts().report();
      if (settings().mode == Census) censusAll().report();
      if (settings().mode == Direct) std::printf("G5_ELECTRON_MANAGER e- direct_steps=%ld\n", direct.load());
      if (!settings().trace.empty()) coverage().report();
    }
  };
  Counters& counters() { static Counters c; return c; }

  // Mode Census with --electron-programmes DIR (docs/benchmarks/shower_programmes.md): recurring step sequences of e- and e+ in the lean loop, and the parts
  // of a step, with the time-stamp counter. Changes nothing. A sequence is up to 16 steps of one track, from its start or the end of the
  // sequence before; each step is coded by particle, material-cuts couple, how the step ended, the process that ended it, the number of
  // secondaries (up to 15) and the status of the track after it. Events with an even id store sequences ("train"), odd ones are "test".
  // At the exit of the process, per thread and particle: <DIR>/prog_<pid>_<n>.bin, records of 40 bytes
  //   uint64 hash, uint32 steps, uint32 flags (1: every step in a calorimeter region), uint32 train count, uint32 test count,
  //   double train ticks, double test ticks
  // and a line G5_PROGRAMMES with the totals and the parts of a step (one step in sixteen):
  //   discrete step lengths, continuous step lengths with the geometry, continuous changes, relocation, discrete change, the rest.
  inline std::uint64_t tick() { _mm_lfence(); const std::uint64_t t = __rdtsc(); _mm_lfence(); return t; }
  constexpr int kChunk = 16, kParts = 6;
  struct ProgEntry { std::uint32_t steps = 0, flags = 0, train = 0, test = 0; double tTrain = 0, tTest = 0; };
  struct Prog {
    int kind = 0;
    std::unordered_map<std::uint64_t, ProgEntry> map;
    std::vector<signed char> calo;                       // by logical volume instance: in a calorimeter region
    std::vector<const G4VProcess*> procs;
    std::uint64_t h = 0; int n = 0; bool allCalo = true; double ticks = 0;
    bool train = true; int event = -1; long events[2] = {};
    double part[kParts] = {}, partSteps = 0, steps[2] = {}, stepTicks[2] = {}, restTicks[2] = {}, empty = 0, emptyPairs = 0;
    long sampled = 0;
    void flush() {
      if (n == 0) return;
      ProgEntry& e = map[h ^ std::uint64_t(n) << 56];
      e.steps = std::uint32_t(n); e.flags = allCalo ? 1 : 0;
      if (train) { ++e.train; e.tTrain += ticks; } else { ++e.test; e.tTest += ticks; }
      h = 1469598103934665603UL; n = 0; allCalo = true; ticks = 0;
    }
  };
  struct ProgRegistry {
    std::mutex mtx;
    std::vector<Prog*> all;
    double hz = 0;
    ~ProgRegistry() {
      if (all.empty()) return;
      const std::string dir = settings().programmes;
      int k = 0;
      for (Prog* p : all) {
        p->flush();
        const std::string f = dir + "/prog_" + std::to_string(::getpid()) + "_" + std::to_string(k++) + ".bin";
        FILE* out = std::fopen(f.c_str(), "wb");
        if (!out) { std::printf("G5_PROGRAMMES cannot write %s\n", f.c_str()); continue; }
        for (const auto& [hash, e] : p->map) {
          struct { std::uint64_t h; std::uint32_t s, f, a, b; double ta, tb; } r{hash, e.steps, e.flags, e.train, e.test, e.tTrain, e.tTest};
          static_assert(sizeof r == 40);
          std::fwrite(&r, sizeof r, 1, out);
        }
        std::fclose(out);
        std::printf("G5_PROGRAMMES %s file=%s sequences=%zu events_train=%ld events_test=%ld steps_train=%.0f steps_test=%.0f step_ticks_train=%.6g "
                    "step_ticks_test=%.6g rest_ticks_train=%.6g rest_ticks_test=%.6g tsc_hz=%.6g empty_ticks=%.6g empty_pairs=%.0f sampled_steps=%.0f parts=%.6g,%.6g,%.6g,%.6g,%.6g,%.6g\n",
                    p->kind ? "e+" : "e-", f.c_str(), p->map.size(), p->events[0], p->events[1], p->steps[0], p->steps[1], p->stepTicks[0], p->stepTicks[1],
                    p->restTicks[0], p->restTicks[1], hz, p->empty, p->emptyPairs, p->partSteps, p->part[0], p->part[1], p->part[2], p->part[3], p->part[4], p->part[5]);
      }
      std::fflush(stdout);
    }
  };
  ProgRegistry& progs() { static ProgRegistry r; return r; }

  struct Record { std::uint64_t track; double length, safety; std::uint32_t step; std::int32_t volume; std::uint64_t hash; };
  struct Hash {
    std::uint64_t h = 1469598103934665603UL;
    void word(std::uint64_t x) { h = (h ^ x) * 1099511628211UL; h ^= h >> 29; }
    void add(double x) { std::uint64_t u; std::memcpy(&u, &x, 8); word(u); }
    void add(const G4ThreeVector& v) { add(v.x()); add(v.y()); add(v.z()); }
  };

  class G5ElectronManager : public G4VTrackingManager {
    struct Discrete {
      G4VProcess* process;
      double from;        // left out below this energy
      bool limits;        // acts only in a volume with user limits
      bool out;           // left out in this track because of the energy
    };
    const int m_kind;     // 0 e-, 1 e+
    bool m_ready = false, m_atRest = false;
    double m_tolerance = 0;
    std::vector<Discrete> m_discrete;     // in the order of the step-length calls, without those that never propose one
    std::vector<G4VProcess*> m_lengthAlong, m_doAlong;
    G4VProcess* m_transport = nullptr;
    FILE* m_trace = nullptr;
    long m_traced = 0;                    // e- steps traced by this thread until the fault, for G5_TRACE_FAULT
    bool m_faulted = false;
    // Mode Direct (e- only): the classes of the processes are known, so their functions are called without the virtual table.
    enum Kind { KOther = 0, KMsc, KIoni, KBrem, KTransport };
    bool m_direct = false;
    std::vector<int> m_alongKind, m_doKind;                  // kinds of m_lengthAlong and m_doAlong
    std::vector<std::size_t> m_eligible, m_other;            // indices in m_discrete: eBrem and eIoni; the others, which have to be left out
    std::vector<int> m_discreteKind;                         // kinds of m_discrete
    G4VParticleChange* m_change[5] = {};                     // the particle change of each kind, as the process set it up
    long m_asked = 0, m_left = 0, m_directSteps = 0;
    CensusData* m_census = nullptr;       // mode Census
    G4VEnergyLossProcess* m_ionisation = nullptr;
    double m_dtrl = 0, m_linLoss = 0, m_lowest = 0;   // census: msc model dtrl, linear loss limit, lowest energy of e- and e+
    const G4Region* m_lastRegion = nullptr;
    int m_lastRegionCode = 0;
    Prog* m_prog = nullptr;               // mode Census with --electron-programmes
    std::uint64_t m_t[kParts + 1] = {};
    bool m_sample = false;

  public:
    explicit G5ElectronManager(int kind) : m_kind(kind) {}
    ~G5ElectronManager() override { if (m_trace && std::fclose(m_trace) != 0) fail("g5e004", "cannot close the trace"); }

    void PreparePhysicsTable(const G4ParticleDefinition& part) override { tables(part, true); }
    void BuildPhysicsTable(const G4ParticleDefinition& part) override { tables(part, false); }

    // G4EventManager::DoProcessing and G4TrackingManager::ProcessOneTrack.
    void HandOverOneTrack(G4Track* track) override {
      G4EventManager* em = G4EventManager::GetEventManager();
      G4TrackingManager* tm = em->GetTrackingManager();
      G4SteppingManager* sm = tm->GetSteppingManager();
      G4ProcessManager* pm = track->GetDefinition()->GetProcessManager();
      if (!m_ready) {
        setup(pm);
        if (settings().mode == Census && !settings().programmes.empty()) {
          ProgRegistry& r = progs();
          std::lock_guard<std::mutex> lk(r.mtx);
          m_prog = new Prog;
          m_prog->kind = m_kind;
          r.all.push_back(m_prog);
          if (r.hz == 0) {
            const auto c0 = std::chrono::steady_clock::now();
            const std::uint64_t t0 = tick();
            while (std::chrono::steady_clock::now() - c0 < std::chrono::milliseconds(50)) {}
            r.hz = double(tick() - t0) / std::chrono::duration<double>(std::chrono::steady_clock::now() - c0).count();
          }
        }
      }
      G4TrackVector* secondaries = tm->GimmeSecondaries();
      for (G4Track* s : *secondaries) delete s;
      secondaries->clear();
      sm->SetInitialStep(track);
      G4UserTrackingAction* ta = em->GetUserTrackingAction();
      if (ta) ta->PreUserTrackingAction(track);
      sm->GetProcessNumber();
      G4Step* step = sm->GetStep();
      track->SetStep(step);
      pm->StartTracking(track);
      const double start = track->GetKineticEnergy();
      for (Discrete& d : m_discrete) d.out = start < d.from;
      const bool lean = settings().mode != Stock, shadow = settings().mode == Shadow, census = settings().mode == Census;
      if (census && m_census == nullptr) m_census = censusAll().make();
      if (m_prog) {
        const int ev = em->GetConstCurrentEvent()->GetEventID();
        if (ev != m_prog->event) { m_prog->event = ev; ++m_prog->events[ev & 1]; }
        m_prog->train = (ev & 1) == 0;
        m_prog->h = 1469598103934665603UL; m_prog->n = 0; m_prog->allCalo = true; m_prog->ticks = 0;
      }
      G4UserSteppingAction* action = sm->GetUserAction();
      double previous = 0;
      long steps = 0, rest = 0;
      m_asked = m_left = m_directSteps = 0;
      while (true) {
        const G4TrackStatus status = track->GetTrackStatus();
        if (status != fAlive && status != fStopButAlive) break;
        track->IncrementCurrentStepNumber();
        ++steps;
        if (m_prog && lean && status == fAlive) {
          const std::size_t before = secondaries->size();
          const G4MaterialCutsCouple* couple = track->GetNextTouchable() && track->GetNextTouchable()->GetVolume()
                                                   ? track->GetNextTouchable()->GetVolume()->GetLogicalVolume()->GetMaterialCutsCouple() : nullptr;
          const G4LogicalVolume* lv = track->GetNextTouchable() && track->GetNextTouchable()->GetVolume() ? track->GetNextTouchable()->GetVolume()->GetLogicalVolume() : nullptr;
          m_sample = (m_prog->sampled++ & 15) == 0;
          const std::uint64_t t0 = tick();
          m_t[0] = t0;
          previous = make<false, true>(track, step, secondaries, action, previous);
          const std::uint64_t t1 = tick();
          code(track, step, couple, lv, secondaries->size() - before, double(t1 - t0));
        } else if (lean && status == fAlive) {
          previous = shadow ? make<true>(track, step, secondaries, action, previous)
                   : census ? make<false, true>(track, step, secondaries, action, previous)
                   : m_direct ? make<false, false, true>(track, step, secondaries, action, previous) : make<false>(track, step, secondaries, action, previous);
        } else {
          const std::uint64_t t0 = m_prog ? tick() : 0;
          sm->Stepping();
          rest += status == fStopButAlive;
          if (m_prog) { m_prog->flush(); m_prog->restTicks[m_prog->train ? 0 : 1] += double(tick() - t0); }
        }
        if (m_trace) {
          if (!settings().fault.empty() && m_kind == 0 && !m_faulted && ++m_traced >= settings().faultStep) m_faulted = fault(track);
          trace(em, track, step);
        }
      }
      if (m_prog) m_prog->flush();
      pm->EndTracking();
      if (ta) ta->PostUserTrackingAction(track);
      Counters& c = counters();
      c.tracks[m_kind].fetch_add(1, std::memory_order_relaxed);
      c.steps[m_kind].fetch_add(steps, std::memory_order_relaxed);
      c.rest[m_kind].fetch_add(rest, std::memory_order_relaxed);
      c.asked[m_kind].fetch_add(m_asked, std::memory_order_relaxed);
      c.left[m_kind].fetch_add(m_left, std::memory_order_relaxed);
      if (m_directSteps) c.direct.fetch_add(m_directSteps, std::memory_order_relaxed);
      switch (track->GetTrackStatus()) {
      case fStopButAlive:
      case fSuspend:
      case fSuspendAndWait:
      case fPostponeToNextEvent:
        em->GetStackManager()->PushOneTrack(track);
        em->StackTracks(secondaries);
        break;
      case fKillTrackAndSecondaries:
        for (G4Track* s : *secondaries) delete s;
        secondaries->clear();
        delete track;
        break;
      default:
        em->StackTracks(secondaries);
        delete track;
        break;
      }
    }

  private:
    static void tables(const G4ParticleDefinition& part, bool prepare) {
      G4ProcessManager* pm = part.GetProcessManager();
      G4ProcessManager* mpm = part.GetMasterProcessManager();
      if (pm == nullptr || mpm == nullptr) return;
      G4ProcessVector* list = pm->GetProcessList();
      for (G4int j = 0; j < G4int(list->size()); ++j) {
        G4VProcess* p = (*list)[j];
        if (prepare) { if (mpm == pm) p->PreparePhysicsTable(part); else p->PrepareWorkerPhysicsTable(part); }
        else { if (mpm == pm) p->BuildPhysicsTable(part); else p->BuildWorkerPhysicsTable(part); }
      }
    }

    void setup(G4ProcessManager* pm) {
      m_ready = true;
      static std::mutex mtx;
      std::lock_guard<std::mutex> lk(mtx);
      static bool printed[2] = {false, false};
      m_tolerance = 0.5 * G4GeometryTolerance::GetInstance()->GetSurfaceTolerance();
      m_atRest = pm->GetAtRestProcessVector()->entries() > 0;
      const G4ProcessVector &length = *pm->GetPostStepProcessVector(typeGPIL), &act = *pm->GetPostStepProcessVector(typeDoIt);
      const G4int n = G4int(length.size());
      if (n < 2 || G4int(act.size()) != n) fail("g5e001", "unexpected list of discrete processes");
      std::string text;
      for (G4int i = 0; i < n; ++i) {
        G4VProcess* p = length[i];
        if (p == nullptr || act[n - 1 - i] != p) fail("g5e001", "a discrete process is inactive or out of order");
        if (p->GetProcessType() == fParallel) fail("g5e001", "parallel worlds are not supported");
        if (i == n - 1) {
          m_transport = dynamic_cast<G4Transportation*>(p);
          if (m_transport == nullptr) fail("g5e001", "Transportation is not the first discrete process to act");
          break;
        }
        if (dynamic_cast<G4VMultipleScattering*>(p)) continue;
        if (auto* l = dynamic_cast<G4VEnergyLossProcess*>(p); l && l->IsIonisationProcess()) m_ionisation = l;
        Discrete d{p, 0., dynamic_cast<G4StepLimiter*>(p) != nullptr || dynamic_cast<G4UserSpecialCuts*>(p) != nullptr, false};
        if (auto* h = dynamic_cast<G4HadronicProcess*>(p)) {
          if (p->GetProcessName() == "electronNuclear" || p->GetProcessName() == "positronNuclear") {
            checkNuclear(*h);
            d.from = kNuclear;
          }
        } else if (auto* e = dynamic_cast<G4VEmProcess*>(p)) {
          double low = DBL_MAX;
          for (G4int k = 0; const G4VEmModel* m = e->GetModelByIndex(k); ++k) low = std::min(low, m->LowEnergyActivationLimit());
          d.from = low < DBL_MAX ? low : 0.;
        }
        m_discrete.push_back(d);
        char s[160];
        std::snprintf(s, sizeof s, " %s(%s%.6g MeV)", p->GetProcessName().c_str(), d.limits ? "with limits, " : "from ", d.from / CLHEP::MeV);
        text += s;
      }
      const G4ProcessVector &la = *pm->GetAlongStepProcessVector(typeGPIL), &da = *pm->GetAlongStepProcessVector(typeDoIt);
      for (G4int i = 0; i < G4int(la.size()); ++i) {
        if (la[i] == nullptr || da[i] == nullptr) fail("g5e002", "a continuous process is inactive");
        m_lengthAlong.push_back(la[i]);
        if (auto* m = dynamic_cast<G4VMultipleScattering*>(la[i]); m && m->EmModel(0)) {
          struct MscPeek : G4VMscModel { static G4double G4VMscModel::* range_factor() { return &MscPeek::dtrl; } };
          m_dtrl = m->EmModel(0)->*MscPeek::range_factor();
          m_linLoss = G4EmParameters::Instance()->LinearLossLimit();
          m_lowest = G4EmParameters::Instance()->LowestElectronEnergy();
          if (!printed[m_kind]) std::printf("G5_ELECTRON_MANAGER %s msc model %s dtrl=%g linear_loss_limit=%g lowest=%g MeV\n", m_kind ? "e+" : "e-",
                                            m->EmModel(0)->GetName().c_str(), m_dtrl, m_linLoss, m_lowest / CLHEP::MeV);
        }
        m_doAlong.push_back(da[i]);
      }
      if (m_lengthAlong.empty() || m_lengthAlong.back() != m_transport) fail("g5e002", "Transportation is not the last to limit the step");
      for (G4Region* r : *G4RegionStore::GetInstance())
        if (r->GetRegionalSteppingAction()) fail("g5e003", "regional stepping actions are not supported");
      if (!printed[m_kind]) std::printf("G5_ELECTRON_MANAGER %s discrete:%s\n", m_kind ? "e+" : "e-", text.c_str());
      if (settings().mode == Direct && m_kind == 0) directSetup(!printed[m_kind]);
      printed[m_kind] = true;
      if (!settings().trace.empty()) {
        static std::atomic<int> threads[2]{};
        const std::string f = settings().trace + (m_kind ? "/positron_" : "/electron_") + std::to_string(threads[m_kind]++) + ".bin";
        m_trace = std::fopen(f.c_str(), "wb");
        if (m_trace == nullptr) fail("g5e004", "cannot write " + f);
      }
    }

    // Mode Direct: the exact classes of the processes of e-, so that their functions can be called by name. Off, with the reason, if any differs.
    struct ChangePeek : G4VProcess { static G4VParticleChange* G4VProcess::* change() { return &ChangePeek::pParticleChange; } };
    int kindOf(const G4VProcess* p) const {
      const std::type_info& t = typeid(*p);
      if (t == typeid(G4eMultipleScattering)) return KMsc;
      if (t == typeid(G4eIonisation)) return KIoni;
      if (t == typeid(G4eBremsstrahlung)) return KBrem;
      if (t == typeid(G4Transportation)) return KTransport;
      return KOther;
    }
    void directSetup(bool print) {
      std::string why;
      auto along = [](int k) { return k == KMsc || k == KIoni || k == KTransport; };   // the classes the continuous calls below know
      for (G4VProcess* p : m_lengthAlong) { m_alongKind.push_back(kindOf(p)); if (!along(m_alongKind.back())) why += " continuous " + p->GetProcessName(); }
      for (G4VProcess* p : m_doAlong) { m_doKind.push_back(kindOf(p)); if (!along(m_doKind.back())) why += " continuous " + p->GetProcessName(); }
      for (std::size_t i = 0; i < m_discrete.size(); ++i) {
        const int k = kindOf(m_discrete[i].process);
        m_discreteKind.push_back(k);
        if (k == KBrem || k == KIoni) {
          m_eligible.push_back(i);
          if (m_discrete[i].from != 0 || m_discrete[i].limits) why += " " + m_discrete[i].process->GetProcessName() + " has a limit";
        } else m_other.push_back(i);
      }
      if (kindOf(m_transport) != KTransport) why += " transportation";
      for (G4VProcess* p : m_lengthAlong) {
        const int k = kindOf(p);
        if (!k) continue;
        G4VParticleChange* c = p->*ChangePeek::change();
        const bool ok = (k == KMsc && typeid(*c) == typeid(G4ParticleChangeForMSC)) || ((k == KIoni || k == KBrem) && typeid(*c) == typeid(G4ParticleChangeForLoss))
                        || (k == KTransport && typeid(*c) == typeid(G4ParticleChangeForTransport));
        if (!ok) why += " particle change of " + p->GetProcessName();
        m_change[k] = c;
      }
      for (std::size_t i : m_eligible) {
        G4VProcess* p = m_discrete[i].process;
        G4VParticleChange* c = p->*ChangePeek::change();
        if (typeid(*c) != typeid(G4ParticleChangeForLoss)) why += " particle change of " + p->GetProcessName();
        if (p->GetPILfactor() != 1.0) why += " step factor of " + p->GetProcessName();
        m_change[kindOf(p)] = c;
      }
      m_direct = why.empty() && !m_eligible.empty();
      if (print) std::printf("G5_ELECTRON_MANAGER e- direct calls %s%s\n", m_direct ? "on" : "off:", why.c_str());
    }

    // Mode Direct: the step length of a continuous process, its change along the step and the update of the step, by class.
    static double alongLength(int k, G4VProcess* p, const G4Track& t, double previous, double length, double& proposed, G4GPILSelection* s) {
      switch (k) {
        case KMsc: return static_cast<G4VMultipleScattering*>(p)->G4VMultipleScattering::AlongStepGetPhysicalInteractionLength(t, previous, length, proposed, s);
        case KIoni: return static_cast<G4VEnergyLossProcess*>(p)->G4VEnergyLossProcess::AlongStepGetPhysicalInteractionLength(t, previous, length, proposed, s);
        default: return static_cast<G4Transportation*>(p)->G4Transportation::AlongStepGetPhysicalInteractionLength(t, previous, length, proposed, s);
      }
    }
    G4VParticleChange* alongDo(int k, G4VProcess* p, const G4Track& t, G4Step* step) const {
      G4VParticleChange* c;
      switch (k) {
        case KMsc: c = static_cast<G4VMultipleScattering*>(p)->G4VMultipleScattering::AlongStepDoIt(t, *step);
                   if (c != m_change[KMsc]) fail("g5e009", "msc returned another particle change");
                   static_cast<G4ParticleChangeForMSC*>(c)->G4ParticleChangeForMSC::UpdateStepForAlongStep(step); return c;
        case KIoni: c = static_cast<G4VEnergyLossProcess*>(p)->G4VEnergyLossProcess::AlongStepDoIt(t, *step);
                    if (c != m_change[KIoni]) fail("g5e009", "ionisation returned another particle change");
                    static_cast<G4ParticleChangeForLoss*>(c)->G4ParticleChangeForLoss::UpdateStepForAlongStep(step); return c;
        default: c = static_cast<G4Transportation*>(p)->G4Transportation::AlongStepDoIt(t, *step);
                 if (c != m_change[KTransport]) fail("g5e009", "transportation returned another particle change");
                 static_cast<G4ParticleChangeForTransport*>(c)->G4ParticleChangeForTransport::UpdateStepForAlongStep(step); return c;
      }
    }

    // The cross section has to be exactly zero for every material at the limit and below it.
    void checkNuclear(G4HadronicProcess& p) const {
      const G4ParticleDefinition* part = m_kind ? static_cast<G4ParticleDefinition*>(G4Positron::Definition()) : G4Electron::Definition();
      for (const G4Material* mat : *G4Material::GetMaterialTable())
        for (double e : {kNuclear, 0.999999 * kNuclear, 0.5 * kNuclear, 20 * CLHEP::MeV, 5 * CLHEP::MeV, 0.1 * CLHEP::MeV})
          if (p.ComputeCrossSection(part, mat, e) != 0.) fail("g5e005", "electro-nuclear cross section above zero below the limit in " + mat->GetName());
    }

    // G4SteppingManager::ProcessSecondariesFromParticleChange
    void collect(G4VParticleChange* change, const G4Track* track, const G4VProcess* process, G4TrackVector* secondaries) const {
      const G4int n = change->GetNumberOfSecondaries();
      if (n == 0) return;
      const G4VProcess* creator = process->GetCreatorProcess();
      for (G4int i = 0; i < n; ++i) {
        G4Track* s = change->GetSecondary(i);
        s->SetParentID(track->GetTrackID());
        s->SetCreatorProcess(creator);
        if (s->GetKineticEnergy() <= DBL_MIN) {
          if (s->GetDefinition()->GetProcessManager()->GetAtRestProcessVector()->entries() == 0) { delete s; continue; }
          s->SetTrackStatus(fStopButAlive);
        }
        secondaries->push_back(s);
      }
    }

    // G4SteppingManager::InvokePSDIP
    // kind: mode Direct, the class of the process (transportation, or eBrem or eIoni); 0 calls through the virtual table
    void act(G4VProcess* process, G4Track* track, G4Step* step, G4TrackVector* secondaries, double endSafety, const G4ThreeVector& end, int kind = 0) const {
      G4VParticleChange* change;
      if (kind == KTransport) {
        change = static_cast<G4Transportation*>(process)->G4Transportation::PostStepDoIt(*track, *step);
        if (change != m_change[KTransport]) fail("g5e009", "transportation returned another particle change");
        static_cast<G4ParticleChangeForTransport*>(change)->G4ParticleChangeForTransport::UpdateStepForPostStep(step);
      } else if (kind) {
        change = static_cast<G4VEnergyLossProcess*>(process)->G4VEnergyLossProcess::PostStepDoIt(*track, *step);
        if (change != m_change[kind]) fail("g5e009", process->GetProcessName() + " returned another particle change");
        static_cast<G4ParticleChangeForLoss*>(change)->G4ParticleChangeForLoss::UpdateStepForPostStep(step);
      } else {
        change = process->PostStepDoIt(*track, *step);
        change->UpdateStepForPostStep(step);
      }
      step->UpdateTrack();
      G4StepPoint* post = step->GetPostStepPoint();
      post->SetSafety(std::max(endSafety - (end - post->GetPosition()).mag(), m_tolerance));
      collect(change, track, process, secondaries);
      track->SetTrackStatus(change->GetTrackStatus());
      change->Clear();
    }

    // G4SteppingManager::Stepping for a moving track. Returns the length of the step, which is the previous step of the next.
    // kShadow adds the counts of mode Shadow; without it none of that code is compiled in.
    // kDirect: mode Direct; the steps that pass its guards (no user limits, every discrete process but eBrem and eIoni left out) call by class.
    template <bool kShadow, bool kCensus = false, bool kDirect = false> double make(G4Track* track, G4Step* step, G4TrackVector* secondaries, G4UserSteppingAction* action, double previous) {
      G4StepPoint *pre = step->GetPreStepPoint(), *post = step->GetPostStepPoint();
      [[maybe_unused]] std::uint64_t t0 = 0;
      [[maybe_unused]] double first = DBL_MAX, second = DBL_MAX, physics = DBL_MAX;
      [[maybe_unused]] unsigned askedMask = 0;
      [[maybe_unused]] std::size_t secondariesBefore = 0;
      if constexpr (kCensus) { t0 = tick(); secondariesBefore = secondaries->size(); }
      step->CopyPostToPreStepPoint();
      step->ResetTotalEnergyDeposit();
      track->SetTouchableHandle(track->GetNextTouchableHandle());
      G4VPhysicalVolume* volume = pre->GetPhysicalVolume();
      step->SetPointerToVectorOfAuxiliaryPoints(nullptr);

      // Shadow: what the solid of the slab gives at the start of the step
      G5SlabInfo slab{};
      bool inSlab = false;
      int cls = 0;
      G4ThreeVector p0, v0, lp, ld;
      G4AffineTransform tf;
      const G4VSolid* solid = nullptr;
      double s0 = 0, d0 = 0, fromTransport = DBL_MAX, before = DBL_MAX, safetyT = 0;
      if constexpr (kShadow) {
        const G4LogicalVolume* lv = volume->GetLogicalVolume();
        const G4Region* region = lv->GetRegion();
        const bool ecal = region && region->GetName().rfind("ECal", 0) == 0;
        if (ecal) shadowCounts().ecal.fetch_add(1, std::memory_order_relaxed);
        inSlab = ecal && g5_slab_info(lv, slab);
        if (inSlab) {
          shadowCounts().slab.fetch_add(1, std::memory_order_relaxed);
          p0 = track->GetPosition(); v0 = track->GetMomentumDirection();
          tf = track->GetTouchable()->GetHistory()->GetTopTransform();
          lp = tf.TransformPoint(p0); ld = tf.TransformAxis(v0);
          solid = lv->GetSolid();
          s0 = solid->DistanceToOut(lp);
          d0 = solid->DistanceToOut(lp, ld);
          cls = (track->GetCurrentStepNumber() == 1 ? 1 : 0) | (pre->GetStepStatus() == fGeomBoundary ? 2 : 0) | (s0 < 1e-9 ? 4 : 0);
        }
      }

      // Step length of the discrete processes
      double length = DBL_MAX;
      G4VProcess* chosen = nullptr;
      G4StepStatus status = fUndefined;
      const double energy = track->GetKineticEnergy();
      const bool limits = volume->GetLogicalVolume()->GetUserLimits() != nullptr;
      bool direct = false;
      if constexpr (kDirect) {
        direct = !limits;
        for (std::size_t i : m_other) direct = direct && (m_discrete[i].out || m_discrete[i].limits);
        if (direct) for (std::size_t i : m_other) if (m_discrete[i].out && energy >= m_discrete[i].from) fail("g5e006", "the energy of the track has increased");
      }
      int chosenKind = 0;
      if (direct) {
        ++m_directSteps;
        m_left += long(m_other.size());
        for (std::size_t i : m_eligible) {
          Discrete& d = m_discrete[i];
          ++m_asked;
          G4ForceCondition condition = NotForced;
          const double x = static_cast<G4VEnergyLossProcess*>(d.process)->G4VEnergyLossProcess::PostStepGetPhysicalInteractionLength(*track, previous, &condition);
          if (condition != NotForced) fail("g5e007", "forced discrete process " + d.process->GetProcessName());
          if (x < length) { length = x; chosen = d.process; status = fPostStepDoItProc; chosenKind = m_discreteKind[i]; }
          else if (energy < d.from && x == DBL_MAX) d.out = true;
        }
      } else
      for (Discrete& d : m_discrete) {
        if (d.limits && !limits) { ++m_left; continue; }
        if (d.out) {
          if (energy >= d.from) fail("g5e006", "the energy of the track has increased");
          ++m_left;
          continue;
        }
        ++m_asked;
        if constexpr (kCensus) askedMask |= 1u << std::min<std::size_t>(&d - m_discrete.data(), 7);
        G4ForceCondition condition = NotForced;
        const double x = d.process->PostStepGPIL(*track, previous, &condition);
        if constexpr (kCensus) if (x < DBL_MAX) { if (x < first) { second = first; first = x; } else if (x < second) second = x; }
        if (condition != NotForced) fail("g5e007", "forced discrete process " + d.process->GetProcessName());
        if (x < length) { length = x; chosen = d.process; status = fPostStepDoItProc; }
        else if (energy < d.from && x == DBL_MAX) d.out = true;
      }
      if (chosen) post->SetProcessDefinedStep(chosen);
      if constexpr (kCensus) if (m_prog && m_sample) m_t[1] = tick();

      // Step length of the continuous processes, Transportation last
      double safety = DBL_MAX, proposed = DBL_MAX;
      const std::size_t na = m_lengthAlong.size();
      for (std::size_t i = 0; i < na; ++i) {
        G4GPILSelection selection = NotCandidateForSelection;
        G4VProcess* p = m_lengthAlong[i];
        if constexpr (kShadow) if (p == m_transport) before = length;
        if constexpr (kCensus) if (p == m_transport) physics = length;
        const double x = direct ? alongLength(m_alongKind[i], p, *track, previous, length, proposed, &selection) : p->AlongStepGPIL(*track, previous, length, proposed, &selection);
        if constexpr (kCensus) if (p == m_ionisation && x < DBL_MAX) { if (x < first) { second = first; first = x; } else if (x < second) second = x; }
        if constexpr (kCensus) if (p == m_transport) census(track, physics, x, proposed, first, second);
        if constexpr (kShadow) if (p == m_transport) { fromTransport = x; safetyT = proposed; }
        if (x < length) {
          length = x;
          if (selection == CandidateForSelection) { status = fAlongStepDoItProc; post->SetProcessDefinedStep(p); }
        }
        if (proposed < safety) safety = proposed; else proposed = safety;
      }
      step->SetStepLength(length);
      track->SetStepLength(length);
      post->SetStepStatus(status);
      if constexpr (kCensus) if (m_prog && m_sample) m_t[2] = tick();

      for (std::size_t j = 0; j < m_doAlong.size(); ++j) {
        G4VProcess* p = m_doAlong[j];
        G4VParticleChange* change;
        if (direct) change = alongDo(m_doKind[j], p, *track, step);
        else { change = p->AlongStepDoIt(*track, *step); change->UpdateStepForAlongStep(step); }
        if constexpr (kShadow) if (inSlab && p == m_transport) compare(slab, cls, solid, tf, p0, v0, lp, ld, s0, d0, fromTransport, before, safetyT, post->GetPosition());
        collect(change, track, p, secondaries);
        track->SetTrackStatus(change->GetTrackStatus());
        change->Clear();
      }
      step->UpdateTrack();
      if (track->GetTrackStatus() == fAlive && track->GetKineticEnergy() <= DBL_MIN) track->SetTrackStatus(m_atRest ? fStopButAlive : fStopAndKill);
      status = post->GetStepStatus();
      const G4ThreeVector end = post->GetPosition();
      const double endSafety = std::max(safety - length, m_tolerance);
      post->SetSafety(endSafety);
      if constexpr (kCensus) if (m_prog && m_sample) m_t[3] = tick();

      // Transportation acts after every step, then the process that has limited it
      act(m_transport, track, step, secondaries, endSafety, end, direct ? int(KTransport) : 0);
      if constexpr (kCensus) if (m_prog && m_sample) m_t[4] = tick();
      if constexpr (kShadow) if (inSlab) {   // what Transportation did: it calls a step that ended on a boundary the last in its volume
        const bool crossed = step->IsLastStepInVolume();
        if (m_limited != crossed) shadowCounts().n[cls][crossed ? AlsoCrossing : NoCrossing].fetch_add(1, std::memory_order_relaxed);
      }
      if constexpr (kShadow) if (inSlab && m_exit) {
        std::atomic<long>* n = shadowCounts().n[cls];
        const G4LogicalVolume* want = m_exit > 0 ? slab.above : slab.below;
        const G4VPhysicalVolume* next = track->GetNextVolume();
        if (want == nullptr) n[NoNeighbour].fetch_add(1, std::memory_order_relaxed);
        else if (next && next->GetLogicalVolume() == want) n[NextOk].fetch_add(1, std::memory_order_relaxed);
        else { n[NextBad].fetch_add(1, std::memory_order_relaxed); if (!step->IsLastStepInVolume()) n[NextNoCrossing].fetch_add(1, std::memory_order_relaxed); }
      }
      if (track->GetNextVolume() == nullptr) { status = fWorldBoundary; post->SetStepStatus(status); }
      if (track->GetTrackStatus() != fStopAndKill && chosen && status == fPostStepDoItProc) act(chosen, track, step, secondaries, endSafety, end, chosenKind);
      if constexpr (kCensus) if (m_prog && m_sample) m_t[5] = tick();

      track->AddTrackLength(step->GetStepLength());
      const double made = step->GetStepLength();
      step->SetTrack(track);
      volume = pre->GetPhysicalVolume();
      if (volume != nullptr && step->GetControlFlag() != AvoidHitInvocation)
        if (G4VSensitiveDetector* sd = pre->GetSensitiveDetector()) sd->Hit(step);
      if (action) action->UserSteppingAction(step);
      if constexpr (kCensus) censusEnd(track, step, volume, t0, askedMask, secondaries->size() > secondariesBefore);
      return made;
    }

    // Census: which lookups of the step are made twice with the same arguments, from G4UrbanMscModel::ComputeGeomPathLength and
    // SampleScattering and G4VEnergyLossProcess::AlongStepDoIt (Geant4 11.3.2). Steps limited by geometry are left out of the geometric
    // path, because its true length was longer before the limit. The range and stopping power are read from the tables without changing a cache.
    void lookups(CensusData& c, const G4Step* step) const {
      const G4StepPoint* pre = step->GetPreStepPoint();
      if (!m_ionisation || !m_ionisation->RangeTableForLoss() || !m_ionisation->DEDXTable() || m_dtrl <= 0 || !pre->GetMaterialCutsCouple()) return;
      const double e = pre->GetKineticEnergy();
      if (e <= m_lowest) return;
      const std::size_t ci = pre->GetMaterialCutsCouple()->GetIndex();
      const double le = std::log(e);
      const double r = (*m_ionisation->RangeTableForLoss())[ci]->LogVectorValue(e, le);
      const double t = step->GetStepLength();
      ++c.lookups[0];
      if (!(t < r) || !(t > 0.01 * r)) { ++c.lookups[5]; return; }
      const bool geometry = step->GetPostStepPoint()->GetStepStatus() == fGeomBoundary;
      const double eloss = t * (*m_ionisation->DEDXTable())[ci]->LogVectorValue(e, le);
      const bool longMsc = t > r * m_dtrl, longLoss = eloss > e * m_linLoss;
      const bool geomPath = !geometry && longMsc && e >= pre->GetMass() && r - t >= 0.01 * r;
      if (!longMsc) ++c.lookups[1];                                         // msc and ionisation both take the stopping power at the start
      else if (longLoss) ++c.lookups[geomPath ? 3 : 2];                      // inverse range of the same range in msc, ionisation (and the geometric path)
      if (geomPath) ++c.lookups[4];                                          // transport mean free path at the same end energy, twice in msc
      if (longMsc && !longLoss && !geomPath) ++c.lookups[5];
    }

    // Census: the decisions before the step is made. physics is the step length before Transportation, x its answer, safety the safety.
    void census(const G4Track* track, double physics, double x, double safety, double first, double second) {
      CensusData& c = *m_census;
      if (second < DBL_MAX) c.tie(TieCompetition, (second - first) / first); else ++c.single;
      c.tie(TieSafety, std::abs(physics - safety) / physics);
      if (x < physics) c.tie(TieGeometry, (physics - x) / x);          // limited by geometry
      else if (physics >= safety) ++c.unknownGeometry;                  // the navigator found a longer distance, not returned
      if (m_ionisation && m_ionisation->RangeTableForLoss()) {
        const G4PhysicsVector* v = (*m_ionisation->RangeTableForLoss())[track->GetMaterialCutsCouple()->GetIndex()];
        const double pos = BinPeek::position(v, track->GetDynamicParticle()->GetLogKineticEnergy());
        c.tie(TieBinBefore, std::abs(pos - std::nearbyint(pos)) * BinPeek::width(v));
      }
    }
    void censusEnd(const G4Track* track, const G4Step* step, const G4VPhysicalVolume* volume, std::uint64_t t0, unsigned asked, bool made) {
      const std::uint64_t t1 = tick();
      CensusData& c = *m_census;
      const G4StepPoint* post = step->GetPostStepPoint();
      if (m_ionisation && m_ionisation->RangeTableForLoss() && track->GetKineticEnergy() > 0) {
        const G4PhysicsVector* v = (*m_ionisation->RangeTableForLoss())[step->GetPreStepPoint()->GetMaterialCutsCouple()->GetIndex()];
        const double pos = BinPeek::position(v, track->GetDynamicParticle()->GetLogKineticEnergy());
        c.tie(TieBinAfter, std::abs(pos - std::nearbyint(pos)) * BinPeek::width(v));
      }
      const G4Region* r = volume ? volume->GetLogicalVolume()->GetRegion() : nullptr;
      if (r != m_lastRegion) {
        m_lastRegion = r;
        const std::string n = r ? r->GetName() : "";
        m_lastRegionCode = n.find("ECal") != std::string::npos ? 1 : n.find("HCal") != std::string::npos ? 2 : 0;   // also G5AbsorberECal and G5AbsorberHCal (--em-settings)
      }
      const G4VProcess* by = post->GetProcessDefinedStep();
      const std::uint64_t key = std::uint64_t(m_kind) | std::uint64_t(m_lastRegionCode) << 1 | std::uint64_t(post->GetStepStatus() & 15) << 3
        | std::uint64_t(by ? by->GetProcessSubType() & 4095 : 4095) << 7 | std::uint64_t(asked & 255) << 19
        | std::uint64_t(post->GetStepStatus() == fGeomBoundary) << 27 | std::uint64_t(made) << 28 | std::uint64_t(track->GetTrackStatus() == fAlive) << 29
        | std::uint64_t(track->GetCurrentStepNumber() == 1) << 30 | std::uint64_t(step->GetPreStepPoint()->GetKineticEnergy() > 100 * CLHEP::MeV) << 31;
      lookups(c, step);
      CensusPath& p = c.paths[key];
      ++p.steps;
      p.ticks += t1 - t0;
    }

    // Shadow: the answers of Transportation against those of the solid of the slab. Sets m_exit to +1 or -1 if the step ends on a
    // plane of the slab, away from its sides, so that the next volume can be checked after the relocation. The exit is the one the slab
    // predicts. limited_by_geometry counts the steps that Transportation made shorter than the proposal of the other processes.
    int m_exit = 0;
    bool m_limited = false;
    static bool same(double a, double b) { return std::memcmp(&a, &b, 8) == 0; }
    void compare(const G5SlabInfo& slab, int cls, const G4VSolid* solid, const G4AffineTransform& tf, const G4ThreeVector& p0, const G4ThreeVector& v0,
                 const G4ThreeVector& lp, const G4ThreeVector& ld, double s0, double d0, double fromTransport, double before, double safetyT, const G4ThreeVector& end) {
      ShadowCounts& c = shadowCounts();
      std::atomic<long>* n = c.n[cls];
      m_exit = 0; m_limited = fromTransport < before;
      n[Steps].fetch_add(1, std::memory_order_relaxed);
      // G4Transportation returns the safety of the start, or that of the end plus the distance if the start safety is shorter.
      const double moved = (end - p0).mag();
      const double want = s0 < moved ? solid->DistanceToOut(tf.TransformPoint(end)) + moved : s0;
      if (same(safetyT, want)) n[SafetyOk].fetch_add(1, std::memory_order_relaxed);
      else { n[SafetyBad].fetch_add(1, std::memory_order_relaxed); if (safetyT > want) n[SafetyAbove].fetch_add(1, std::memory_order_relaxed); c.miss(0, cls, safetyT, want, s0); }
      if (!m_limited) return;
      n[Limited].fetch_add(1, std::memory_order_relaxed);
      if (same(fromTransport, d0)) n[DistanceOk].fetch_add(1, std::memory_order_relaxed);
      else { n[DistanceBad].fetch_add(1, std::memory_order_relaxed); c.miss(1, cls, fromTransport, d0, before); }
      const G4ThreeVector e = p0 + d0 * v0;
      if (same(e.x(), end.x()) && same(e.y(), end.y()) && same(e.z(), end.z())) n[EndOk].fetch_add(1, std::memory_order_relaxed);
      else { n[EndBad].fetch_add(1, std::memory_order_relaxed); c.miss(2, cls, (end - e).mag(), 0., d0); }   // logged as navigator=<distance between the two end points> slab=0
      const G4ThreeVector le = lp + d0 * ld;
      const double margin = 1e-6;
      if (std::abs(std::abs(le[slab.axis]) - slab.half) < 1e-9 && std::abs(le[slab.w]) < slab.h - margin && std::abs(le[slab.u]) < slab.a + slab.b * le[slab.w] - margin) {
        m_exit = le[slab.axis] > 0 ? 1 : -1;
        n[PlaneExit].fetch_add(1, std::memory_order_relaxed);
      }
    }

    // --electron-programmes: the code of one lean step, added to the sequence of the track.
    void code(const G4Track* track, const G4Step* step, const G4MaterialCutsCouple* couple, const G4LogicalVolume* lv, std::size_t made, double ticks) {
      Prog& p = *m_prog;
      const std::uint64_t end = tick();
      const int t = p.train ? 0 : 1;
      p.steps[t] += 1; p.stepTicks[t] += ticks;
      if (m_sample) {
        const std::uint64_t a = tick(), b = tick();
        p.empty += double(b - a); p.emptyPairs += 1;
        for (int i = 0; i < kParts - 1; ++i) p.part[i] += double(m_t[i + 1] - m_t[i]);
        p.part[kParts - 1] += double(end - m_t[kParts - 1]);
        p.partSteps += 1;
      }
      bool calo = false;
      if (lv) {
        const std::size_t id = lv->GetInstanceID();
        if (id >= p.calo.size()) p.calo.resize(id + 1, -1);
        if (p.calo[id] < 0) {
          const G4Region* r = lv->GetRegion();
          const std::string n = r ? r->GetName() : "";
          p.calo[id] = n.find("ECal") != std::string::npos || n.find("HCal") != std::string::npos;
        }
        calo = p.calo[id] > 0;
      }
      const G4VProcess* defined = step->GetPostStepPoint()->GetProcessDefinedStep();
      std::size_t proc = 0;
      while (proc < p.procs.size() && p.procs[proc] != defined) ++proc;
      if (proc == p.procs.size()) p.procs.push_back(defined);
      const std::uint64_t c = std::uint64_t(m_kind) | std::uint64_t(couple ? couple->GetIndex() + 1 : 0) << 1 | std::uint64_t(step->GetPostStepPoint()->GetStepStatus()) << 20
                              | std::uint64_t(std::min<std::size_t>(proc, 255)) << 28 | std::uint64_t(std::min<std::size_t>(made, 15)) << 36 | std::uint64_t(track->GetTrackStatus()) << 40;
      p.h = (p.h ^ c) * 1099511628211UL; p.h ^= p.h >> 29;
      ++p.n; p.allCalo &= calo; p.ticks += ticks;
      if (p.n == kChunk) p.flush();
    }

    // G5_TRACE_FAULT=<kind>:<n> (tests of the replay only): change one thing after the n-th traced e- step of a thread (or the first after it
    // where the change is possible), before it is written. Only e-: a random number taken in one particle shifts the steps of the other.
    //   energy: the kinetic energy of the track one ulp up; random: one extra number from the engine; lambda: the interaction lengths left
    //   of the first discrete process that has some, one ulp up. Prints what it changed, so that a test can see the fault took place.
    struct ProcessPeek : G4VProcess { static G4double G4VProcess::* left() { return &ProcessPeek::theNumberOfInteractionLengthLeft; } };
    bool fault(G4Track* track) {
      const std::string& k = settings().fault;
      if (k == "energy") {
        const double a = track->GetKineticEnergy(), b = std::nextafter(a, DBL_MAX);
        track->SetKineticEnergy(b);
        std::printf("G5_TRACE_FAULT energy step=%ld particle=%s before=%a after=%a\n", m_traced, m_kind ? "e+" : "e-", a, b);
      } else if (k == "random") {
        const std::vector<unsigned long> a = G4Random::getTheEngine()->put();
        const double x = G4UniformRand();
        std::printf("G5_TRACE_FAULT random step=%ld particle=%s drawn=%a engine_changed=%d\n", m_traced, m_kind ? "e+" : "e-", x, int(a != G4Random::getTheEngine()->put()));
      } else if (k == "lambda") {
        for (Discrete& d : m_discrete) {
          G4double& v = d.process->*ProcessPeek::left();
          if (v > 0 && v < DBL_MAX) {
            const double a = v; v = std::nextafter(a, DBL_MAX);
            std::printf("G5_TRACE_FAULT lambda step=%ld particle=%s process=%s before=%a after=%a\n", m_traced, m_kind ? "e+" : "e-", d.process->GetProcessName().c_str(), a, v);
            coverage().n[CoverFault].fetch_add(1, std::memory_order_relaxed);
            return true;
          }
        }
        std::printf("G5_TRACE_FAULT lambda step=%ld particle=%s none: no process with interaction lengths left\n", m_traced, m_kind ? "e+" : "e-");
        return false;
      } else fail("g5e008", "unknown G5_TRACE_FAULT " + k);
      coverage().n[CoverFault].fetch_add(1, std::memory_order_relaxed);
      return true;
    }

    void trace(G4EventManager* em, const G4Track* track, const G4Step* step) {
      const G4StepPoint* post = step->GetPostStepPoint();
      const G4VPhysicalVolume* next = track->GetNextVolume();
      Record r{(std::uint64_t(em->GetConstCurrentEvent()->GetEventID()) << 32) | std::uint32_t(track->GetTrackID()), step->GetStepLength(),
               post->GetSafety(), std::uint32_t(track->GetCurrentStepNumber()), next ? next->GetInstanceID() : -1, 0};
      Hash h;
      h.add(track->GetPosition()); h.add(track->GetMomentumDirection()); h.add(track->GetPolarization());
      h.add(track->GetKineticEnergy()); h.add(track->GetGlobalTime()); h.add(track->GetLocalTime()); h.add(track->GetProperTime());
      h.add(track->GetTrackLength()); h.add(track->GetStepLength()); h.add(track->GetVelocity()); h.add(track->GetWeight());
      h.word(track->GetTrackStatus());
      for (const G4StepPoint* p : {static_cast<const G4StepPoint*>(step->GetPreStepPoint()), post}) {
        h.add(p->GetPosition()); h.add(p->GetMomentumDirection()); h.add(p->GetKineticEnergy()); h.add(p->GetGlobalTime()); h.add(p->GetSafety());
        h.add(p->GetVelocity()); h.word(p->GetStepStatus()); h.word(p->GetMaterial() ? p->GetMaterial()->GetIndex() : ~0UL);
        h.word(p->GetProcessDefinedStep() ? std::uint64_t(p->GetProcessDefinedStep()->GetProcessSubType()) : ~0UL);
        h.word(p->GetSensitiveDetector() != nullptr);
        h.word(p->GetMaterialCutsCouple() ? std::uint64_t(p->GetMaterialCutsCouple()->GetIndex()) : ~0UL);
        h.add(p->GetCharge()); h.add(p->GetMass()); h.add(p->GetWeight()); h.add(p->GetLocalTime()); h.add(p->GetProperTime()); h.add(p->GetPolarization());
        if (const G4VTouchable* t = p->GetTouchable()) {
          const G4int depth = t->GetHistoryDepth();
          h.word(std::uint64_t(depth));
          for (G4int d = 0; d <= depth; ++d) { h.word(std::uint64_t(std::int64_t(t->GetReplicaNumber(d)))); h.word(std::uint64_t(t->GetVolume(d) ? t->GetVolume(d)->GetInstanceID() : -1)); }
        }
      }
      h.word(std::uint64_t(step->GetControlFlag()));
      h.add(track->GetDynamicParticle()->GetCharge()); h.add(track->GetDynamicParticle()->GetMass());
      for (const Discrete& d : m_discrete) { h.add(d.process->GetNumberOfInteractionLengthLeft()); h.add(d.process->GetCurrentInteractionLength()); }
      h.add(step->GetTotalEnergyDeposit()); h.add(step->GetNonIonizingEnergyDeposit());
      h.word(step->IsFirstStepInVolume()); h.word(step->IsLastStepInVolume());
      for (const G4Track* s : *step->GetSecondaryInCurrentStep()) {
        h.add(s->GetPosition()); h.add(s->GetMomentumDirection()); h.add(s->GetKineticEnergy()); h.add(s->GetGlobalTime());
        h.word(s->GetTrackStatus()); h.word(std::uint64_t(s->GetDefinition()->GetPDGEncoding()));
        h.word(s->GetCreatorProcess() ? std::uint64_t(s->GetCreatorProcess()->GetProcessSubType()) : ~0UL);
        h.word(std::uint64_t(s->GetParentID())); h.add(s->GetWeight()); h.add(s->GetPolarization());
      }
      Coverage& c = coverage();
      const G4StepPoint* pre = step->GetPreStepPoint();
      const G4VProcess* by = post->GetProcessDefinedStep();
      const int sub = by ? by->GetProcessSubType() : -1;
      c.n[CoverSteps].fetch_add(1, std::memory_order_relaxed);
      if (m_kind) c.n[CoverPositron].fetch_add(1, std::memory_order_relaxed);
      if (post->GetStepStatus() == fAtRestDoItProc) c.n[CoverAtRest].fetch_add(1, std::memory_order_relaxed);
      if (sub == 5) c.n[CoverAnnihilation].fetch_add(1, std::memory_order_relaxed);
      if (post->GetStepStatus() == fWorldBoundary) c.n[CoverWorld].fetch_add(1, std::memory_order_relaxed);
      if (pre->GetKineticEnergy() >= kNuclear && post->GetKineticEnergy() < kNuclear) c.n[CoverBelowNuclear].fetch_add(1, std::memory_order_relaxed);
      if (pre->GetPhysicalVolume() && pre->GetPhysicalVolume()->GetLogicalVolume()->GetUserLimits()) c.n[CoverUserLimits].fetch_add(1, std::memory_order_relaxed);
      if (post->GetStepStatus() == fGeomBoundary) c.n[CoverBoundary].fetch_add(1, std::memory_order_relaxed);
      if (sub == 3) c.n[CoverBrem].fetch_add(1, std::memory_order_relaxed);
      if (sub == 2) c.n[CoverIoni].fetch_add(1, std::memory_order_relaxed);
      if (sub == 10) c.n[CoverMsc].fetch_add(1, std::memory_order_relaxed);
      if (!step->GetSecondaryInCurrentStep()->empty()) c.n[CoverSecondaries].fetch_add(1, std::memory_order_relaxed);
      for (unsigned long x : G4Random::getTheEngine()->put()) h.word(x);
      r.hash = h.h;
      if (std::fwrite(&r, sizeof r, 1, m_trace) != 1) fail("g5e004", "cannot write the trace");
    }
  };
}

// Set before the run. mode: see Mode above; trace is a directory or nullptr (tests).
extern "C" void g5_electron_programmes(const char* dir) { settings().programmes = dir ? dir : ""; }

extern "C" void g5_electron_manager(int mode, const char* trace) {
  settings().mode = mode;
  settings().trace = trace ? trace : "";
  if (const char* f = std::getenv("G5_TRACE_FAULT"); f && trace) {   // kind:step, tests of the replay only
    const std::string s = f;
    const auto c = s.find(':');
    settings().fault = s.substr(0, c);
    settings().faultStep = c == std::string::npos ? 1000 : std::atol(s.c_str() + c + 1);
  }
}

class G5ElectronManagerPhysics : public G4VPhysicsConstructor {
public:
  G5ElectronManagerPhysics() : G4VPhysicsConstructor("G5ElectronManager") {}
  void ConstructParticle() override { G4Electron::Definition(); G4Positron::Definition(); }
  void ConstructProcess() override {
    counters().used = true;
    G4Electron::Definition()->SetTrackingManager(new G5ElectronManager(0));
    G4Positron::Definition()->SetTrackingManager(new G5ElectronManager(1));
  }
};

DECLARE_GEANT4_PHYSICS(G5ElectronManagerPhysics)
