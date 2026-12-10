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
// Positions and times are the start of the walk plus one path length, not a sum over steps: equal to the stock
// values up to rounding. Steps left out are not seen by the stepping actions; in the stock run they deposit
// nothing. The number of steps of a track differs.
//
// Not used for a track at less than 1e-3 to the planes (cosine to the normal), where one slab is a long flight.

#include <DDG4/Factories.h>

#include <CLHEP/Units/PhysicalConstants.h>
#include <CLHEP/Units/SystemOfUnits.h>
#include <G4Box.hh>
#include <G4Event.hh>
#include <G4EventManager.hh>
#include <G4Gamma.hh>
#include <G4LogicalVolume.hh>
#include <G4LogicalVolumeStore.hh>
#include <G4Material.hh>
#include <G4NavigationHistory.hh>
#include <G4Neutron.hh>
#include <G4ProcessManager.hh>
#include <G4ProcessVector.hh>
#include <G4Region.hh>
#include <G4StackManager.hh>
#include <G4Step.hh>
#include <G4SteppingManager.hh>
#include <G4Track.hh>
#include <G4TrackingManager.hh>
#include <G4TransportationManager.hh>
#include <G4Trd.hh>
#include <G4UserTrackingAction.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VPhysicsConstructor.hh>
#include <G4VProcess.hh>
#include <G4VTouchable.hh>
#include <G4VTrackingManager.hh>
#include <Randomize.hh>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <mutex>
#include <string>
#include <unistd.h>
#include <vector>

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
  // NudgeFlight shifts every flight (start of a track and after each interaction) by kFlightNudge parts in 2^52 of each
  // coordinate, with changing sign: a control with differences as large and as frequent as those of the walk.
  enum Mode { Off = 0, Walk = 1, Shadow = 2, Nudge = 3, NudgeFlight = 4 };
  constexpr double kFlightNudge = 8;
  struct Settings { bool gamma = false, neutron = false; int mode = Walk; double late = 0; std::string log; };
  Settings& settings() { static Settings s; return s; }

  struct Slab {
    const G4LogicalVolume* lv;
    double lo, hi;             // along the normal, in the frame of the stave
    double a, b, h;            // sides: |u| < a + b * w and |w| < h
  };
  struct Stack {
    int axis = 2, u = 0, w = 1;  // normal and the two lateral axes
    std::vector<Slab> slabs;
  };
  constexpr double kSide = 1e-6 * CLHEP::mm;   // margin to the side of a layer
  constexpr double kMinCos = 1e-3;

  struct Geometry {
    std::vector<Stack> stacks;
    std::vector<std::pair<int, int>> of;       // logical volume instance -> stack, slab

    void fail(const std::string& what) { G4Exception("G5SlabWalk", "g5s001", FatalException, what.c_str()); }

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

    void build() {
      for (const G4LogicalVolume* stave : *G4LogicalVolumeStore::GetInstance()) {
        const G4Region* region = stave->GetRegion();
        if (!region || region->GetName().rfind("ECal", 0) != 0 || stave->GetName().find("stave_inner") == std::string::npos) continue;
        const std::size_t n = stave->GetNoDaughters();
        if (n < 2) fail("ECal stave without layers");
        Stack st;
        const G4ThreeVector d = stave->GetDaughter(1)->GetTranslation() - stave->GetDaughter(0)->GetTranslation();
        st.axis = std::abs(d.z()) > std::abs(d.y()) ? 2 : 1;
        st.w = st.axis == 1 ? 2 : 1;
        for (std::size_t i = 0; i < n; ++i) {
          const G4VPhysicalVolume* layer = stave->GetDaughter(i);
          const G4LogicalVolume* llv = layer->GetLogicalVolume();
          if (layer->GetRotation() && !layer->GetRotation()->isIdentity()) fail("rotated layer");
          for (std::size_t j = 0; j < llv->GetNoDaughters(); ++j) {
            const G4VPhysicalVolume* slice = llv->GetDaughter(j);
            if (slice->GetRotation() && !slice->GetRotation()->isIdentity()) fail("rotated slice");
            const G4LogicalVolume* slv = slice->GetLogicalVolume();
            if (slv->GetNoDaughters()) fail("slice with daughters");
            const G4ThreeVector t = layer->GetTranslation() + slice->GetTranslation();
            if (std::abs(t[st.u]) > 1e-9 || std::abs(t[st.w]) > 1e-9) fail("slice off the axis of the stave");
            Slab s{slv, 0, 0, 0, 0, 0};
            double half = 0;
            if (!sides(slv->GetSolid(), st.axis, half, s.a, s.b, s.h)) fail("unexpected solid " + slv->GetSolid()->GetEntityType());
            s.lo = t[st.axis] - half; s.hi = t[st.axis] + half;
            st.slabs.push_back(s);
          }
        }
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
      if (stacks.empty()) fail("no ECal stave found");
    }
  };
  const Geometry& geometry() {
    static Geometry g;
    static std::once_flag once;
    std::call_once(once, [] { g.build(); });
    return g;
  }

  struct Counters {
    std::atomic<long> tracks[2]{}, steps[2]{}, walks[2]{}, planes[2]{}, relocated[2]{}, late[2]{};
    bool used = false;
    ~Counters() {
      if (!used) return;
      const char* name[2] = {"gamma", "neutron"};
      for (int i = 0; i < 2; ++i)
        std::printf("G5_SLAB_WALK %s tracks=%ld geant4_steps=%ld walks=%ld planes_crossed=%ld located_in_other_volume=%ld "
                    "stopped_at_window=%ld\n", name[i], tracks[i].load(), steps[i].load(), walks[i].load(), planes[i].load(),
                    relocated[i].load(), late[i].load());
    }
  };
  Counters& counters() { static Counters c; return c; }

  struct ShadowTotals {
    std::mutex mtx;
    long walks[2] = {}, planes[2] = {}, notCrossed[2] = {}, volume[2] = {}, engine[2] = {}, interaction[2] = {}, interactions[2] = {}, sides[2] = {}, sideMissed[2] = {};
    double pos[2] = {}, time[2] = {}, left[2] = {};
    ~ShadowTotals() {
      const char* name[2] = {"gamma", "neutron"};
      for (int i = 0; i < 2; ++i)
        if (walks[i])
          std::printf("G5_SLAB_SHADOW %s walks=%ld planes=%ld stock_interacted_before=%ld other_volume=%ld other_engine_state=%ld "
                      "interactions_predicted=%ld not_there=%ld side_exits_predicted=%ld not_there=%ld max_dpos_mm=%.3g max_dtime_ns=%.3g max_dcounter=%.3g\n", name[i], walks[i],
                      planes[i], notCrossed[i], volume[i], engine[i], interactions[i], interaction[i], sides[i], sideMissed[i], pos[i], time[i], left[i]);
    }
  };
  ShadowTotals& shadowTotals() { static ShadowTotals t; return t; }

  class G5SlabWalkManager : public G4VTrackingManager {
    const int m_kind;                       // 0 photon, 1 neutron
    std::vector<G4VProcess*> m_proc;        // the discrete processes asked in the walk, in the order of Geant4
    bool m_ready = false;
    FILE* m_log = nullptr;

    struct State { std::vector<unsigned long> engine; std::vector<double> left, length; };
    struct Prediction {
      int planes = 0;                 // 0: none pending
      const G4LogicalVolume* lv = nullptr;
      G4ThreeVector pos;
      double time = 0;
      bool sideExit = false;          // an interaction was proposed, but past the side of the slab
      bool arrived = false;           // the stock run has reached this slab; the interaction is still to be checked
      bool interacts = false;         // stopped because a process proposed an interaction in this slab
      State at;                       // engine and counters on entry of the slab, before its processes are asked
    } m_pred;
    int m_until = 0;                  // shadow: no new prediction before this step number

    // Test log: the flight from one logged point to the next. In a run with all its steps (mode Off) also how the length
    // L of the flight depends on its start x and direction u. With the cross section sigma before and after each surface
    // of normal n at distance s: sigma_last dL = A dx + B du, A = sum (sigma - sigma') n/(n u), B = the same times s.
    struct Flight {
      G4ThreeVector x, u, n;
      double e = 0, t = 0, length = 0, minStep = DBL_MAX, minEdge = DBL_MAX;
      int steps = 0, planes = 0;
      bool surface = false, good = true;          // a surface is pending; all normals were valid
      std::vector<double> sigma;                  // per process, in the step before
      std::vector<G4ThreeVector> A, B;
    } m_f;

    void startFlight(const G4Track* track) {
      m_f = Flight();
      m_f.x = track->GetPosition(); m_f.u = track->GetMomentumDirection();
      m_f.e = track->GetKineticEnergy(); m_f.t = track->GetGlobalTime();
      m_f.sigma.assign(m_proc.size(), 0);
      m_f.A.assign(m_proc.size(), G4ThreeVector()); m_f.B.assign(m_proc.size(), G4ThreeVector());
    }
    void addStep(const G4Track* track) {           // after each Geant4 step
      const double step = track->GetStepLength();
      for (std::size_t i = 0; i < m_proc.size(); ++i) {
        const double len = ProcessState::length(*m_proc[i]);
        const double sigma = len > 0 && len < DBL_MAX ? 1 / len : 0;
        if (sigma == 0) { m_f.A[i] = m_f.B[i] = G4ThreeVector(); }   // a process with a zero cross section draws again
        else if (m_f.surface) {
          const double c = m_f.n.dot(m_f.u);
          if (std::abs(c) < 1e-12) m_f.good = false;
          else { const G4ThreeVector a = (m_f.sigma[i] - sigma) / c * m_f.n; m_f.A[i] += a; m_f.B[i] += m_f.length * a; }
        }
        m_f.sigma[i] = sigma;
      }
      m_f.length += step; m_f.minStep = std::min(m_f.minStep, step); ++m_f.steps;
      m_f.surface = track->GetStep()->GetPostStepPoint()->GetStepStatus() == fGeomBoundary;
      if (m_f.surface && settings().mode != Walk) {
        G4bool valid = false;
        m_f.n = G4TransportationManager::GetTransportationManager()->GetNavigatorForTracking()->GetGlobalExitNormal(track->GetPosition(), &valid);
        if (!valid || m_f.n.mag2() < 0.5) m_f.good = false;
      }
    }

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
      if (!m_ready) setup(pm);
      G4TrackVector* secondaries = tm->GimmeSecondaries();
      for (G4Track* s : *secondaries) delete s;
      secondaries->clear();
      const int mode = settings().mode;
      if (mode == Nudge) {
        G4ThreeVector x = track->GetPosition();
        x.setX(x.x() * (1 + 2.220446049250313e-16));
        track->SetPosition(x);
      }
      if (mode == NudgeFlight) nudgeFlight(track);
      sm->SetInitialStep(track);
      G4UserTrackingAction* ta = em->GetUserTrackingAction();
      if (ta) ta->PreUserTrackingAction(track);
      sm->GetProcessNumber();
      track->SetStep(sm->GetStep());
      pm->StartTracking(track);
      m_pred.planes = 0;
      m_until = 0;
      if (m_log) startFlight(track);
      long steps = 0, walks = 0, planes = 0;
      while (track->GetTrackStatus() == fAlive || track->GetTrackStatus() == fStopButAlive) {
        if (track->GetTrackStatus() == fAlive) {
          if (mode == Walk) {
            if (const int n = walk(track, sm)) { ++walks; planes += n; m_f.planes += n; }
          } else if (mode == Shadow && track->GetCurrentStepNumber() >= m_until) {
            walk(track, sm);
            if (m_pred.planes) m_until = track->GetCurrentStepNumber() + m_pred.planes;
          }
        }
        track->IncrementCurrentStepNumber();
        sm->Stepping();
        ++steps;
        if (mode == Shadow && m_pred.planes) compare(track);
        if (m_log) { addStep(track); log(em, track); }
        if (mode == NudgeFlight && track->GetTrackStatus() == fAlive && sm->GetStep()->GetPostStepPoint()->GetStepStatus() != fGeomBoundary) {
          nudgeFlight(track);
          sm->GetStep()->GetPostStepPoint()->SetPosition(track->GetPosition());
          m_f.x = track->GetPosition();
        }
      }
      pm->EndTracking();
      if (ta) ta->PostUserTrackingAction(track);
      Counters& c = counters();
      c.tracks[m_kind].fetch_add(1, std::memory_order_relaxed);
      c.steps[m_kind].fetch_add(steps, std::memory_order_relaxed);
      c.walks[m_kind].fetch_add(walks, std::memory_order_relaxed);
      c.planes[m_kind].fetch_add(planes, std::memory_order_relaxed);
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
      geometry();
      static std::mutex mtx;
      std::lock_guard<std::mutex> lk(mtx);
      static bool printed[2] = {false, false};
      const G4ProcessVector* v = pm->GetPostStepProcessVector(typeGPIL);
      std::string names;
      for (G4int i = 0; i < G4int(v->size()); ++i) {
        G4VProcess* p = (*v)[i];
        if (p == nullptr) continue;
        if (p->GetProcessType() == fTransportation) continue;  // proposes no length in PostStep
        // A step limit depends on the volume of the track, which the walk does not change: not supported.
        if (p->GetProcessType() == fGeneral && p->GetProcessSubType() == 401)
          G4Exception("G5SlabWalk", "g5s002", FatalException, "step limiter on a neutral particle");
        m_proc.push_back(p);
        names += " " + p->GetProcessName() + "(" + std::to_string(p->GetProcessType()) + "," + std::to_string(p->GetProcessSubType()) + ")";
      }
      if (!printed[m_kind]) std::printf("G5_SLAB_WALK %s processes:%s\n", m_kind ? "neutron" : "gamma", names.c_str());
      printed[m_kind] = true;
      if (!settings().log.empty()) {
        static std::atomic<int> threads[2]{};
        m_log = std::fopen((settings().log + (m_kind ? "/neutron_" : "/gamma_") + std::to_string(threads[m_kind]++) + ".txt").c_str(), "w");
      }
    }

    static void nudgeFlight(G4Track* track) {
      G4ThreeVector x = track->GetPosition();
      const int h = track->GetTrackID() * 7 + track->GetCurrentStepNumber() * 13;
      for (int i = 0; i < 3; ++i) x[i] *= 1 + ((h >> i) & 1 ? 1 : -1) * kFlightNudge * 2.220446049250313e-16;
      track->SetPosition(x);
    }

    static bool late(double t, const G4ThreeVector& x, double limit) {  // as in Geant5Window.cpp
      const double d = t - limit;
      return d > 0 && d * d * CLHEP::c_squared > x.mag2();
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
      const G4AffineTransform& toStave = h->GetTransform(h->GetDepth() - 2);
      const G4ThreeVector pos = track->GetPosition(), dir = track->GetMomentumDirection();
      const G4ThreeVector d = toStave.TransformAxis(dir);
      const double dn = d[st.axis];
      if (std::abs(dn) < kMinCos) return 0;
      const G4ThreeVector p = toStave.TransformPoint(pos);

      const int dk = dn > 0 ? 1 : -1, nk = int(st.slabs.size());
      const double v = track->GetVelocity(), t0 = track->GetGlobalTime(), limit = settings().late;
      G4StepPoint* pre = sm->GetStep()->GetPreStepPoint();
      double s = 0, prev = sm->GetfPreviousStepSize();
      int n = 0;
      const bool shadow = settings().mode == Shadow;
      State before, entry;
      bool interacts = false, sideExit = false;
      const G4Material* mat0 = pre->GetMaterial();
      const G4MaterialCutsCouple* couple0 = pre->GetMaterialCutsCouple();
      if (shadow) before = state();
      while (true) {
        const Slab& slab = st.slabs[k];
        if (shadow) entry = state();
        // The processes take the material from the pre-step point. Geant4 sets it again at the next step.
        pre->SetMaterial(slab.lv->GetMaterial());
        pre->SetMaterialCutsCouple(slab.lv->GetMaterialCutsCouple());
        double length = DBL_MAX;
        G4ForceCondition condition;
        for (G4VProcess* proc : m_proc) length = std::min(length, proc->PostStepGPIL(*track, prev, &condition));
        prev = 0;
        const int next = k + dk;
        if (next < 0 || next >= nk) break;
        const double end = ((dk > 0 ? slab.hi : slab.lo) - p[st.axis]) / dn;
        const double path = std::max(end - s, 0.0);
        if (length <= path) {
          // The track can still leave through the side of the slab before it interacts. The Geant4 step decides;
          // the shadow mode counts the two cases apart.
          const double at = s + length;
          interacts = std::abs(p[st.u] + at * d[st.u]) < slab.a + slab.b * (p[st.w] + at * d[st.w]) && std::abs(p[st.w] + at * d[st.w]) < slab.h;
          sideExit = !interacts;
          break;
        }
        const double u = std::abs(p[st.u] + end * d[st.u]), w = p[st.w] + end * d[st.w];
        const Slab& after = st.slabs[next];
        if (u > slab.a + slab.b * w - kSide || std::abs(w) > slab.h - kSide) break;
        if (u > after.a + after.b * w - kSide || std::abs(w) > after.h - kSide) break;
        if (limit > 0 && late(t0 + end / v, pos + end * dir, limit)) {
          if (!shadow) counters().late[m_kind].fetch_add(1, std::memory_order_relaxed);
          break;
        }
        if (m_log) {
          m_f.minStep = std::min(m_f.minStep, path);
          m_f.minEdge = std::min({m_f.minEdge, slab.a + slab.b * w - u, slab.h - std::abs(w)});
        }
        s = std::max(end, s);
        prev = path;
        k = next;
        ++n;
        track->SetGlobalTime(t0 + s / v);  // read by the neutron time limit of the physics list
      }
      if (shadow) {
        restore(before);
        track->SetGlobalTime(t0);
        pre->SetMaterial(const_cast<G4Material*>(mat0));
        pre->SetMaterialCutsCouple(couple0);
        m_pred.planes = n; m_pred.lv = st.slabs[k].lv; m_pred.pos = pos + s * dir; m_pred.time = t0 + s / v;
        m_pred.interacts = interacts; m_pred.sideExit = sideExit; m_pred.arrived = false; m_pred.at = entry;
        return 0;
      }
      if (n == 0) {
        previousStep(*sm) = 0;
        return 0;
      }
      track->SetPosition(pos + s * dir);
      track->SetLocalTime(track->GetLocalTime() + s / v);
      if (const double m = track->GetDynamicParticle()->GetMass(); m > 0)
        track->SetProperTime(track->GetProperTime() + s / v * m / track->GetTotalEnergy());
      track->AddTrackLength(s);
      track->SetTouchableHandle(track->GetNextTouchableHandle());
      sm->SetInitialStep(track);
      sm->GetStep()->GetPostStepPoint()->SetStepStatus(fGeomBoundary);
      sm->GetStep()->GetPreStepPoint()->SetStepStatus(fGeomBoundary);
      if (track->GetVolume() == nullptr || track->GetVolume()->GetLogicalVolume() != st.slabs[k].lv)
        counters().relocated[m_kind].fetch_add(1, std::memory_order_relaxed);
      return n;
    }

    // Shadow mode: called after every stock step while a prediction is pending.
    void compare(const G4Track* track) {
      ShadowTotals& t = shadowTotals();
      // The step status, not the track status: the readout window stops a track at the end of a boundary step.
      const bool boundary = track->GetStep()->GetPostStepPoint()->GetStepStatus() == fGeomBoundary;
      if (m_pred.arrived) {                             // one step after the arrival
        std::lock_guard<std::mutex> lk(t.mtx);
        if (m_pred.interacts) t.interaction[m_kind] += boundary;
        else t.sideMissed[m_kind] += !boundary;
        m_pred.planes = 0;
        return;
      }
      const int left = m_until - track->GetCurrentStepNumber();
      if (left > 0 || !boundary) {                      // on the way
        if (boundary) return;
        std::lock_guard<std::mutex> lk(t.mtx);
        ++t.walks[m_kind]; ++t.notCrossed[m_kind];
        m_pred.planes = 0; m_until = 0;
        return;
      }
      {                                                 // the entry of the slab where the walk stopped
        const State now = state();
        const G4VPhysicalVolume* pv = track->GetNextVolume();
        std::lock_guard<std::mutex> lk(t.mtx);
        ++t.walks[m_kind];
        t.planes[m_kind] += m_pred.planes;
        t.volume[m_kind] += !pv || pv->GetLogicalVolume() != m_pred.lv;
        t.engine[m_kind] += now.engine != m_pred.at.engine;
        t.pos[m_kind] = std::max(t.pos[m_kind], (track->GetPosition() - m_pred.pos).mag());
        t.time[m_kind] = std::max(t.time[m_kind], std::abs(track->GetGlobalTime() - m_pred.time));
        for (std::size_t i = 0; i < m_proc.size(); ++i)
          t.left[m_kind] = std::max(t.left[m_kind], std::abs(now.left[i] - m_pred.at.left[i]));
        if (m_pred.interacts || m_pred.sideExit) { ++(m_pred.interacts ? t.interactions : t.sides)[m_kind]; m_pred.arrived = true; m_until += 1; }   // look at one more step
        else m_pred.planes = 0;
      }
    }

    // Test: every step that is not a boundary crossing, and the state of the random engine after it.
    void log(G4EventManager* em, const G4Track* track) {
      const G4StepPoint* post = track->GetStep()->GetPostStepPoint();
      if (post->GetStepStatus() == fGeomBoundary && track->GetTrackStatus() == fAlive) return;
      unsigned long h = 1469598103934665603UL;
      for (unsigned long x : G4Random::getTheEngine()->put()) h = (h ^ x) * 1099511628211UL;
      const G4ThreeVector& x = post->GetPosition();
      // The columns after the engine state describe the flight that ends here (bench/telemetry/slab_walk_residual.py).
      int q = -1;
      for (std::size_t i = 0; i < m_proc.size(); ++i) if (m_proc[i] == post->GetProcessDefinedStep()) q = int(i);
      if (q < 0 && m_kind == 0) for (std::size_t i = 0; i < m_proc.size(); ++i) if (m_proc[i]->GetProcessType() == fElectromagnetic) q = int(i);
      const bool surface = post->GetStepStatus() == fGeomBoundary;
      const G4ThreeVector A = surface || q < 0 ? G4ThreeVector() : m_f.A[q], B = surface || q < 0 ? G4ThreeVector() : m_f.B[q];
      const double sigma = q < 0 ? 0 : m_f.sigma[q];
      double toPlane = -1, toEdge = -1;                 // of the end point, in the slab where the last step started
      const G4VTouchable* touch = track->GetStep()->GetPreStepPoint()->GetTouchable();
      const G4LogicalVolume* lv = touch && touch->GetVolume() ? touch->GetVolume()->GetLogicalVolume() : nullptr;
      const Geometry& geo = geometry();
      if (lv && std::size_t(lv->GetInstanceID()) < geo.of.size() && geo.of[lv->GetInstanceID()].first >= 0) {
        const Stack& st = geo.stacks[geo.of[lv->GetInstanceID()].first];
        const Slab& slab = st.slabs[geo.of[lv->GetInstanceID()].second];
        const G4NavigationHistory* h = touch->GetHistory();
        const G4ThreeVector p = h->GetTransform(h->GetDepth() - 2).TransformPoint(x);
        toPlane = std::min(p[st.axis] - slab.lo, slab.hi - p[st.axis]);
        toEdge = std::min(slab.a + slab.b * p[st.w] - std::abs(p[st.u]), slab.h - std::abs(p[st.w]));
      }
      std::fprintf(m_log, "%d %d %s %d %.17g %.17g %.17g %.17g %.17g %lx", em->GetConstCurrentEvent()->GetEventID(), track->GetTrackID(),
                   post->GetProcessDefinedStep() ? post->GetProcessDefinedStep()->GetProcessName().c_str() : "none",
                   int(track->GetTrackStatus()), x.x(), x.y(), x.z(), post->GetGlobalTime(), post->GetKineticEnergy(), h);
      std::fprintf(m_log, " %.17g %.17g %.17g %.17g %.17g %.17g %.17g %s %d %d %d %d %.10g %.10g %.10g %.10g %.10g %.10g %.10g %.10g %.10g %.10g %.4g %.4g %.4g %.4g\n",
                   m_f.x.x(), m_f.x.y(), m_f.x.z(), m_f.u.x(), m_f.u.y(), m_f.u.z(), m_f.e, lv ? lv->GetName().c_str() : "none",
                   m_f.steps, m_f.planes, int(surface), int(m_f.good), sigma, A.x(), A.y(), A.z(), B.x(), B.y(), B.z(), m_f.n.x(), m_f.n.y(), m_f.n.z(),
                   m_f.minStep, m_f.minEdge, toPlane, toEdge);
      startFlight(track);
    }
  };
}

// Set before the run. mode: see Mode above; log is a directory or nullptr (tests).
extern "C" void g5_slab_walk(int gamma, int neutron, double late_ns, int mode, const char* log) {
  Settings& s = settings();
  s.gamma = gamma; s.neutron = neutron; s.late = late_ns * CLHEP::ns; s.mode = mode; s.log = log ? log : "";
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
