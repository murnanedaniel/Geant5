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
// Second part, per track: every track is counted in a cell of particle, region, material, energy and global time at its birth, and its
// distance along the normal of an ECal or HCal stave to the nearest sensitive layer of that stave (g5_sensitive_distance of
// Geant5SlabWalk.cpp). A cell sums the own time of the tracks whose own subtree is invisible and of the others, so it shows where a
// certificate that holds later in the life of a subtree could act.
//
// Third part, with the property Dump: one record per track at the end of each event, in <OutDir>/tracks_<process>_<thread>.bin, for a
// study offline of a decision at birth (docs/benchmarks/invisible_subtrees.md). Features at birth: particle, region, material, energy,
// position, direction, global time, the distances along the stave normal to the nearest sensitive slab above and below, the distance
// to the surface of the volume if it has no daughters, the depth in the stave. Subtree sums: time, tracks, deposits in sensitive
// volumes within the readout window by calorimeter and third of depth, deposit steps in other sensitive volumes, tracks that the truth
// record keeps or could keep. Record of 152 bytes, little endian, see struct Rec.
//
// Output: <OutDir>/invisible_<process>_<thread>.json at the end of the run, sums by root class and the cells. The census changes no random number and no track.
#include <DD4hep/Detector.h>
#include <DDG4/Geant4Context.h>
#include <DDG4/Factories.h>
#include <DDG4/Geant4EventAction.h>
#include <DDG4/Geant4Data.h>
#include <DDG4/Geant4HitCollection.h>
#include <DDG4/Geant4Particle.h>
#include <DDG4/Geant4StackingAction.h>
#include <DDG4/Geant4RunAction.h>
#include <DDG4/Geant4SteppingAction.h>
#include <DDG4/Geant4TrackingAction.h>

#include <CLHEP/Units/SystemOfUnits.h>
#include <G4Electron.hh>
#include <G4Event.hh>
#include <G4HCofThisEvent.hh>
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
#include <G4Material.hh>
#include <G4VSensitiveDetector.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VSolid.hh>
#include <G4VTouchable.hh>

#include <algorithm>
#include <mutex>
#include <cstring>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <map>
#include <string>
#include <unistd.h>
#include <unordered_map>
#include <vector>

bool g5_sensitive_planes(const G4LogicalVolume* lv, const G4ThreeVector& local, double& up, double& down, int& axis, double& depth);   // Geant5SlabWalk.cpp
double g5_slab_depth(const G4LogicalVolume* lv);

namespace {
  using Clock = std::chrono::steady_clock;
  constexpr int kPart = 5, kWhere = 4, kE = 14, kRule = 3;     // e- e+ gamma neutron other; tracker ECal HCal other; 2 bins per decade from 10 keV
  const char* const kPartName[kPart] = {"e-", "e+", "gamma", "neutron", "other"};
  const char* const kWhereName[kWhere] = {"tracker", "ecal", "hcal", "other"};
  int ebin(double mev) { return std::clamp(int(std::floor((std::log10(std::max(mev, 1e-9)) + 2) * 2)), 0, kE - 1); }

  struct Track { int32_t parent = -1; uint8_t part = 4, where = 3, flags = 0, rule = 0; float e = 0; double ns = 0; int32_t steps = 0;
                 uint16_t mat = 0; uint8_t tbin = 0, dbin = 0;
                 float x = 0, y = 0, z = 0, dx = 0, dy = 0, dz = 0, t = 0, up = -1, down = -1, along = -1, safety = -1, depth = -1;
                 float dep[12] = {}; float other = 0; };
  struct Rec {
    int32_t event, id, parent; uint8_t part, where, flags, tbin; uint16_t mat, pad;
    float e, x, y, z, dx, dy, dz, t, up, down, along, safety, depth, ownNs, subNs, subTracks;
    float subDep[12]; float subOther, subTruth;
  };
  static_assert(sizeof(Rec) == 140);
  enum : uint8_t { kOwnVisible = 1, kOwnRecorded = 2, kSubShown = 4, kInSensitive = 8, kOwnTruth = 16 };
  bool dump = false;
  std::string dumpDir;
  double window = 25 * CLHEP::ns;
  constexpr double kTimeEdges[] = {1, 3, 10, 25.5, 100};                    // ns, global time at birth: 6 bins
  constexpr double kDistEdges[] = {0.5, 1, 2, 5, 10, 20, 50};               // mm: bins 2 to 9; 0 outside the staves, 1 in a sensitive slab
  int tbinOf(double ns) { int b = 0; for (double e : kTimeEdges) if (ns >= e) ++b; return b; }
  int dbinOf(double mm) { if (mm < 0) return 0; if (mm == 0) return 1; int b = 2; for (double e : kDistEdges) if (mm >= e) ++b; return b; }
  struct Cell { double tracks = 0, invTracks = 0, nsInv = 0, nsVis = 0, roots = 0, rootNs = 0; };
  enum : uint8_t { kVisible = 1, kRecorded = 2, kSeen = 4 };
  struct Sum { double roots = 0, tracks = 0, steps = 0, ns = 0; };

  struct State {
    std::vector<Track> track;              // by track id
    Clock::time_point last;
    double own = 0;                        // census time since the last track end, ns
    // maximal invisible subtrees by root: particle, place of birth, energy, rule passed (0 none, 1 factor 1, 2 factor 2)
    Sum inv[kPart][kWhere][kE][kRule];
    Sum all[kPart][kWhere];                // every track, own time
    std::unordered_map<uint32_t, Cell> cells;
    std::map<int, std::string> materials;
    double events = 0, totalNs = 0, tracks = 0;
    bool open = false;
    FILE* dumpFile = nullptr;
    Track& at(int id) {
      if (std::size_t(id) >= track.size()) track.resize(std::max<std::size_t>(id + 1, track.size() * 2));
      return track[id];
    }
  };
  State& state() { static thread_local State s; return s; }

  double rTracker = 0, zTracker = 0, eThreshold = 0.1 * CLHEP::GeV;
  std::vector<double> factors = {1, 2};

  // The daughter of the world that holds the start of the track, as in Geant5Telemetry.cpp.
  int whereOf(const G4Track* t);
  uint32_t keyOf(const Track& k) { return uint32_t(k.part) | uint32_t(k.where) << 3 | uint32_t(k.mat) << 5 | uint32_t(ebin(k.e)) << 15 | uint32_t(k.tbin) << 19 | uint32_t(k.dbin) << 22; }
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
        k.tbin = uint8_t(tbinOf(t->GetGlobalTime() / CLHEP::ns));
        double dist = -1;
        if (const G4VTouchable* touch = t->GetTouchable(); touch && t->GetVolume()) {
          const G4AffineTransform& tf = touch->GetHistory()->GetTopTransform();
          const G4ThreeVector local = tf.TransformPoint(t->GetPosition());
          const G4LogicalVolume* lv = t->GetVolume()->GetLogicalVolume();
          double up, down, depth; int axis;
          if (g5_sensitive_planes(lv, local, up, down, axis, depth)) {
            dist = std::min(up, down);
            if (dump) {
              const double c = tf.TransformAxis(t->GetMomentumDirection())[axis];
              k.up = float(up / CLHEP::mm); k.down = float(down / CLHEP::mm); k.depth = float(depth);
              k.along = float((c > 1e-9 ? up / c : c < -1e-9 ? down / -c : 1e9) / CLHEP::mm);
            }
          }
          if (dump && lv->GetNoDaughters() == 0) k.safety = float(lv->GetSolid()->DistanceToOut(local) / CLHEP::mm);
          if (lv->GetSensitiveDetector()) k.flags |= kInSensitive;
        }
        k.dbin = uint8_t(dbinOf(dist < 0 ? dist : dist / CLHEP::mm));
        if (dump) {
          const auto x = t->GetPosition(); const auto u = t->GetMomentumDirection();
          k.x = float(x.x()); k.y = float(x.y()); k.z = float(x.z()); k.dx = float(u.x()); k.dy = float(u.y()); k.dz = float(u.z());
          k.t = float(t->GetGlobalTime() / CLHEP::ns);
        }
        // Not G4Track::GetMaterial: it reads the step, which a secondary does not have yet at this point.
        const G4Material* m = t->GetVolume() ? t->GetVolume()->GetLogicalVolume()->GetMaterial() : nullptr;
        k.mat = uint16_t(m ? std::min<std::size_t>(m->GetIndex(), 1023) : 1023);
        if (m && !s.materials.count(k.mat)) s.materials[k.mat] = m->GetName();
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
      s.last = Clock::now();               // the next interval starts here, so the time of this callback is already left out
    }
  };

  class G5InvisibleStepAction : public Geant4SteppingAction {
  public:
    G5InvisibleStepAction(Geant4Context* c, const std::string& n) : Geant4SteppingAction(c, n) {}
    void operator()(const G4Step* step, G4SteppingManager*) override {
      const G4StepPoint* pre = step->GetPreStepPoint();
      const G4VPhysicalVolume* pv = pre->GetPhysicalVolume();
      if (!pv || !pv->GetLogicalVolume()->GetSensitiveDetector()) return;
      const double edep = step->GetTotalEnergyDeposit();
      if (edep > 0 || step->GetTrack()->GetDefinition()->GetPDGCharge() != 0) {
        Track& k = state().at(step->GetTrack()->GetTrackID());
        k.flags |= kVisible;
        if (dump && edep > 0) {
          // In the output only within the readout window (G5ReadoutAction): retarded time of the end of the step.
          const G4StepPoint* post = step->GetPostStepPoint();
          if (post->GetGlobalTime() - post->GetPosition().mag() / CLHEP::c_light > window) return;
          const G4VSensitiveDetector* sd = pv->GetLogicalVolume()->GetSensitiveDetector();
          const std::string& n = sd->GetName();
          const int calo = n.find("ECal") != std::string::npos ? (n.find("Endcap") != std::string::npos ? 1 : 0)
                         : n.find("HCal") != std::string::npos ? (n.find("Endcap") != std::string::npos ? 3 : 2) : -1;
          if (calo < 0) { k.other += 1; return; }
          const double depth = g5_slab_depth(pv->GetLogicalVolume());
          const int third = depth < 0 ? 1 : std::min(2, int(depth * 3));
          k.dep[calo * 3 + third] += float(edep / CLHEP::MeV);
        }
      }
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
    void end(const G4Event* event) override {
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
        if (!(k.flags & kSeen)) continue;
        Cell& c = s.cells[keyOf(k)];
        c.tracks += 1;
        if (shown[i]) { c.nsVis += k.ns; continue; }
        c.invTracks += 1; c.nsInv += k.ns;
        if (!(k.parent > 0 && k.parent < n && !shown[k.parent])) { c.roots += 1; c.rootNs += sub[i].ns; }
      }
      for (int i = 1; i < n; ++i) {
        const Track& k = s.track[i];
        if (!(k.flags & kSeen) || shown[i]) continue;
        if (k.parent > 0 && k.parent < n && !shown[k.parent]) continue;   // inside a larger invisible subtree
        Sum& x = s.inv[k.part][k.where][ebin(k.e)][k.rule];
        x.roots += 1; x.tracks += sub[i].tracks; x.steps += sub[i].steps; x.ns += sub[i].ns;
      }
      if (dump) {
        if (!s.dumpFile) {
          const std::string f = dumpDir + "/tracks_" + std::to_string(::getpid()) + "_" + std::to_string(std::max(0, G4Threading::G4GetThreadId())) + ".bin";
          s.dumpFile = std::fopen(f.c_str(), "wb");
          if (!s.dumpFile) except("cannot write %s", f.c_str());
        }
        // Subtree sums of the deposits and of the tracks the truth record keeps or could keep.
        std::vector<Rec> rec(n);
        std::vector<char> have(n, 0);
        for (int i = n - 1; i > 0; --i) {
          const Track& k = s.track[i];
          if (!(k.flags & kSeen)) continue;
          Rec& r = rec[i];
          have[i] = 1;
          const bool truth = (k.flags & kRecorded) || k.other > 0 || (k.e > eThreshold / CLHEP::MeV && (k.flags & kVisible));
          r.event = event->GetEventID(); r.id = i; r.parent = k.parent; r.part = k.part; r.where = k.where; r.tbin = k.tbin; r.mat = k.mat; r.pad = 0;
          r.flags = uint8_t((k.flags & kVisible ? kOwnVisible : 0) | (k.flags & kRecorded ? kOwnRecorded : 0) | (shown[i] ? kSubShown : 0)
                            | (k.flags & kInSensitive) | (truth ? kOwnTruth : 0));
          r.e = k.e; r.x = k.x; r.y = k.y; r.z = k.z; r.dx = k.dx; r.dy = k.dy; r.dz = k.dz; r.t = k.t; r.up = k.up; r.down = k.down; r.along = k.along;
          r.safety = k.safety; r.depth = k.depth; r.ownNs = float(k.ns); r.subNs = float(sub[i].ns); r.subTracks = float(sub[i].tracks);
          for (int j = 0; j < 12; ++j) r.subDep[j] += k.dep[j];
          r.subOther += k.other; r.subTruth += truth ? 1.f : 0.f;
          if (k.parent > 0 && k.parent < n) {
            Rec& q = rec[k.parent];
            for (int j = 0; j < 12; ++j) q.subDep[j] += r.subDep[j];
            q.subOther += r.subOther; q.subTruth += r.subTruth;
          }
        }
        for (int i = 1; i < n; ++i)
          if (have[i] && std::fwrite(&rec[i], sizeof(Rec), 1, s.dumpFile) != 1) except("write error in %s", dumpDir.c_str());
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
      declareProperty("Dump", dump);
      declareProperty("Window", window);
    }
    void begin(const G4Run*) override {
      dumpDir = m_dir;
      // The tracking cylinder of the truth record (DDSim's ParticleHandler takes it from these constants).
      dd4hep::Detector& det = context()->detectorDescription();
      rTracker = det.constantAsDouble("tracker_region_rmax") / dd4hep::mm * CLHEP::mm;
      zTracker = det.constantAsDouble("tracker_region_zmax") / dd4hep::mm * CLHEP::mm;
    }
    void end(const G4Run*) override {
      State& s = state();
      if (!s.open) return;
      if (s.dumpFile) { if (std::fclose(s.dumpFile) != 0) except("write error in %s", m_dir.c_str()); s.dumpFile = nullptr; }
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
      std::fprintf(f, "],\n\"materials\": {");
      sep = "";
      for (const auto& [i, name] : s.materials) { std::fprintf(f, "%s\"%d\": \"%s\"", sep, i, name.c_str()); sep = ", "; }
      std::fprintf(f, "},\n\"cell_fields\": [\"part\", \"where\", \"material\", \"energy\", \"time\", \"distance\", \"tracks\", \"invisible_tracks\", "
                   "\"ns_invisible\", \"ns_visible\", \"roots\", \"root_subtree_ns\"],\n\"cells\": [");
      sep = "";
      for (const auto& [key, c] : s.cells) {
        std::fprintf(f, "%s\n [%u, %u, %u, %u, %u, %u, %.0f, %.0f, %.0f, %.0f, %.0f, %.0f]", sep, key & 7, key >> 3 & 3, key >> 5 & 1023, key >> 15 & 15,
                     key >> 19 & 7, key >> 22 & 15, c.tracks, c.invTracks, c.nsInv, c.nsVis, c.roots, c.rootNs);
        sep = ",";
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

// Shadow run of a frozen decision at birth (docs/benchmarks/invisible_subtrees.md, "Shadow run"). Nothing is killed: the stacking action
// computes the cell of every new secondary as the census records do (particle, region, energy bin, distance bin) and looks it up in the
// table of bench/gate/invisible_freeze.py. A track selected by policy k, and all its descendants, carry the tag of policy k. At the end of
// the event, before the readout window (G5ReadoutAction), the output that the tagged tracks hold is marked with the same window as the
// readout: calorimeter contributions by cell, tracker hits, and particles of the truth record. One line of JSON per event in
// <OutDir>/shadow_<pid>_<thread>.jsonl. With Mark 0 only the decisions run, for the timing of their cost.
// For a diagnostic only (a curve over all thresholds, drawn after the data are seen): every track also carries the smallest rank of the
// cells on its line of ancestors (the rank of the table file), and the output holds the energy, the cells that disappear, the tracker
// hits and the truth particles by that rank. A threshold at rank R removes what has a rank of at most R.
namespace {
  constexpr int kPolicies = 2, kLayers = 64;
  constexpr double kLight = 299.792458;                        // mm/ns, as Geant5Readout.cpp
  inline double retardedTime(double t, double x, double y, double z) { return t - std::sqrt(x * x + y * y + z * z) / kLight; }
  struct Shadow {
    std::vector<int8_t> tag[kPolicies];                         // by track id: 1 if the track or an ancestor is selected
    std::vector<int16_t> rank;                                  // by track id: smallest rank on the line of ancestors, -1 none
    std::map<int, long> rankTracks;                             // new secondaries by their rank, for the diagnostic
    int16_t rankOf(int id) const { return id >= 0 && std::size_t(id) < rank.size() ? rank[id] : int16_t(-1); }
    void setRank(int id, int16_t r) { if (std::size_t(id) >= rank.size()) rank.resize(std::max<std::size_t>(id + 1, rank.size() * 2), -1); rank[id] = r; }
    std::unordered_map<const G4VPhysicalVolume*, int8_t> region;
    long decided = 0, selected[kPolicies] = {}, tagged[kPolicies] = {};
    FILE* out = nullptr;
    int8_t& at(int k, int id) {
      auto& v = tag[k];
      if (std::size_t(id) >= v.size()) v.resize(std::max<std::size_t>(id + 1, v.size() * 2), 0);
      return v[id];
    }
    bool has(int k, int id) const { return id >= 0 && std::size_t(id) < tag[k].size() && tag[k][id]; }
  };
  Shadow& shadow() { static thread_local Shadow s; return s; }
  std::vector<uint8_t> g_table;                                 // by cell: bit k for policy k
  std::vector<int16_t> g_rank;                                  // by cell: rank for the diagnostic, -1 none
  int g_ranks = 0;
  std::string g_tablePath;
  int g_policies = 0;
  bool g_mark = true;
  int g_killRank = -1;                                          // a check only: kill new secondaries whose rank is at most this
  double g_window = 25 * CLHEP::ns;

  void loadTable() {
    static std::once_flag once;
    std::call_once(once, [] {
      std::FILE* f = std::fopen(g_tablePath.c_str(), "r");
      if (!f) { std::printf("G5_KILL_SHADOW cannot read %s\n", g_tablePath.c_str()); std::abort(); }
      g_table.assign(5 * 4 * 14 * 10, 0);
      g_rank.assign(g_table.size(), -1);
      char line[512];
      int cells = 0;
      while (std::fgets(line, sizeof line, f)) {
        if (line[0] == '#' || line[0] == 't') continue;
        if (line[0] == 'p') { char* q = line + 8; while (std::strtod(q, &q) > 0) ++g_policies; continue; }
        int key = -1, a = 0, b = 0, r = -1;
        if (std::sscanf(line, "%d %d %d %d", &key, &a, &b, &r) != 4 || key < 0 || key >= int(g_table.size()) || r >= 32000) { std::printf("G5_KILL_SHADOW bad line %s", line); std::abort(); }
        g_table[key] = uint8_t(a | b << 1);
        g_rank[key] = int16_t(r);
        g_ranks = std::max(g_ranks, r + 1);
        ++cells;
      }
      std::fclose(f);
      if (g_policies != kPolicies) { std::printf("G5_KILL_SHADOW %d policies, need %d\n", g_policies, kPolicies); std::abort(); }
      std::printf("G5_KILL_SHADOW table=%s cells=%d ranks=%d\n", g_tablePath.c_str(), cells, g_ranks);
      std::fflush(stdout);
    });
  }

  // The cell of a new track, as cell_key of bench/gate/invisible_model.py on the records of the census.
  int cellOf(const G4Track* t, Shadow& s) {
    const G4ParticleDefinition* d = t->GetDefinition();
    const int part = d == G4Electron::Definition() ? 0 : d == G4Positron::Definition() ? 1 : d == G4Gamma::Definition() ? 2 : d == G4Neutron::Definition() ? 3 : 4;
    const G4VTouchable* touch = t->GetTouchable();
    const G4NavigationHistory* h = touch ? touch->GetHistory() : nullptr;
    int where = 3;
    if (h && h->GetDepth() >= 1) {
      const G4VPhysicalVolume* top = h->GetVolume(1);
      auto it = s.region.find(top);
      if (it == s.region.end()) {
        const std::string& n = top->GetName();
        it = s.region.emplace(top, int8_t(n.find("ECal") != std::string::npos ? 1 : n.find("HCal") != std::string::npos ? 2 : -1)).first;
      }
      where = it->second;
    }
    if (where < 0 || !(h && h->GetDepth() >= 1)) {
      const auto x = t->GetPosition();
      where = x.perp() <= rTracker && std::abs(x.z()) <= zTracker ? 0 : 3;
    }
    const float e = float(t->GetKineticEnergy() / CLHEP::MeV);
    const int eb = ebin(double(e));
    int db = 0;
    if (touch && t->GetVolume()) {
      const G4ThreeVector local = h->GetTopTransform().TransformPoint(t->GetPosition());
      double up, down, depth; int axis;
      if (g5_sensitive_planes(t->GetVolume()->GetLogicalVolume(), local, up, down, axis, depth)) {
        const float near = std::min(float(up / CLHEP::mm), float(down / CLHEP::mm));
        if (near == 0) db = 1;
        else { db = 2; for (double edge : kDistEdges) if (near >= float(edge)) ++db; }
      }
    }
    return ((part * 4 + where) * 14 + eb) * 10 + db;
  }
}

namespace dd4hep::sim {
  class G5KillShadowStackAction : public Geant4StackingAction {
  public:
    G5KillShadowStackAction(Geant4Context* c, const std::string& n) : Geant4StackingAction(c, n) {
      declareProperty("Table", g_tablePath);
      declareProperty("KillRank", g_killRank);
    }
    TrackClassification classifyNewTrack(G4StackManager*, const G4Track* t) override {
      if (t->GetCurrentStepNumber() != 0) return TrackClassification();        // a suspended track keeps its tag
      loadTable();
      Shadow& s = shadow();
      const int id = t->GetTrackID(), parent = t->GetParentID();
      const int16_t up = parent > 0 ? s.rankOf(parent) : int16_t(-1);
      if (g_killRank >= 0) {
        // The check of the marking (docs/benchmarks/invisible_subtrees.md): kill what the diagnostic at rank KillRank would remove. A killed
        // track has no descendants, so only its own rank counts.
        if (parent <= 0) return TrackClassification();
        const int16_t own = g_rank[cellOf(t, s)];
        return own >= 0 && own <= g_killRank ? TrackClassification(fKill) : TrackClassification();
      }
      if (g_mark) s.setRank(id, up);
      bool open = false;
      for (int k = 0; k < kPolicies; ++k) {
        const bool inherited = parent > 0 && s.has(k, parent);
        s.at(k, id) = inherited;
        if (inherited) ++s.tagged[k];
        else open = open || parent > 0;
      }
      // With marking, every secondary is looked up for the rank of the diagnostic; without, only those the policies need.
      if (!open && !(g_mark && parent > 0 && up != 0)) {
        if (g_mark && parent > 0 && up == 0) ++s.rankTracks[0];
        return TrackClassification();
      }
      const int cell = cellOf(t, s);
      if (g_mark && parent > 0) {
        const int16_t own = g_rank[cell];
        if (own >= 0 && (up < 0 || own < up)) s.setRank(id, own);
      }
      if (g_mark && parent > 0) if (const int16_t r = s.rankOf(id); r >= 0) ++s.rankTracks[r];
      if (!open) return TrackClassification();                 // a primary, or tagged by every policy
      ++s.decided;
      const uint8_t sel = g_table[cell];
      for (int k = 0; k < kPolicies; ++k)
        if ((sel >> k & 1) && !s.at(k, id)) { s.at(k, id) = 1; ++s.selected[k]; ++s.tagged[k]; }
      return TrackClassification();
    }
  };

  class G5KillShadowEventAction : public Geant4EventAction {
    std::string m_dir{"."};
  public:
    G5KillShadowEventAction(Geant4Context* c, const std::string& n) : Geant4EventAction(c, n) {
      declareProperty("OutDir", m_dir);
      declareProperty("Mark", g_mark);
      declareProperty("Window", g_window);
    }
    void begin(const G4Event*) override {
      Shadow& s = shadow();
      for (auto& v : s.tag) std::fill(v.begin(), v.end(), 0);
      std::fill(s.rank.begin(), s.rank.end(), int16_t(-1));
      s.rankTracks.clear();
      s.decided = 0;
      for (int k = 0; k < kPolicies; ++k) s.selected[k] = s.tagged[k] = 0;
    }
    void end(const G4Event* event) override {
      Shadow& s = shadow();
      if (!g_mark) return;
      if (!s.out) {
        const std::string f = m_dir + "/shadow_" + std::to_string(::getpid()) + "_" + std::to_string(std::max(0, G4Threading::G4GetThreadId())) + ".jsonl";
        s.out = std::fopen(f.c_str(), "w");
        if (!s.out) except("cannot write %s", f.c_str());
      }
      static const char* const kCalo[4] = {"ECalBarrelCollection", "ECalEndcapCollection", "HCalBarrelCollection", "HCalEndcapCollection"};
      static const double kThreshold[4] = {50e-6, 50e-6, 250e-6, 250e-6};      // GeV, bench/em_layers.py
      // per calorimeter and layer: energy, cells, cells above threshold; [0] all, [1 + k] with policy k
      static thread_local double energy[4][kLayers][1 + kPolicies], cells[4][kLayers][1 + kPolicies], above[4][kLayers][1 + kPolicies];
      std::memset(energy, 0, sizeof energy); std::memset(cells, 0, sizeof cells); std::memset(above, 0, sizeof above);
      std::map<std::string, std::array<long, 1 + kPolicies>> tracker;
      // diagnostic, by rank: energy and vanished cells per calorimeter, tracker hits, truth particles
      std::map<int, std::array<double, 11>> byRank;           // 0-3 energy, 4-7 cells, 8 tracker hits, 9 truth, 10 tracks
      G4HCofThisEvent* hce = event->GetHCofThisEvent();
      int calos = 0;
      for (int i = 0; i < (hce ? int(hce->GetCapacity()) : 0); ++i) {
        auto* coll = hce->GetHC(i) ? dynamic_cast<Geant4HitCollection*>(hce->GetHC(i)) : nullptr;
        if (!coll) continue;
        if (coll->type().type() == typeid(Geant4Tracker::Hit)) {
          auto& n = tracker[coll->GetName()];
          for (std::size_t j = 0; j < coll->GetSize(); ++j) {
            const Geant4Tracker::Hit* h = coll->hit(j);
            const auto& x = h->position;
            if (retardedTime(float(h->truth.time / CLHEP::ns), x.x() / CLHEP::mm, x.y() / CLHEP::mm, x.z() / CLHEP::mm) > g_window / CLHEP::ns) continue;
            ++n[0];
            for (int k = 0; k < kPolicies; ++k) if (s.has(k, h->truth.trackID)) ++n[1 + k];
            if (const int16_t r = s.rankOf(h->truth.trackID); r >= 0) byRank[r][8] += 1;
          }
          continue;
        }
        const int c = int(std::find(kCalo, kCalo + 4, std::string(coll->GetName())) - kCalo);
        if (c == 4) continue;
        ++calos;
        for (std::size_t j = 0; j < coll->GetSize(); ++j) {
          const Geant4Calorimeter::Hit* h = coll->hit(j);
          const double x = float(h->position.x() / CLHEP::mm), y = float(h->position.y() / CLHEP::mm), z = float(h->position.z() / CLHEP::mm);
          // As G5ReadoutAction: the cell energy is the float of the sum of the float contributions in the window; a cell stays if one stays.
          double sum[1 + kPolicies] = {};
          bool stays[1 + kPolicies] = {};
          int vanish = -1;                                      // the cell vanishes at the largest rank of its contributions, never with an untagged one
          bool untagged = false;
          for (const auto& q : h->truth) {
            if (retardedTime(float(q.time / CLHEP::ns), x, y, z) > g_window / CLHEP::ns) continue;
            const double e = float(q.deposit / CLHEP::GeV);
            if (const int16_t r = s.rankOf(q.trackID); r >= 0) { byRank[r][c] += e; vanish = std::max<int>(vanish, r); }
            else untagged = true;
            sum[0] += e; stays[0] = true;
            for (int k = 0; k < kPolicies; ++k) if (!s.has(k, q.trackID)) { sum[1 + k] += e; stays[1 + k] = true; }   // what is left with policy k
          }
          if (!stays[0]) continue;
          if (!untagged && vanish >= 0) byRank[vanish][4 + c] += 1;
          const int layer = int((uint64_t(h->cellID) >> 16) & 63);
          for (int v = 0; v < 1 + kPolicies; ++v) {
            if (!stays[v]) continue;
            const double e = float(sum[v]);
            energy[c][layer][v] += e;
            cells[c][layer][v] += 1;
            above[c][layer][v] += e > kThreshold[c] ? 1 : 0;
          }
        }
      }
      if (calos != 4) except("%d of the four calorimeter collections found", calos);
      // The truth record before the readout window, after DDG4 renumbered it: generator particles first, then the simulated ones.
      // A particle made by Geant4 (status SIM_CREATED) keeps its Geant4 track id in originalG4ID; the generator ones and the primaries are never selected. Those the window keeps are counted.
      long truth[1 + kPolicies] = {};
      std::map<std::string, long> truthLost;                  // policy|pdg|reason bits of DDG4: why the record keeps what a policy removes
      if (auto* map = context()->event().extension<Geant4ParticleMap>(false)) {
        for (const auto& [pid, p] : map->particleMap) {
          const int id = (p->status & G4PARTICLE_SIM_CREATED) && !(p->reason & G4PARTICLE_PRIMARY) ? p->originalG4ID : -1;
          if (retardedTime(float(p->time / CLHEP::ns), p->vsx / CLHEP::mm, p->vsy / CLHEP::mm, p->vsz / CLHEP::mm) > g_window / CLHEP::ns) continue;
          ++truth[0];
          for (int k = 0; k < kPolicies; ++k)
            if (s.has(k, id)) { ++truth[1 + k]; ++truthLost[std::to_string(k) + "|" + std::to_string(p->pdgID) + "|" + std::to_string(p->reason & 0xFFE)]; }
          if (const int16_t r = s.rankOf(id); r >= 0) byRank[r][9] += 1;
        }
      } else except("no truth record at the end of the event");
      std::fprintf(s.out, "{\"event\": %d, \"decided\": %ld, \"selected\": [%ld, %ld], \"tagged\": [%ld, %ld], \"truth\": [%ld, %ld, %ld], \"tracker\": {",
                   event->GetEventID(), s.decided, s.selected[0], s.selected[1], s.tagged[0], s.tagged[1], truth[0], truth[1], truth[2]);
      const char* sep = "";
      for (const auto& [name, n] : tracker) { std::fprintf(s.out, "%s\"%s\": [%ld, %ld, %ld]", sep, name.c_str(), n[0], n[1], n[2]); sep = ", "; }
      std::fprintf(s.out, "}");
      for (const auto& [key, t] : {std::pair<const char*, double(*)[kLayers][1 + kPolicies]>{"energy", energy}, {"cells", cells}, {"above", above}}) {
        std::fprintf(s.out, ", \"%s\": [", key);
        for (int c = 0; c < 4; ++c)
          for (int l = 0; l < kLayers; ++l)
            for (int v = 0; v < 1 + kPolicies; ++v) std::fprintf(s.out, "%s%.9g", c + l + v ? ", " : "", t[c][l][v]);
        std::fprintf(s.out, "]");
      }
      for (const auto& [r, n] : s.rankTracks) byRank[r][10] += double(n);
      std::fprintf(s.out, ", \"truth_lost\": {");
      sep = "";
      for (const auto& [key, n] : truthLost) { std::fprintf(s.out, "%s\"%s\": %ld", sep, key.c_str(), n); sep = ", "; }
      std::fprintf(s.out, "}");
      std::fprintf(s.out, ", \"by_rank\": {");
      sep = "";
      for (const auto& [r, v] : byRank) {
        std::fprintf(s.out, "%s\"%d\": [", sep, r);
        for (int i = 0; i < 11; ++i) std::fprintf(s.out, "%s%.9g", i ? ", " : "", v[i]);
        std::fprintf(s.out, "]"); sep = ", ";
      }
      std::fprintf(s.out, "}}\n");
    }
  };

  class G5KillShadowRunAction : public Geant4RunAction {
  public:
    G5KillShadowRunAction(Geant4Context* c, const std::string& n) : Geant4RunAction(c, n) {}
    void begin(const G4Run*) override {
      dd4hep::Detector& det = context()->detectorDescription();
      rTracker = det.constantAsDouble("tracker_region_rmax") / dd4hep::mm * CLHEP::mm;
      zTracker = det.constantAsDouble("tracker_region_zmax") / dd4hep::mm * CLHEP::mm;
    }
    void end(const G4Run*) override {
      Shadow& s = shadow();
      if (s.out && std::fclose(s.out) != 0) except("write error");
      s.out = nullptr;
    }
  };
}

DECLARE_GEANT4ACTION(G5KillShadowStackAction)
DECLARE_GEANT4ACTION(G5KillShadowEventAction)
DECLARE_GEANT4ACTION(G5KillShadowRunAction)

// For stack/ddsim_golden.py: present only when this file is built (G5_STOP_RECORDS in CMakeLists.txt).
extern "C" int g5_invisible_census_built() { return 1; }
