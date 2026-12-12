// Slab walk of photons and neutrons through the ECal staves (docs/benchmarks/integrate_out.md).
//
// Inside an ECal stave the material changes only at parallel planes. A neutral particle flies straight, so the
// crossings can be computed from the plane positions, without navigation and without a Geant4 step per plane.
//
// G5SlabWalkPhysics gives the photon and/or the neutron a tracking manager that does what G4TrackingManager does,
// with one addition before each Geant4 step. If the track is in a slab of an ECal stave, it walks over the slabs
// that the track crosses without interacting. In each slab it calls PostStepGetPhysicalInteractionLength of the
// particle's own processes, in the order of Geant4, with the material of the slab and the path in the slab before
// as the previous step. These calls update the interaction-length counters and draw random numbers exactly as in
// the Geant4 steps that are left out, the draws after a zero cross section included. The walk stops at the entry of
// the first slab that is not a plain crossing, and a normal Geant4 step starts there. This is a slab in which
//   - a process proposes an interaction before the far plane,
//   - the track leaves the stave or the side of a layer, or has no slab behind the far plane,
//   - the far plane is reached past the readout window (--late-limit, decision 0010).
// So every interaction, hit, stopped track and exit is still made by Geant4. That step calls the same functions
// again with a previous step of 0, which changes no counter and draws nothing.
//
// The walk repeats the floating-point operations of the Geant4 steps it replaces, in their order, so that whole events
// are equal bit for bit. In each slab: the point in the frame of the slab (the composed transform of the navigation
// history), DistanceToOut of the solid of the slab, x + length * direction, the local time plus length / velocity, the
// global time plus the difference of the local times, the proper time and the length of the track. The step number of
// the track, its vertex and its first touchable are kept as in the stock run. What differs is the number of calls of
// the stepping actions and sensitive detectors: the steps left out deposit nothing.
//
// Geant4 also gets each case in which the walk could take another decision: a slab shorter than kShort (Geant4 counts
// steps of length zero), the end of a slab within kSide of the side of a layer, and a track at less than 1e-3 to the
// planes (cosine to the normal), where one slab is a long flight.
//
// The walk asks the processes once more than stock in the slab where it stops. This is harmless only for a process whose
// proposal depends on the material, the energy, the global and the proper time, draws nothing when its counter is already set, and
// changes nothing for a previous step of 0. Those of the photon and the neutron in FTFP_BERT do (docs page). The run stops
// with an error for a forced process, a process with a limit along the step, a slab volume that limits the track
// length, time or energy or has another placement, and a walk after which Geant4 locates another volume. An action that acts on steps without a
// deposit is not supported.

#include <DDG4/Factories.h>
#include <DDG4/Geant4RunAction.h>

#include <CLHEP/Units/PhysicalConstants.h>
#include <CLHEP/Units/SystemOfUnits.h>
#include <G4Box.hh>
#include <G4Event.hh>
#include <G4EventManager.hh>
#include <G4Decay.hh>
#include <G4Gamma.hh>
#include <G4GammaGeneralProcess.hh>
#include <G4HadronicProcess.hh>
#include <G4LogicalVolume.hh>
#include <G4LogicalVolumeStore.hh>
#include <G4Material.hh>
#include <G4NavigationHistory.hh>
#include <G4Neutron.hh>
#include <G4PhysicalVolumeStore.hh>
#include <G4ProcessManager.hh>
#include <G4ProcessVector.hh>
#include <G4Region.hh>
#include <G4StackManager.hh>
#include <G4Step.hh>
#include <G4SteppingManager.hh>
#include <G4Track.hh>
#include <G4TrackingManager.hh>
#include <G4TouchableHistory.hh>
#include <G4Navigator.hh>
#include <G4TransportationManager.hh>
#include <G4Trd.hh>
#include <G4UserLimits.hh>
#include <G4UserTrackingAction.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VPhysicsConstructor.hh>
#include <G4VProcess.hh>
#include <G4VTouchable.hh>
#include <G4VTrackingManager.hh>
#include <Randomize.hh>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <map>
#include <mutex>
#include <string>
#include <unistd.h>
#include <vector>
#include <x86intrin.h>

namespace {
  // G4SteppingManager has a getter for its previous step size but no setter. After the walk has called the
  // processes, the next Geant4 step must see a previous step of 0. SetInitialStep does that, but it also locates
  // the track again; when the walk crossed no plane that is not needed, and the member is set directly. An explicit
  // instantiation may name a private member, so this is standard C++ and needs no patch of Geant4.
  template <auto M> struct Grant {
    friend G4double& previousStep(G4SteppingManager& s) { return s.*M; }
  };
  G4double& previousStep(G4SteppingManager&);
  template struct Grant<&G4SteppingManager::fPreviousStepSize>;

  // Shadow mode only: save and restore the interaction-length counters of a process.
  struct ProcessState : G4VProcess {
    static G4double& left(G4VProcess& p) { return p.*(&ProcessState::theNumberOfInteractionLengthLeft); }
    static G4double& length(G4VProcess& p) { return p.*(&ProcessState::currentInteractionLength); }
  };

  // Walk is the production mode. Off, Shadow and Nudge are tests with the tracking manager but without the walk:
  // Shadow predicts every walk from the state of the stock run and compares it with what the stock run does;
  // Nudge shifts the start of every track in x by one part in 2^52, the size of a rounding error.
  enum Mode { Off = 0, Walk = 1, Shadow = 2, Nudge = 3 };
  struct Settings { bool gamma = false, neutron = false; int mode = Walk; double late = 0; std::string log; int profile = 0; bool jump = false; };
  Settings& settings() { static Settings s; return s; }

  struct Slab {
    const G4LogicalVolume* lv;
    double lo, hi;             // along the normal, in the frame of the stave
    double a, b, h;            // sides: |u| < a + b * w and |w| < h
    G4VPhysicalVolume *layer, *slice;
    const G4VSolid* solid;
  };
  struct Stack {
    int axis = 2, u = 0, w = 1;  // normal and the two lateral axes
    std::vector<Slab> slabs;
  };
  constexpr double kSide = 1e-6 * CLHEP::mm;   // margin to the side of a layer
  constexpr double kMinCos = 1e-3;
  constexpr double kShort = 1e-8 * CLHEP::mm;  // ten times the surface tolerance of Geant4

  struct Geometry {
    std::vector<Stack> stacks;
    std::vector<std::pair<int, int>> of;       // logical volume instance -> stack, slab

    bool soft = false;                         // the geometry check collects the problems instead of stopping
    std::map<std::string, int> problems;
    void fail(const std::string& what) { if (soft) { ++problems[what]; return; } G4Exception("G5SlabWalk", "g5s001", FatalException, what.c_str()); }

    static bool sides(const G4VSolid* solid, int axis, double& half, double& a, double& b, double& h) {
      if (auto* box = dynamic_cast<const G4Box*>(solid)) {
        const double d[3] = {box->GetXHalfLength(), box->GetYHalfLength(), box->GetZHalfLength()};
        half = d[axis];
        a = d[0]; b = 0; h = d[axis == 1 ? 2 : 1];
        return axis != 0;
      }
      if (auto* trd = dynamic_cast<const G4Trd*>(solid)) {
        if (axis != 1 || trd->GetYHalfLength1() != trd->GetYHalfLength2()) return false;
        half = trd->GetYHalfLength1();
        h = trd->GetZHalfLength();
        a = 0.5 * (trd->GetXHalfLength1() + trd->GetXHalfLength2());
        b = 0.5 * (trd->GetXHalfLength2() - trd->GetXHalfLength1()) / h;
        return true;
      }
      return false;
    }

    void build(const std::string& prefix = "ECal") {
      for (const G4LogicalVolume* stave : *G4LogicalVolumeStore::GetInstance()) {
        const G4Region* region = stave->GetRegion();
        if (!region || region->GetName().rfind(prefix, 0) != 0 || stave->GetName().find("stave_inner") == std::string::npos) continue;
        const std::size_t n = stave->GetNoDaughters();
        if (n < 2) { fail("ECal stave without layers"); continue; }
        Stack st;
        const G4ThreeVector d = stave->GetDaughter(1)->GetTranslation() - stave->GetDaughter(0)->GetTranslation();
        st.axis = std::abs(d.z()) > std::abs(d.y()) ? 2 : 1;
        st.w = st.axis == 1 ? 2 : 1;
        for (std::size_t i = 0; i < n; ++i) {
          G4VPhysicalVolume* layer = stave->GetDaughter(i);
          const G4LogicalVolume* llv = layer->GetLogicalVolume();
          if (layer->GetRotation() && !layer->GetRotation()->isIdentity()) fail("rotated layer");
          for (std::size_t j = 0; j < llv->GetNoDaughters(); ++j) {
            G4VPhysicalVolume* slice = llv->GetDaughter(j);
            if (slice->GetRotation() && !slice->GetRotation()->isIdentity()) fail("rotated slice");
            const G4LogicalVolume* slv = slice->GetLogicalVolume();
            if (slv->GetNoDaughters()) fail("slice with daughters");
            const G4ThreeVector t = layer->GetTranslation() + slice->GetTranslation();
            if (std::abs(t[st.u]) > 1e-9 || std::abs(t[st.w]) > 1e-9) fail("slice off the axis of the stave");
            Slab s{slv, 0, 0, 0, 0, 0, layer, slice, slv->GetSolid()};
            double half = 0;
            if (!sides(slv->GetSolid(), st.axis, half, s.a, s.b, s.h)) fail("unexpected solid " + slv->GetSolid()->GetEntityType());
            s.lo = t[st.axis] - half; s.hi = t[st.axis] + half;
            st.slabs.push_back(s);
          }
        }
        if (st.slabs.empty()) { fail("stave without slices"); continue; }
        std::sort(st.slabs.begin(), st.slabs.end(), [](const Slab& x, const Slab& y) { return x.lo < y.lo; });
        const int is = int(stacks.size());
        for (int k = 0; k < int(st.slabs.size()); ++k) {
          if (k && std::abs(st.slabs[k].lo - st.slabs[k - 1].hi) > 1e-9) fail("gap or overlap between slices");
          const std::size_t id = st.slabs[k].lv->GetInstanceID();
          if (of.size() <= id) of.resize(id + 1, {-1, -1});
          if (of[id].first >= 0) fail("slice volume placed twice");
          of[id] = {is, k};
        }
        std::printf("G5_SLAB_WALK stave=%s region=%s axis=%d slabs=%zu from=%.6f to=%.6f mm\n", stave->GetName().c_str(),
                    region->GetName().c_str(), st.axis, st.slabs.size(), st.slabs.front().lo, st.slabs.back().hi);
        stacks.push_back(st);
      }
      if (stacks.empty()) fail("no " + prefix + " stave found");
      // A slab is recognised by its logical volume: it and its layer must have no other placement.
      std::map<const G4LogicalVolume*, int> placed;
      for (const G4VPhysicalVolume* pv : *G4PhysicalVolumeStore::GetInstance()) ++placed[pv->GetLogicalVolume()];
      for (const Stack& st : stacks)
        for (const Slab& s : st.slabs)
          if (placed[s.lv] != 1 || placed[s.layer->GetLogicalVolume()] != 1) fail("slab or layer volume placed more than once");
    }
  };
  const Geometry& geometry() {
    static Geometry g;
    static std::once_flag once;
    std::call_once(once, [] { g.build(); });
    return g;
  }

  struct Counters {
    std::atomic<long> tracks[2]{}, steps[2]{}, walks[2]{}, planes[2]{}, late[2]{}, jumped[2]{}, called[2]{};
    std::atomic<bool> used{false};
    ~Counters() {
      if (!used) return;
      const char* name[2] = {"gamma", "neutron"};
      for (int i = 0; i < 2; ++i)
        std::printf("G5_SLAB_WALK %s tracks=%ld geant4_steps=%ld walks=%ld planes_crossed=%ld "
                    "stopped_at_window=%ld\n", name[i], tracks[i].load(), steps[i].load(), walks[i].load(), planes[i].load(),
                    late[i].load());
      if (settings().jump)
        for (int i = 0; i < 2; ++i)
          std::printf("G5_SLAB_JUMP_ON %s calls_replaced=%ld calls_made=%ld\n", name[i], jumped[i].load(), called[i].load());
    }
  };
  Counters& counters() { static Counters c; return c; }

  // --slab-walk-profile (docs/benchmarks/slab_jump.md): what a jump to the slab of the next interaction could save. Each call of a
  // process in a walk is predicted with the arithmetic of its PostStepGPIL from its counters before the call and from what the
  // same process gave in an earlier slab of the same material in the same walk; the energy does not change in a walk.
  // A call cannot be predicted in the first slab of a material and when the process draws a new counter. A second cache keeps
  // what the processes gave in all walks of the same track at the same energy; calls that only it predicts are counted apart.
  //   time:  in one walk of eight, the prediction and the call are timed apart with the time-stamp counter
  //   exact: also the state of the random engine before and after every call
  // The prediction is compared bit for bit with the call in both modes. Neither mode changes what the walk does.
  enum ProcType { kGammaGeneral = 0, kHadronic = 1, kDecay = 2, kStateless = 3, kUnknown = 4 };
  const char* const kTypeName[] = {"gamma_general", "hadronic", "decay", "stateless", "unknown"};
  constexpr int kMaxProc = 8, kMaxCouples = 8;
  struct JumpProc {
    long calls = 0, first = 0, draws = 0, predicted = 0, same = 0, differ = 0, engineMoved = 0, drew = 0, timed = 0, timedPredicted = 0;
    long byTrack = 0, byTrackSame = 0, byTrackDiffer = 0, timedByTrack = 0;
    double tCall = 0, tCallPredicted = 0, tPredict = 0, tCallByTrack = 0;
  };
  struct JumpKind {
    int kind = 0;
    long walks = 0, slabs = 0, timedWalks = 0, timedSlabs = 0, emptyPairs = 0;
    double tEmpty = 0;
    std::vector<std::string> names;
    std::vector<int> types;
    JumpProc p[kMaxProc];
  };
  struct JumpRegistry {
    std::mutex mtx;
    std::vector<JumpKind*> all;   // one per thread and particle, never freed: read once more here at the exit
    double tscHz = 0;
    ~JumpRegistry() {
      if (all.empty()) return;
      for (int kind = 0; kind < 2; ++kind) {
        JumpKind t; t.kind = kind;
        for (const JumpKind* k : all) {
          if (k->kind != kind) continue;
          if (t.names.empty()) { t.names = k->names; t.types = k->types; }
          t.walks += k->walks; t.slabs += k->slabs; t.timedWalks += k->timedWalks; t.timedSlabs += k->timedSlabs;
          t.emptyPairs += k->emptyPairs; t.tEmpty += k->tEmpty;
          for (int i = 0; i < kMaxProc; ++i) {
            JumpProc& a = t.p[i]; const JumpProc& b = k->p[i];
            a.calls += b.calls; a.first += b.first; a.draws += b.draws; a.predicted += b.predicted; a.same += b.same; a.differ += b.differ;
            a.engineMoved += b.engineMoved; a.drew += b.drew; a.timed += b.timed; a.timedPredicted += b.timedPredicted;
            a.tCall += b.tCall; a.tCallPredicted += b.tCallPredicted; a.tPredict += b.tPredict;
            a.byTrack += b.byTrack; a.byTrackSame += b.byTrackSame; a.byTrackDiffer += b.byTrackDiffer; a.timedByTrack += b.timedByTrack; a.tCallByTrack += b.tCallByTrack;
          }
        }
        if (t.names.empty()) continue;
        const char* name = kind ? "neutron" : "gamma";
        std::printf("G5_SLAB_JUMP %s mode=%s tsc_hz=%.6g walks=%ld slabs=%ld timed_walks=%ld timed_slabs=%ld empty_pairs=%ld empty_ticks=%.6g\n", name,
                    settings().profile == 1 ? "time" : "exact", tscHz, t.walks, t.slabs, t.timedWalks, t.timedSlabs, t.emptyPairs, t.tEmpty);
        for (std::size_t i = 0; i < t.names.size() && i < std::size_t(kMaxProc); ++i) {
          const JumpProc& a = t.p[i];
          std::printf("G5_SLAB_JUMP %s proc=%s type=%s calls=%ld first_in_material=%ld draws=%ld predicted=%ld same=%ld differ=%ld engine_moved=%ld "
                      "drew_unpredicted=%ld timed=%ld timed_predicted=%ld call_ticks=%.6g predicted_call_ticks=%.6g predict_ticks=%.6g "
                      "by_track=%ld by_track_same=%ld by_track_differ=%ld timed_by_track=%ld by_track_call_ticks=%.6g\n",
                      name, t.names[i].c_str(), kTypeName[t.types[i]], a.calls, a.first, a.draws, a.predicted, a.same, a.differ, a.engineMoved,
                      a.drew, a.timed, a.timedPredicted, a.tCall, a.tCallPredicted, a.tPredict, a.byTrack, a.byTrackSame, a.byTrackDiffer,
                      a.timedByTrack, a.tCallByTrack);
        }
      }
      std::fflush(stdout);
    }
  };
  JumpRegistry& jumps() { static JumpRegistry r; return r; }
  inline std::uint64_t tick() { _mm_lfence(); const std::uint64_t t = __rdtsc(); _mm_lfence(); return t; }
  bool sameBits(double a, double b) { return std::memcmp(&a, &b, sizeof a) == 0; }

  // The arithmetic of PostStepGPIL (Geant4 11.3.2) for a call whose mean free path, or return value for a stateless process, is
  // known from an earlier slab of the same material. Returns 0 if unknown, 1 if the process draws a new counter, 2 if predicted.
  int predict(int type, double left0, double len0, double prev, double mfp, double ret, double& left, double& len, double& out) {
    switch (type) {
    case kGammaGeneral:  // G4GammaGeneralProcess::PostStepGetPhysicalInteractionLength
      if (!(mfp < DBL_MAX)) { left = -1.0; len = DBL_MAX; out = DBL_MAX; return 2; }
      if (left0 < 0.0) return 1;
      left = len0 < DBL_MAX ? std::max(left0 - prev / len0, 0.0) : left0;
      len = mfp; out = left * len; return 2;
    case kHadronic:      // G4HadronicProcess::PostStepGetPhysicalInteractionLength
      if (!(mfp < DBL_MAX)) { left = -1.0; len = DBL_MAX; out = DBL_MAX; return 2; }
      if (left0 < 0.0) return 1;
      left = std::max(left0 - prev / len0, 0.0);
      len = mfp; out = left * len; return 2;
    case kDecay:         // G4Decay::PostStepGetPhysicalInteractionLength without a pre-assigned decay time
      left = left0;
      if (prev > 0.0) {
        if (len0 > 0.0) { left = left0 - prev / len0; if (left < 0.0) left = CLHEP::perMillion; }
        if (left < 0.0) left = CLHEP::perMillion;
      }
      len = mfp; out = len < DBL_MAX ? left * len : DBL_MAX; return 2;
    case kStateless:
      left = left0; len = len0; out = ret; return 2;
    default:
      return 0;
    }
  }
  std::uint64_t engineHash() {
    std::uint64_t h = 1469598103934665603UL;
    for (unsigned long x : G4Random::getTheEngine()->put()) h = (h ^ x) * 1099511628211UL;
    return h;
  }

  // Shadow mode: every number of the prediction is compared bit for bit with the stock run.
  enum { kPos, kDir, kEnergy, kGlobal, kLocal, kProper, kLength, kVelocity, kPrevious, kLeft, kMeanPath, kEngine, kVolume, kTransform, kFields };
  const char* const kField[kFields] = {"position", "direction", "energy", "global_time", "local_time", "proper_time", "track_length", "velocity",
                                       "previous_step", "counter", "mean_free_path", "engine", "volume", "transform"};
  struct ShadowTotals {
    std::mutex mtx;
    long walks[2] = {}, planes[2] = {}, notCrossed[2] = {}, differ[2][kFields] = {};
    long next[2][4] = {}, nextMissed[2][4] = {};   // what the step after the walk does, by reason: see Reason
    double pos[2] = {}, time[2] = {};
    ~ShadowTotals() {
      const char* name[2] = {"gamma", "neutron"};
      const char* reason[4] = {"other", "interaction", "side_exit", "window"};
      for (int i = 0; i < 2; ++i) {
        if (!walks[i]) continue;
        std::printf("G5_SLAB_SHADOW %s walks=%ld planes=%ld stock_not_there=%ld max_dpos_mm=%.3g max_dtime_ns=%.3g", name[i], walks[i], planes[i], notCrossed[i], pos[i], time[i]);
        for (int f = 0; f < kFields; ++f) std::printf(" differ_%s=%ld", kField[f], differ[i][f]);
        for (int q = 0; q < 4; ++q) std::printf(" next_%s=%ld missed=%ld", reason[q], next[i][q], nextMissed[i][q]);
        std::printf("\n");
      }
    }
  };
  ShadowTotals& shadowTotals() { static ShadowTotals t; return t; }

  class G5SlabWalkManager : public G4VTrackingManager {
    const int m_kind;                       // 0 photon, 1 neutron
    std::vector<G4VProcess*> m_proc;        // the discrete processes asked in the walk, in the order of Geant4
    G4VProcess* m_transport = nullptr;
    bool m_ready = false;
    FILE* m_log = nullptr;
    // --slab-walk-jump (docs/benchmarks/slab_jump.md): photons only. Per walk, the mean free path and the return value of each process
    // per material-cuts couple, from the real call in the first slab of that couple.
    bool m_jumpOn = false;
    std::vector<int> m_type;
    int m_jn = 0;
    const G4MaterialCutsCouple* m_jc[kMaxCouples] = {};
    bool m_jHave[kMaxCouples][kMaxProc] = {};
    double m_jMfp[kMaxCouples][kMaxProc] = {}, m_jRet[kMaxCouples][kMaxProc] = {};
    long m_jumped = 0, m_called = 0;
    bool m_cutsFixed = true;
    JumpKind* m_jump = nullptr;             // --slab-walk-profile
    long m_jumpWalks = 0;
    int m_nc = 0;                           // materials seen in this walk
    const G4MaterialCutsCouple* m_couple[kMaxCouples] = {};
    bool m_have[kMaxCouples][kMaxProc] = {};
    double m_mfp[kMaxCouples][kMaxProc] = {}, m_ret[kMaxCouples][kMaxProc] = {};
    int m_tEvent = -1, m_tId = -1, m_tnc = 0;    // the same for all walks of one track at one energy
    double m_tEnergy = -1;
    const G4MaterialCutsCouple* m_tCouple[kMaxCouples] = {};
    bool m_tHave[kMaxCouples][kMaxProc] = {};
    double m_tMfp[kMaxCouples][kMaxProc] = {}, m_tRet[kMaxCouples][kMaxProc] = {};

    struct State { std::vector<unsigned long> engine; std::vector<double> left, length; };
    enum Reason { Other = 0, Interaction = 1, SideExit = 2, Window = 3 };
    // All that a Geant4 step across a plane changes.
    struct Motion {
      G4ThreeVector x;
      double global, local, proper, length, previous;
      // Not the length of the track, which can only be added to.
      void set(G4Track* t) const {
        t->SetPosition(x); t->SetGlobalTime(global); t->SetLocalTime(local); t->SetProperTime(proper);
      }
    };
    struct Prediction {
      int planes = 0;                 // 0: none pending
      const G4LogicalVolume* lv = nullptr;
      Motion m;
      G4ThreeVector dir, shift;       // shift: translation of the frame of the slab
      double energy = 0, velocity = 0;
      bool arrived = false;           // the stock run has reached this slab; its next step is still to be checked
      Reason reason = Other;
      State at;                       // engine and counters on entry of the slab, before its processes are asked
    } m_pred;
    int m_until = 0;                  // shadow: no new prediction before this step number

    State state() const {
      State s;
      s.engine = G4Random::getTheEngine()->put();
      for (G4VProcess* p : m_proc) { s.left.push_back(ProcessState::left(*p)); s.length.push_back(ProcessState::length(*p)); }
      return s;
    }
    void restore(const State& s) {
      G4Random::getTheEngine()->get(s.engine);
      for (std::size_t i = 0; i < m_proc.size(); ++i) { ProcessState::left(*m_proc[i]) = s.left[i]; ProcessState::length(*m_proc[i]) = s.length[i]; }
    }

  public:
    explicit G5SlabWalkManager(int kind) : m_kind(kind) {}
    ~G5SlabWalkManager() override { if (m_log) std::fclose(m_log); }

    void PreparePhysicsTable(const G4ParticleDefinition& part) override { tables(part, true); }
    void BuildPhysicsTable(const G4ParticleDefinition& part) override { tables(part, false); }

    // G4EventManager::DoProcessing and G4TrackingManager::ProcessOneTrack, with the walk before each step.
    void HandOverOneTrack(G4Track* track) override {
      G4EventManager* em = G4EventManager::GetEventManager();
      G4TrackingManager* tm = em->GetTrackingManager();
      G4SteppingManager* sm = tm->GetSteppingManager();
      G4ProcessManager* pm = track->GetDefinition()->GetProcessManager();
      if (!m_ready) setup(pm, *track);
      G4TrackVector* secondaries = tm->GimmeSecondaries();
      for (G4Track* s : *secondaries) delete s;
      secondaries->clear();
      const int mode = settings().mode;
      if (mode == Nudge) {
        G4ThreeVector x = track->GetPosition();
        x.setX(x.x() * (1 + 2.220446049250313e-16));
        track->SetPosition(x);
      }
      sm->SetInitialStep(track);
      G4UserTrackingAction* ta = em->GetUserTrackingAction();
      if (ta) ta->PreUserTrackingAction(track);
      sm->GetProcessNumber();
      track->SetStep(sm->GetStep());
      pm->StartTracking(track);
      m_pred.planes = 0;
      m_until = 0;
      long steps = 0, walks = 0, planes = 0;
      while (track->GetTrackStatus() == fAlive || track->GetTrackStatus() == fStopButAlive) {
        if (track->GetTrackStatus() == fAlive) {
          if (mode == Walk) {
            if (const int n = walk(track, sm)) { ++walks; planes += n; }
          } else if (mode == Shadow && track->GetCurrentStepNumber() >= m_until) {
            walk(track, sm);
            if (m_pred.planes) m_until = track->GetCurrentStepNumber() + m_pred.planes;
          }
        }
        track->IncrementCurrentStepNumber();
        sm->Stepping();
        ++steps;
        if (mode == Shadow && m_pred.planes) compare(track, sm);
        if (m_log) log(em, track);
      }
      pm->EndTracking();
      if (ta) ta->PostUserTrackingAction(track);
      Counters& c = counters();
      c.tracks[m_kind].fetch_add(1, std::memory_order_relaxed);
      c.steps[m_kind].fetch_add(steps, std::memory_order_relaxed);
      c.walks[m_kind].fetch_add(walks, std::memory_order_relaxed);
      c.planes[m_kind].fetch_add(planes, std::memory_order_relaxed);
      if (m_jumpOn) {
        c.jumped[m_kind].fetch_add(m_jumped, std::memory_order_relaxed);
        c.called[m_kind].fetch_add(m_called, std::memory_order_relaxed);
        m_jumped = m_called = 0;
      }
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

    void setup(G4ProcessManager* pm, const G4Track& track) {
      m_ready = true;
      geometry();
      static std::mutex mtx;
      std::lock_guard<std::mutex> lk(mtx);
      static bool printed[2] = {false, false};
      const G4ProcessVector* v = pm->GetPostStepProcessVector(typeGPIL);
      std::string names;
      for (G4int i = 0; i < G4int(v->size()); ++i) {
        G4VProcess* p = (*v)[i];
        if (p == nullptr) continue;
        if (p->GetProcessType() == fTransportation) { m_transport = p; continue; }  // proposes no length in PostStep
        // A step limit depends on the volume of the track, which the walk does not change: not supported.
        if (p->GetProcessType() == fGeneral && p->GetProcessSubType() == 401)
          G4Exception("G5SlabWalk", "g5s002", FatalException, "step limiter on a neutral particle");
        m_proc.push_back(p);
        names += " " + p->GetProcessName() + "(" + std::to_string(p->GetProcessType()) + "," + std::to_string(p->GetProcessSubType()) + ")";
      }
      // G4UserSpecialCuts reads the limits from the volume of the track, which the walk changes only at its end. The maximum
      // step acts through the step limiter alone, and the minimum range on charged particles alone.
      for (const Stack& st : geometry().stacks)
        for (const Slab& s : st.slabs)
          if (G4UserLimits* l = s.lv->GetUserLimits())
            if (l->GetUserMaxTrackLength(track) < DBL_MAX || l->GetUserMaxTime(track) < DBL_MAX || l->GetUserMinEkine(track) > 0)
              G4Exception("G5SlabWalk", "g5s006", FatalException, "a slice limits the track length, time or energy of a neutral particle");
      const G4ProcessVector* along = pm->GetAlongStepProcessVector(typeGPIL);
      for (G4int i = 0; i < G4int(along->size()); ++i)
        if ((*along)[i] && (*along)[i]->GetProcessType() != fTransportation)
          G4Exception("G5SlabWalk", "g5s003", FatalException, "a process limits the step of a neutral particle along the step");
      for (G4VProcess* p : m_proc)
        m_type.push_back(dynamic_cast<G4GammaGeneralProcess*>(p) ? kGammaGeneral : p->GetProcessName() == "UserSpecialCut" ? kStateless : kUnknown);
      m_jumpOn = settings().jump && m_kind == 0;
      if (m_jumpOn) {
        if (m_proc.size() > std::size_t(kMaxProc)) G4Exception("G5SlabWalk", "g5s008", FatalException, "--slab-walk-jump: too many processes");
        for (G4VProcess* p : m_proc)
          if (p->GetPILfactor() != 1.0) G4Exception("G5SlabWalk", "g5s009", FatalException, "--slab-walk-jump: a process with a step-length factor");
      }
      if (settings().profile) {
        if (m_proc.size() > std::size_t(kMaxProc)) G4Exception("G5SlabWalk", "g5s007", FatalException, "--slab-walk-profile: too many processes");
        m_jump = new JumpKind;
        m_jump->kind = m_kind;
        for (G4VProcess* p : m_proc) {
          const std::string& n = p->GetProcessName();
          m_jump->names.push_back(n);
          m_jump->types.push_back(dynamic_cast<G4GammaGeneralProcess*>(p) ? kGammaGeneral : dynamic_cast<G4HadronicProcess*>(p) ? kHadronic
                                  : dynamic_cast<G4Decay*>(p) ? kDecay : (n == "UserSpecialCut" || n == "nKiller") ? kStateless : kUnknown);
        }
        JumpRegistry& r = jumps();
        r.all.push_back(m_jump);  // under the lock of setup
        if (r.tscHz == 0) {
          const auto c0 = std::chrono::steady_clock::now();
          const std::uint64_t t0 = tick();
          while (std::chrono::steady_clock::now() - c0 < std::chrono::milliseconds(50)) {}
          const std::uint64_t t1 = tick();
          r.tscHz = double(t1 - t0) / std::chrono::duration<double>(std::chrono::steady_clock::now() - c0).count();
        }
      }
      if (!printed[m_kind]) std::printf("G5_SLAB_WALK %s processes:%s\n", m_kind ? "neutron" : "gamma", names.c_str());
      printed[m_kind] = true;
      if (!settings().log.empty()) {
        static std::atomic<int> threads[2]{};
        m_log = std::fopen((settings().log + (m_kind ? "/neutron_" : "/gamma_") + std::to_string(threads[m_kind]++) + ".txt").c_str(), "w");
      }
    }

    static bool late(double t, const G4ThreeVector& x, double limit) {  // as in Geant5Window.cpp
      const double d = t - limit;
      return d > 0 && d * d * CLHEP::c_squared > x.mag2();
    }

    // The calls of one slab of the walk with --slab-walk-jump. A call of G4GammaGeneralProcess is replaced by the arithmetic of its
    // PostStepGetPhysicalInteractionLength (Geant4 11.3.2) when the same couple was met earlier in the walk and no new counter is drawn;
    // that of G4UserSpecialCuts by its value in that couple, since it reads only the volume of the track, its length, time and energy,
    // and the walk refuses slabs with limits (g5s006). The caches inside the process stay as the last real call set them: the Geant4
    // step after the walk calls it again before any interaction, with the couple and energy of the slab, and recomputes or reuses
    // values of the same couple and energy (docs/benchmarks/slab_jump.md, review of the design).
    double jumpCalls(const G4Track& track, double prev, const G4MaterialCutsCouple* couple) {
      int c = 0;
      while (c < m_jn && m_jc[c] != couple) ++c;
      if (c == m_jn && m_jn < kMaxCouples) {
        m_jc[m_jn] = couple;
        for (int i = 0; i < kMaxProc; ++i) m_jHave[m_jn][i] = false;
        c = m_jn++;
      }
      const bool known = c < kMaxCouples;
      double length = DBL_MAX;
      for (std::size_t i = 0; i < m_proc.size(); ++i) {
        G4VProcess* proc = m_proc[i];
        if (known && m_jHave[c][i]) {
          if (m_type[i] == kStateless && m_cutsFixed) { length = std::min(length, m_jRet[c][i]); ++m_jumped; continue; }
          if (m_type[i] == kGammaGeneral) {
            double& left = ProcessState::left(*proc);
            double& len = ProcessState::length(*proc);
            const double mfp = m_jMfp[c][i];
            if (!(mfp < DBL_MAX)) {                       // zero cross section in this couple
              left = -1.0; len = DBL_MAX;
              ++m_jumped;
              continue;                                   // proposes DBL_MAX
            }
            if (left >= 0.0) {
              if (len < DBL_MAX) left = std::max(left - prev / len, 0.0);
              len = mfp;
              length = std::min(length, left * len);
              ++m_jumped;
              continue;
            }
          }
        }
        G4ForceCondition condition = NotForced;
        const double r = proc->PostStepGPIL(track, prev, &condition);
        if (condition != NotForced) G4Exception("G5SlabWalk", "g5s004", FatalException, "forced process on a neutral particle");
        length = std::min(length, r);
        ++m_called;
        if (known) { m_jHave[c][i] = true; m_jMfp[c][i] = ProcessState::length(*proc); m_jRet[c][i] = r; }
      }
      return length;
    }

    // The calls of one slab of the walk with --slab-walk-profile, in the same order and with the same arguments.
    double profiledCalls(const G4Track& track, double prev, const G4MaterialCutsCouple* couple, bool timed) {
      JumpKind& s = *m_jump;
      ++s.slabs;
      if (timed) ++s.timedSlabs;
      const bool exact = settings().profile == 2;
      int c = 0;
      while (c < m_nc && m_couple[c] != couple) ++c;
      const bool known = c < m_nc;
      if (!known && m_nc < kMaxCouples) {
        m_couple[m_nc] = couple;
        for (int i = 0; i < kMaxProc; ++i) m_have[m_nc][i] = false;
        c = m_nc++;
      }
      int tc = 0;
      while (tc < m_tnc && m_tCouple[tc] != couple) ++tc;
      if (tc == m_tnc && m_tnc < kMaxCouples) {
        m_tCouple[m_tnc] = couple;
        for (int i = 0; i < kMaxProc; ++i) m_tHave[m_tnc][i] = false;
        tc = m_tnc++;
      }
      double length = DBL_MAX;
      for (std::size_t i = 0; i < m_proc.size(); ++i) {
        G4VProcess* proc = m_proc[i];
        JumpProc& q = s.p[i];
        const double left0 = ProcessState::left(*proc), len0 = ProcessState::length(*proc);
        double left = 0, len = 0, out = 0;
        int how = 0;
        const std::uint64_t t0 = timed ? tick() : 0;
        if (c < kMaxCouples && m_have[c][i]) how = predict(s.types[i], left0, len0, prev, m_mfp[c][i], m_ret[c][i], left, len, out);
        else if (tc < kMaxCouples && m_tHave[tc][i] && predict(s.types[i], left0, len0, prev, m_tMfp[tc][i], m_tRet[tc][i], left, len, out) == 2) how = 3;
        const std::uint64_t t1 = timed ? tick() : 0;
        const std::uint64_t h0 = exact ? engineHash() : 0;
        const std::uint64_t t2 = timed ? tick() : 0;
        G4ForceCondition condition = NotForced;
        const double r = proc->PostStepGPIL(track, prev, &condition);
        const std::uint64_t t3 = timed ? tick() : 0;
        if (condition != NotForced) G4Exception("G5SlabWalk", "g5s004", FatalException, "forced process on a neutral particle");
        length = std::min(length, r);
        const double left1 = ProcessState::left(*proc), len1 = ProcessState::length(*proc);
        const bool moved = exact && engineHash() != h0;
        ++q.calls;
        if (how == 0) ++q.first;
        else if (how == 1) ++q.draws;
        else if (how == 3) {
          ++q.byTrack;
          if (sameBits(left, left1) && sameBits(len, len1) && sameBits(out, r)) ++q.byTrackSame; else ++q.byTrackDiffer;
        } else {
          ++q.predicted;
          if (sameBits(left, left1) && sameBits(len, len1) && sameBits(out, r)) ++q.same; else ++q.differ;
          if (moved) ++q.engineMoved;
        }
        if (how != 2 && how != 3 && moved) ++q.drew;
        if (timed) {
          ++q.timed;
          q.tPredict += double(t1 - t0);
          q.tCall += double(t3 - t2);
          if (how == 2) { ++q.timedPredicted; q.tCallPredicted += double(t3 - t2); }
          if (how == 3) { ++q.timedByTrack; q.tCallByTrack += double(t3 - t2); }
        }
        if (c < kMaxCouples) { m_have[c][i] = true; m_mfp[c][i] = len1; m_ret[c][i] = r; }
        if (tc < kMaxCouples) { m_tHave[tc][i] = true; m_tMfp[tc][i] = len1; m_tRet[tc][i] = r; }
      }
      return length;
    }

    // Walks the track to the entry of the slab where the next Geant4 step has to start. Returns the planes crossed.
    int walk(G4Track* track, G4SteppingManager* sm) {
      const G4VTouchable* touch = track->GetNextTouchable();
      if (touch == nullptr || touch->GetVolume() == nullptr) return 0;
      const Geometry& geo = geometry();
      const std::size_t id = touch->GetVolume()->GetLogicalVolume()->GetInstanceID();
      if (id >= geo.of.size() || geo.of[id].first < 0) return 0;
      const Stack& st = geo.stacks[geo.of[id].first];
      int k = geo.of[id].second;
      const G4NavigationHistory* h = touch->GetHistory();
      const G4ThreeVector dir = track->GetMomentumDirection();
      G4AffineTransform tf = h->GetTopTransform();           // of the slab; the rotation is that of the stave
      const G4ThreeVector d = tf.TransformAxis(dir);
      if (std::abs(d[st.axis]) < kMinCos) return 0;
      const G4ThreeVector stave = h->GetTransform(h->GetDepth() - 2).NetTranslation();

      const int dk = d[st.axis] > 0 ? 1 : -1, nk = int(st.slabs.size());
      const double limit = settings().late, velocity = sm->GetStep()->GetPostStepPoint()->GetVelocity();
      const double lorentz = track->GetDynamicParticle()->GetMass() / track->GetTotalEnergy();
      G4StepPoint* pre = sm->GetStep()->GetPreStepPoint();
      Motion m{track->GetPosition(), track->GetGlobalTime(), track->GetLocalTime(), track->GetProperTime(), track->GetTrackLength(), sm->GetfPreviousStepSize()};
      const Motion start = m;
      G4ThreeVector p = tf.TransformPoint(m.x);
      int n = 0;
      const bool shadow = settings().mode == Shadow;
      State before, entry;
      Reason reason = Other;
      const G4Material* mat0 = pre->GetMaterial();
      const G4MaterialCutsCouple* couple0 = pre->GetMaterialCutsCouple();
      if (shadow) before = state();
      bool timed = false;
      m_jn = 0;
      if (m_jumpOn) {
        // G4UserSpecialCuts reads the limits of the volume of the track (the start of the walk). With a limit on the time, track
        // length or energy its value changes along the walk, and the call is not replaced.
        G4UserLimits* l = track->GetVolume() ? track->GetVolume()->GetLogicalVolume()->GetUserLimits() : nullptr;
        m_cutsFixed = !l || !(l->GetUserMaxTrackLength(*track) < DBL_MAX || l->GetUserMaxTime(*track) < DBL_MAX || l->GetUserMinEkine(*track) > 0);
      }
      if (m_jump) {
        m_nc = 0;
        ++m_jump->walks;
        const int ev = G4EventManager::GetEventManager()->GetConstCurrentEvent()->GetEventID();
        if (ev != m_tEvent || track->GetTrackID() != m_tId || track->GetKineticEnergy() != m_tEnergy) {
          m_tEvent = ev; m_tId = track->GetTrackID(); m_tEnergy = track->GetKineticEnergy(); m_tnc = 0;
        }
        timed = settings().profile == 1 && (m_jumpWalks++ & 7) == 0;
        if (timed) {
          ++m_jump->timedWalks;
          const std::uint64_t a = tick(), b = tick();
          ++m_jump->emptyPairs; m_jump->tEmpty += double(b - a);
        }
      }
      while (true) {
        const Slab& slab = st.slabs[k];
        if (shadow) entry = state();
        // The processes take the material from the pre-step point. Geant4 sets it again at the next step.
        pre->SetMaterial(slab.lv->GetMaterial());
        pre->SetMaterialCutsCouple(slab.lv->GetMaterialCutsCouple());
        double length = DBL_MAX;
        G4ForceCondition condition;
        if (m_jump) length = profiledCalls(*track, m.previous, slab.lv->GetMaterialCutsCouple(), timed);
        else if (m_jumpOn) length = jumpCalls(*track, m.previous, slab.lv->GetMaterialCutsCouple());
        else
          for (G4VProcess* proc : m_proc) {
            condition = NotForced;
            length = std::min(length, proc->PostStepGPIL(*track, m.previous, &condition));
            if (condition != NotForced) G4Exception("G5SlabWalk", "g5s004", FatalException, "forced process on a neutral particle");
          }
        const int next = k + dk;
        if (next < 0 || next >= nk) break;
        // G4NormalNavigation::ComputeStep for a volume without daughters
        G4bool valid;
        G4ThreeVector normal;
        const double path = slab.solid->DistanceToOut(p, d, true, &valid, &normal);
        if (length <= path) {
          // The track can still leave through the side of the slab: then path is the way to the side. So this is an
          // interaction unless the two are equal. Geant4 decides.
          reason = length < path ? Interaction : Other;
          break;
        }
        if (!(path > kShort)) break;
        // G4Transportation and G4ParticleChangeForTransport
        Motion e;
        e.x = m.x + path * dir;
        const double dt = path / velocity, local = m.local + dt;
        e.global = m.global + (local - m.local);
        e.local = m.local + (local - m.local);
        e.proper = m.proper + dt * lorentz;
        e.length = m.length + path;
        e.previous = path;
        // G4AffineTransform::InverseProduct for the layer, then for the slice
        const Slab& after = st.slabs[next];
        const G4ThreeVector shift = (stave - after.layer->GetTranslation()) - after.slice->GetTranslation();
        tf.SetNetTranslation(shift);
        const G4ThreeVector q = tf.TransformPoint(e.x);
        const double u = std::abs(q[st.u]), w = q[st.w];
        if (u > slab.a + slab.b * w - kSide || std::abs(w) > slab.h - kSide) { reason = SideExit; break; }
        if (u > after.a + after.b * w - kSide || std::abs(w) > after.h - kSide) break;
        if (limit > 0 && late(e.global, e.x, limit)) {
          if (!shadow) counters().late[m_kind].fetch_add(1, std::memory_order_relaxed);
          reason = Window;
          break;
        }
        m = e;
        p = q;
        k = next;
        ++n;
        if (!shadow) track->AddTrackLength(path);
        m.set(track);                  // for the processes: the time limit of neutrons reads the global time
      }
      if (shadow) {
        restore(before);
        start.set(track);
        pre->SetMaterial(const_cast<G4Material*>(mat0));
        pre->SetMaterialCutsCouple(couple0);
        m_pred.planes = n; m_pred.lv = st.slabs[k].lv; m_pred.m = m; m_pred.dir = dir; m_pred.energy = track->GetKineticEnergy();
        m_pred.shift = (stave - st.slabs[k].layer->GetTranslation()) - st.slabs[k].slice->GetTranslation();
        m_pred.velocity = velocity; m_pred.reason = reason; m_pred.arrived = false; m_pred.at = entry;
        return 0;
      }
      if (n == 0) {
        previousStep(*sm) = 0;
        return 0;
      }
      // The touchable of the slab, as the navigator builds it.
      G4NavigationHistory to(*h);
      to.BackLevel(2);
      to.NewLevel(st.slabs[k].layer, kNormal, st.slabs[k].layer->GetCopyNo());
      to.NewLevel(st.slabs[k].slice, kNormal, st.slabs[k].slice->GetCopyNo());
      track->SetTouchableHandle(G4TouchableHandle(new G4TouchableHistory(to)));
      // SetInitialStep writes the vertex at step number 0 and the first touchable of a primary: the step number comes
      // first, the touchable is put back.
      const G4TouchableHandle origin = track->GetOriginTouchableHandle();
      for (int i = 0; i < n; ++i) track->IncrementCurrentStepNumber();
      sm->SetInitialStep(track);
      track->SetOriginTouchableHandle(origin);
      sm->GetStep()->GetPostStepPoint()->SetStepStatus(fGeomBoundary);
      sm->GetStep()->GetPostStepPoint()->SetProcessDefinedStep(m_transport);
      sm->GetStep()->GetPreStepPoint()->SetStepStatus(fGeomBoundary);
      if (track->GetVolume() == nullptr || track->GetVolume()->GetLogicalVolume() != st.slabs[k].lv)
        G4Exception("G5SlabWalk", "g5s005", FatalException, "Geant4 locates another volume at the end of a walk");
      return n;
    }

    // Shadow mode: called after every stock step while a prediction is pending.
    void compare(const G4Track* track, G4SteppingManager* sm) {
      ShadowTotals& t = shadowTotals();
      const bool boundary = track->GetStep()->GetPostStepPoint()->GetStepStatus() == fGeomBoundary, alive = track->GetTrackStatus() == fAlive;
      if (m_pred.arrived) {                             // the step after the arrival
        // The window ends the track at the far plane. A neutron is also stopped by the time limit of its physics list.
        const bool ok = m_pred.reason == Interaction ? !boundary : m_pred.reason == SideExit ? boundary : m_pred.reason == Window ? boundary && !alive : true;
        std::lock_guard<std::mutex> lk(t.mtx);
        ++t.next[m_kind][m_pred.reason];
        t.nextMissed[m_kind][m_pred.reason] += !ok;
        m_pred.planes = 0;
        return;
      }
      if (!boundary || !alive) {                        // the stock run does not get there
        std::lock_guard<std::mutex> lk(t.mtx);
        ++t.walks[m_kind]; ++t.notCrossed[m_kind];
        m_pred.planes = 0; m_until = 0;
        return;
      }
      if (track->GetCurrentStepNumber() < m_until) return;
      const State now = state();
      const G4VTouchable* touch = track->GetNextTouchable();
      const Motion& m = m_pred.m;
      const auto differ = [](double a, double b) { return std::memcmp(&a, &b, sizeof a) != 0; };
      const auto differ3 = [&](const G4ThreeVector& a, const G4ThreeVector& b) { return differ(a.x(), b.x()) || differ(a.y(), b.y()) || differ(a.z(), b.z()); };
      bool f[kFields] = {};
      f[kPos] = differ3(track->GetPosition(), m.x);
      f[kDir] = differ3(track->GetMomentumDirection(), m_pred.dir);
      f[kEnergy] = differ(track->GetKineticEnergy(), m_pred.energy);
      f[kGlobal] = differ(track->GetGlobalTime(), m.global);
      f[kLocal] = differ(track->GetLocalTime(), m.local);
      f[kProper] = differ(track->GetProperTime(), m.proper);
      f[kLength] = differ(track->GetTrackLength(), m.length);
      f[kVelocity] = differ(track->GetVelocity(), m_pred.velocity);
      f[kPrevious] = differ(sm->GetfPreviousStepSize(), m.previous);
      for (std::size_t i = 0; i < m_proc.size(); ++i) {
        f[kLeft] |= differ(now.left[i], m_pred.at.left[i]);
        f[kMeanPath] |= differ(now.length[i], m_pred.at.length[i]);
      }
      f[kEngine] = now.engine != m_pred.at.engine;
      f[kVolume] = !touch || !touch->GetVolume() || touch->GetVolume()->GetLogicalVolume() != m_pred.lv;
      f[kTransform] = !touch || differ3(touch->GetHistory()->GetTopTransform().NetTranslation(), m_pred.shift);
      std::lock_guard<std::mutex> lk(t.mtx);
      ++t.walks[m_kind];
      t.planes[m_kind] += m_pred.planes;
      for (int i = 0; i < kFields; ++i) t.differ[m_kind][i] += f[i];
      t.pos[m_kind] = std::max(t.pos[m_kind], (track->GetPosition() - m.x).mag());
      t.time[m_kind] = std::max(t.time[m_kind], std::abs(track->GetGlobalTime() - m.global));
      m_pred.arrived = true;
      m_until += 1;                                     // look at one more step
    }

    // Test: every step that is not a boundary crossing, and the state of the random engine after it.
    void log(G4EventManager* em, const G4Track* track) {
      const G4StepPoint* post = track->GetStep()->GetPostStepPoint();
      if (post->GetStepStatus() == fGeomBoundary && track->GetTrackStatus() == fAlive) return;
      unsigned long h = 1469598103934665603UL;
      for (unsigned long x : G4Random::getTheEngine()->put()) h = (h ^ x) * 1099511628211UL;
      const G4ThreeVector& x = post->GetPosition();
      std::fprintf(m_log, "%d %d %s %d %.17g %.17g %.17g %.17g %.17g %lx\n", em->GetConstCurrentEvent()->GetEventID(), track->GetTrackID(),
                   post->GetProcessDefinedStep() ? post->GetProcessDefinedStep()->GetProcessName().c_str() : "none",
                   int(track->GetTrackStatus()), x.x(), x.y(), x.z(), post->GetGlobalTime(), post->GetKineticEnergy(), h);
    }
  };
}

// Set before the run. mode: see Mode above; log is a directory or nullptr (tests).
extern "C" void g5_slab_walk_profile(int profile) { settings().profile = profile; }
extern "C" void g5_slab_walk_jump(int on) { settings().jump = on != 0; }

extern "C" void g5_slab_walk(int gamma, int neutron, double late_ns, int mode, const char* log) {
  Settings& s = settings();
  s.gamma = gamma; s.neutron = neutron; s.late = late_ns * CLHEP::ns; s.mode = mode; s.log = log ? log : "";
}

// The slab of a logical volume for other parts of the plugin (Geant5ElectronManager.cpp, mode Shadow). Changes nothing.
struct G5SlabInfo { int axis, u, w; double half, a, b, h; const G4LogicalVolume *below, *above; };
bool g5_slab_info(const G4LogicalVolume* lv, G5SlabInfo& info) {
  const Geometry& geo = geometry();
  const std::size_t id = lv->GetInstanceID();
  if (id >= geo.of.size() || geo.of[id].first < 0) return false;
  const Stack& st = geo.stacks[geo.of[id].first];
  const int k = geo.of[id].second;
  const Slab& s = st.slabs[k];
  info = {st.axis, st.u, st.w, 0.5 * (s.hi - s.lo), s.a, s.b, s.h, k > 0 ? st.slabs[k - 1].lv : nullptr,
          k + 1 < int(st.slabs.size()) ? st.slabs[k + 1].lv : nullptr};
  return true;
}

class G5SlabWalkPhysics : public G4VPhysicsConstructor {
public:
  G5SlabWalkPhysics() : G4VPhysicsConstructor("G5SlabWalk") {}
  void ConstructParticle() override { G4Gamma::GammaDefinition(); G4Neutron::NeutronDefinition(); }
  void ConstructProcess() override {
    counters().used = true;
    if (settings().gamma) G4Gamma::Definition()->SetTrackingManager(new G5SlabWalkManager(0));
    if (settings().neutron) G4Neutron::Definition()->SetTrackingManager(new G5SlabWalkManager(1));
  }
};

DECLARE_GEANT4_PHYSICS(G5SlabWalkPhysics)

// --slab-check: are the staves of other regions (Prefix) stacks that the walk could cross (docs/benchmarks/short_tests.md, X28)? The
// checks of the walk, then random points: is a point of the region in a slab, and does the navigator of Geant4 reach the neighbour
// of the table, at the distance of the solid, if the straight line leaves through a plane away from the sides?
namespace dd4hep {
  namespace sim {
    class G5SlabCheckRunAction : public Geant4RunAction {
      std::string m_prefix = "HCal";
      int m_points = 20000000;

    public:
      G5SlabCheckRunAction(Geant4Context* c, const std::string& n) : Geant4RunAction(c, n) { declareProperty("Prefix", m_prefix); declareProperty("Points", m_points); }
      void begin(const G4Run*) override {
        static std::once_flag once;
        std::call_once(once, [this] { check(); });
      }
      void check() const {
        Geometry geo;
        geo.soft = true;
        geo.build(m_prefix);
        std::size_t slabs = 0;
        for (const Stack& st : geo.stacks) slabs += st.slabs.size();
        for (const auto& [what, n] : geo.problems) std::printf("G5_SLAB_CHECK problem: %s (%d times)\n", what.c_str(), n);
        G4Navigator nav;
        nav.SetWorldVolume(G4TransportationManager::GetTransportationManager()->GetNavigatorForTracking()->GetWorldVolume());
        std::uint64_t x = 88172645463325252ULL;
        auto u = [&x] { x ^= x << 13; x ^= x >> 7; x ^= x << 17; return double(x >> 11) * 0x1p-53; };
        long region = 0, inside = 0, planes = 0, wrong = 0, far = 0, side = 0, outer = 0, nextSide = 0;
        double worst = 0;
        std::map<std::string, long> elsewhere;
        for (int i = 0; i < m_points; ++i) {
          const G4ThreeVector p(14000 * (u() - 0.5), 14000 * (u() - 0.5), 14000 * (u() - 0.5));
          const double c = 2 * u() - 1, s = std::sqrt(1 - c * c), phi = 6.283185 * u();
          const G4ThreeVector dir(s * std::cos(phi), s * std::sin(phi), c);
          const G4VPhysicalVolume* pv = nav.LocateGlobalPointAndSetup(p, nullptr, false);
          if (!pv) continue;
          const G4LogicalVolume* lv = pv->GetLogicalVolume();
          if (!lv->GetRegion() || lv->GetRegion()->GetName().rfind(m_prefix, 0) != 0) continue;
          ++region;
          const std::size_t id = lv->GetInstanceID();
          if (id >= geo.of.size() || geo.of[id].first < 0) { ++elsewhere[lv->GetName()]; continue; }
          ++inside;
          const Stack& st = geo.stacks[geo.of[id].first];
          const int k = geo.of[id].second;
          const Slab& sl = st.slabs[k];
          const G4AffineTransform& tf = nav.GetGlobalToLocalTransform();
          const G4ThreeVector lp = tf.TransformPoint(p), ld = tf.TransformAxis(dir);
          const double d = sl.solid->DistanceToOut(lp, ld);
          const G4ThreeVector e = lp + d * ld;
          const double half = 0.5 * (sl.hi - sl.lo);
          if (std::abs(std::abs(e[st.axis]) - half) > 1e-9 || std::abs(e[st.w]) > sl.h - kSide || std::abs(e[st.u]) > sl.a + sl.b * e[st.w] - kSide) { ++side; continue; }
          const int next = e[st.axis] > 0 ? k + 1 : k - 1;
          if (next < 0 || next >= int(st.slabs.size())) { ++outer; continue; }
          // As the walk does: the point has to be inside the sides of the next slab too, because the layers have different widths.
          const Slab& after = st.slabs[next];
          const G4ThreeVector q = e + sl.slice->GetTranslation() + sl.layer->GetTranslation() - after.layer->GetTranslation() - after.slice->GetTranslation();
          if (std::abs(q[st.w]) > after.h - kSide || std::abs(q[st.u]) > after.a + after.b * q[st.w] - kSide) { ++nextSide; continue; }
          ++planes;
          double safety = 0;
          const double step = nav.ComputeStep(p, dir, 1e9, safety);
          nav.SetGeometricallyLimitedStep();
          const G4VPhysicalVolume* to = nav.LocateGlobalPointAndSetup(p + step * dir, &dir, true);
          worst = std::max(worst, std::abs(step - d));
          far += std::abs(step - d) > 1e-9;
          if (!to || to->GetLogicalVolume() != after.lv) { ++wrong; ++elsewhere[std::string("after a plane: ") + (to ? to->GetLogicalVolume()->GetName() : "nothing")]; }
        }
        for (const auto& [name, n] : elsewhere) std::printf("G5_SLAB_CHECK not in a slab: %s %ld points\n", name.c_str(), n);
        std::printf("G5_SLAB_CHECK region=%s staves=%zu slabs=%zu problems=%zu points=%ld in_slab=%ld side=%ld side_of_next=%ld end_of_stack=%ld plane_exits=%ld "
                    "wrong_neighbour=%ld distance_off=%ld worst_distance=%.3g\n", m_prefix.c_str(), geo.stacks.size(), slabs, geo.problems.size(), region, inside, side, nextSide, outer,
                    planes, wrong, far, worst);
      }
    };
  }  // namespace sim
}  // namespace dd4hep
using dd4hep::sim::G5SlabCheckRunAction;
DECLARE_GEANT4ACTION(G5SlabCheckRunAction)
