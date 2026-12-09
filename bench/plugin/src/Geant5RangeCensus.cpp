// Shadow census for two ideas that remove steps without changing what the detector records
// (docs/benchmarks/integrate_out.md).
//
// G5RangeCensusAction is a stepping action. It does not change the run.
//
// Part B, electron range rejection. For every e- or e+ step that starts in a calorimeter
// region, in a volume without a sensitive detector, it compares the residual range of the
// particle (from the Geant4 range tables of its material-cuts couple, which are at least the
// CSDA range) with the isotropic safety of the pre-step point (a lower bound on the distance to
// any other volume, so to any sensitive one). If Factor * range < safety for one of the factors
// in Factors, the track cannot leave the volume. The first such step "marks" the track for that
// factor. From then on the census counts, for the marked track and for all its descendants,
// the steps, the time spent between stepping callbacks (a per-step cost estimate) and the
// energy deposited in sensitive volumes. That deposit is what range rejection would lose; for
// positrons the descendants created by annihilation are counted apart, since a rejection that
// emits the two photons at the stopping point keeps them.
//
// Part A, premise of exact free flight for neutrals. For gamma and neutron tracks with
// track id % RngSampleEvery == 0, in the calorimeter regions, it compares the state of the
// random engine after consecutive steps of the same track. Between two stepping callbacks of
// one track Geant4 runs only that track's step, so equal states mean the step drew no random
// number. It counts equal and unequal states for steps limited by a geometry boundary, by a
// user step limit and by physics.
//
// It also counts all steps and their estimated time by particle and region class, so the
// shares can be stated against the whole event loop.
//
// Output: <OutDir>/range_census_<pid>.json, written when the last action instance is deleted.

#include <DDG4/Factories.h>
#include <DDG4/Geant4SteppingAction.h>

#include <CLHEP/Random/Random.h>
#include <CLHEP/Random/RandomEngine.h>
#include <G4Event.hh>
#include <G4EventManager.hh>
#include <G4LogicalVolume.hh>
#include <G4LossTableManager.hh>
#include <G4ParticleDefinition.hh>
#include <G4Region.hh>
#include <G4Step.hh>
#include <G4StepPoint.hh>
#include <G4Track.hh>
#include <G4VPhysicalVolume.hh>
#include <G4ProcessManager.hh>
#include <G4ProcessVector.hh>
#include <G4VProcess.hh>
#include <CLHEP/Units/SystemOfUnits.h>

#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <G4Material.hh>
#include <G4NavigationHistory.hh>
#include <G4VSolid.hh>
#include <G4VTouchable.hh>
#include <functional>
#include <mutex>
#include <string>
#include <unistd.h>
#include <unordered_map>
#include <vector>

namespace {

  constexpr int kPart = 5;     // gamma, neutron, e-, e+, other
  constexpr int kReg = 3;      // ECal, HCal, outside the calorimeters
  constexpr int kFac = 2;      // safety factors
  constexpr int kEbin = 6;     // energy bins of the marked track at marking
  const double kEdges[kEbin - 1] = {0.1, 0.3, 1.0, 3.0, 10.0};  // MeV
  const char* kPartName[kPart] = {"gamma", "neutron", "e-", "e+", "other"};
  const char* kRegName[kReg] = {"ECal", "HCal", "outside"};
  const char* kEbinName[kEbin] = {"<0.1", "0.1-0.3", "0.3-1", "1-3", "3-10", ">10"};

  struct Cell { double steps = 0, ns = 0; };

  struct Lost {
    double tracks = 0;           // marked e-/e+ tracks
    double ownSteps = 0, ownNs = 0;          // steps of the marked track from its marking step on
    double descSteps = 0, descNs = 0;        // steps of its descendants
    double ownSensEdep = 0;                  // deposit of the marked track in sensitive volumes (expected 0)
    double descSensEdep = 0, descSensHits = 0;           // descendants other than annihilation photons
    double annSensEdep = 0, annSensHits = 0;             // descendants of positron annihilation
    double markEnergy = 0;                   // kinetic energy at marking, summed (MeV)
  };

  struct Totals {
    Cell all[kPart][kReg];
    Cell emPassive[2][kReg];     // e-/e+ steps in passive volumes of the region
    Cell emSensitive[2][kReg];
    double sensEdep[kReg] = {0, 0, 0}, sensHits[kReg] = {0, 0, 0};
    Lost lost[kFac][2][kEbin];   // factor, e-/e+, energy bin
    // part A: [gamma, neutron][boundary, user limit, other][previous step: transport-limited, physics][equal, different]
    double rng[2][3][2][2] = {};
    // boundary steps after a transport step that did draw: [gamma, neutron][a process left a zero cross section, not explained]
    double drew[2][2] = {};
    double events = 0;
    void add(const Totals& o) {
      for (int p = 0; p < kPart; ++p) for (int r = 0; r < kReg; ++r) { all[p][r].steps += o.all[p][r].steps; all[p][r].ns += o.all[p][r].ns; }
      for (int q = 0; q < 2; ++q) for (int r = 0; r < kReg; ++r) {
        emPassive[q][r].steps += o.emPassive[q][r].steps; emPassive[q][r].ns += o.emPassive[q][r].ns;
        emSensitive[q][r].steps += o.emSensitive[q][r].steps; emSensitive[q][r].ns += o.emSensitive[q][r].ns;
      }
      for (int r = 0; r < kReg; ++r) { sensEdep[r] += o.sensEdep[r]; sensHits[r] += o.sensHits[r]; }
      for (int f = 0; f < kFac; ++f) for (int q = 0; q < 2; ++q) for (int b = 0; b < kEbin; ++b) {
        Lost& a = lost[f][q][b]; const Lost& c = o.lost[f][q][b];
        a.tracks += c.tracks; a.ownSteps += c.ownSteps; a.ownNs += c.ownNs; a.descSteps += c.descSteps; a.descNs += c.descNs;
        a.ownSensEdep += c.ownSensEdep; a.descSensEdep += c.descSensEdep; a.descSensHits += c.descSensHits;
        a.annSensEdep += c.annSensEdep; a.annSensHits += c.annSensHits; a.markEnergy += c.markEnergy;
      }
      for (int i = 0; i < 2; ++i) for (int j = 0; j < 3; ++j) for (int m = 0; m < 2; ++m) for (int k = 0; k < 2; ++k) rng[i][j][m][k] += o.rng[i][j][m][k];
      for (int i = 0; i < 2; ++i) for (int j = 0; j < 2; ++j) drew[i][j] += o.drew[i][j];
      events += o.events;
    }
  };

  struct Shared {
    std::mutex mtx;
    Totals tot;
    int users = 0;
    std::string outDir{"."};
    std::vector<double> factors{1.0, 1.2};
    std::vector<const Totals*> live;   // totals of action instances not yet deleted
    bool done = false;
    // Called when the last action instance is deleted and, since DD4hep may never delete the
    // worker actions, when the program exits. The caller holds mtx.
    void finish() {
      if (done) return;
      done = true;
      for (const Totals* t : live) tot.add(*t);
      live.clear();
      std::string path = outDir + "/range_census_" + std::to_string(getpid()) + ".json";
      FILE* f = std::fopen(path.c_str(), "w");
      if (!f) return;
      const Totals& t = tot;
      std::fprintf(f, "{\n \"events\": %.0f,\n \"factors\": [", t.events);
      for (size_t i = 0; i < factors.size(); ++i) std::fprintf(f, "%s%g", i ? ", " : "", factors[i]);
      std::fprintf(f, "],\n \"all\": {");
      for (int p = 0; p < kPart; ++p) {
        std::fprintf(f, "%s\n  \"%s\": {", p ? "," : "", kPartName[p]);
        for (int r = 0; r < kReg; ++r)
          std::fprintf(f, "%s\"%s\": [%.0f, %.6e]", r ? ", " : "", kRegName[r], t.all[p][r].steps, t.all[p][r].ns);
        std::fprintf(f, "}");
      }
      std::fprintf(f, "\n },\n \"em_passive\": {");
      for (int q = 0; q < 2; ++q) {
        std::fprintf(f, "%s\"%s\": {", q ? ", " : "", kPartName[2 + q]);
        for (int r = 0; r < kReg; ++r)
          std::fprintf(f, "%s\"%s\": [%.0f, %.6e]", r ? ", " : "", kRegName[r], t.emPassive[q][r].steps, t.emPassive[q][r].ns);
        std::fprintf(f, "}");
      }
      std::fprintf(f, "},\n \"em_sensitive\": {");
      for (int q = 0; q < 2; ++q) {
        std::fprintf(f, "%s\"%s\": {", q ? ", " : "", kPartName[2 + q]);
        for (int r = 0; r < kReg; ++r)
          std::fprintf(f, "%s\"%s\": [%.0f, %.6e]", r ? ", " : "", kRegName[r], t.emSensitive[q][r].steps, t.emSensitive[q][r].ns);
        std::fprintf(f, "}");
      }
      std::fprintf(f, "},\n \"sensitive_edep_MeV\": {");
      for (int r = 0; r < kReg; ++r) std::fprintf(f, "%s\"%s\": [%.6e, %.0f]", r ? ", " : "", kRegName[r], t.sensEdep[r], t.sensHits[r]);
      std::fprintf(f, "},\n \"lost\": [");
      bool first = true;
      for (int fi = 0; fi < kFac && fi < (int)factors.size(); ++fi) for (int q = 0; q < 2; ++q) for (int b = 0; b < kEbin; ++b) {
        const Lost& l = t.lost[fi][q][b];
        std::fprintf(f, "%s\n  {\"factor\": %g, \"particle\": \"%s\", \"ebin_MeV\": \"%s\", \"tracks\": %.0f, \"mark_energy_MeV\": %.6e,"
                     " \"own_steps\": %.0f, \"own_ns\": %.6e, \"desc_steps\": %.0f, \"desc_ns\": %.6e,"
                     " \"own_sens_edep_MeV\": %.6e, \"desc_sens_edep_MeV\": %.6e, \"desc_sens_hits\": %.0f,"
                     " \"ann_sens_edep_MeV\": %.6e, \"ann_sens_hits\": %.0f}",
                     first ? "" : ",", factors[fi], kPartName[2 + q], kEbinName[b], l.tracks, l.markEnergy, l.ownSteps, l.ownNs,
                     l.descSteps, l.descNs, l.ownSensEdep, l.descSensEdep, l.descSensHits, l.annSensEdep, l.annSensHits);
        first = false;
      }
      std::fprintf(f, "\n ],\n \"rng_equal_after_step\": {");
      const char* kind[3] = {"boundary", "user_limit", "physics_or_other"};
      for (int i = 0; i < 2; ++i) {
        std::fprintf(f, "%s\"%s\": {", i ? ", " : "", kPartName[i]);
        for (int j = 0; j < 3; ++j)
          std::fprintf(f, "%s\"%s\": {\"after_transport\": [%.0f, %.0f], \"after_physics\": [%.0f, %.0f]}", j ? ", " : "", kind[j],
                       t.rng[i][j][0][0], t.rng[i][j][0][1], t.rng[i][j][1][0], t.rng[i][j][1][1]);
        std::fprintf(f, "}");
      }
      std::fprintf(f, "},\n \"boundary_draws\": {\"gamma\": {\"left_zero_xs\": %.0f, \"unexplained\": %.0f},"
                      " \"neutron\": {\"left_zero_xs\": %.0f, \"unexplained\": %.0f}}\n}\n",
                   t.drew[0][0], t.drew[0][1], t.drew[1][0], t.drew[1][1]);
      std::fclose(f);
    }
    ~Shared() { std::lock_guard<std::mutex> lk(mtx); finish(); }
  };
  Shared& shared() { static Shared s; return s; }

}  // namespace

namespace {
  std::atomic<int> s_debugAnn{std::getenv("G5_CENSUS_DEBUG") ? 10 : 0};
  // G5_CENSUS_DRAWS=N prints the first N boundary steps that drew a random number without a known reason.
  std::atomic<int> s_debugDraw{std::getenv("G5_CENSUS_DRAWS") ? std::atoi(std::getenv("G5_CENSUS_DRAWS")) : 0};
}

namespace dd4hep {
  namespace sim {

    class G5RangeCensusAction : public Geant4SteppingAction {
      std::string m_outDir{"."};
      std::vector<double> m_factors{1.0, 1.2};
      int m_rngEvery{16};
      bool m_configured = false;

      Totals m_tot;
      int m_event = -1;
      // Per track id of the current event: bit f set = marked for factor f (own track);
      // descendant bits in the next byte; annihilation-descendant bits in the third byte;
      // energy bin and particle (e-/e+) of the root in the upper bytes.
      std::unordered_map<int, uint32_t> m_mark;
      std::unordered_map<int, std::array<double, kFac>> m_markTime;  // global time at the marking step
      std::chrono::steady_clock::time_point m_last;
      bool m_haveLast = false;
      int m_rngTrack = -1;
      size_t m_rngHash = 0;
      int m_rngPrevKind = 0, m_rngStep = 0;
      uint64_t m_rngPrevZero = 0;  // bit i: discrete process i had an infinite interaction length in the last step
      std::unordered_map<const G4LogicalVolume*, int> m_regionOf;  // 0 ECal, 1 HCal, 2 outside

      static int partOf(const G4ParticleDefinition* d) {
        int pdg = d->GetPDGEncoding();
        if (pdg == 22) return 0;
        if (pdg == 2112) return 1;
        if (pdg == 11) return 2;
        if (pdg == -11) return 3;
        return 4;
      }
      int regionOf(const G4LogicalVolume* lv) {
        auto it = m_regionOf.find(lv);
        if (it != m_regionOf.end()) return it->second;
        int r = 2;
        if (const G4Region* reg = lv->GetRegion()) {
          const std::string& n = reg->GetName();
          if (n.rfind("ECal", 0) == 0) r = 0;
          else if (n.rfind("HCal", 0) == 0) r = 1;
        }
        m_regionOf.emplace(lv, r);
        return r;
      }
      static int ebinOf(double mev) {
        int b = 0;
        while (b < kEbin - 1 && mev >= kEdges[b]) ++b;
        return b;
      }
      static size_t engineHash() {
        std::vector<unsigned long> s = CLHEP::HepRandom::getTheEngine()->put();
        size_t h = 1469598103934665603ULL;
        for (unsigned long v : s) h = (h ^ std::hash<unsigned long>{}(v)) * 1099511628211ULL;
        return h;
      }

    public:
      G5RangeCensusAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {
        declareProperty("OutDir", m_outDir);
        declareProperty("Factors", m_factors);
        declareProperty("RngSampleEvery", m_rngEvery);
        std::lock_guard<std::mutex> lk(shared().mtx);
        ++shared().users;
        shared().live.push_back(&m_tot);
      }

      ~G5RangeCensusAction() override {
        Shared& s = shared();
        std::lock_guard<std::mutex> lk(s.mtx);
        for (auto it = s.live.begin(); it != s.live.end(); ++it) if (*it == &m_tot) { s.live.erase(it); break; }
        if (!s.done) s.tot.add(m_tot);
        if (--s.users == 0) s.finish();
      }

      void operator()(const G4Step* step, G4SteppingManager*) override {
        auto now = std::chrono::steady_clock::now();
        if (!m_configured) {
          std::lock_guard<std::mutex> lk(shared().mtx);
          shared().outDir = m_outDir; shared().factors = m_factors; m_configured = true;
        }
        double ns = m_haveLast ? std::chrono::duration<double, std::nano>(now - m_last).count() : 0.0;
        m_haveLast = true;

        const G4Event* ev = G4EventManager::GetEventManager()->GetConstCurrentEvent();
        int evid = ev ? ev->GetEventID() : -1;
        if (evid != m_event) {
          m_event = evid; m_mark.clear(); m_markTime.clear(); m_tot.events += 1; m_rngTrack = -1;
          ns = 0.0;  // the gap spans the end of the previous event
        }

        const G4StepPoint* pre = step->GetPreStepPoint();
        const G4VPhysicalVolume* pv = pre->GetPhysicalVolume();
        const G4Track* trk = step->GetTrack();
        const int part = partOf(trk->GetDefinition());
        const G4LogicalVolume* lv = pv ? pv->GetLogicalVolume() : nullptr;
        const int reg = lv ? regionOf(lv) : 2;
        const bool sensitive = lv && lv->GetSensitiveDetector() != nullptr;
        const double edep = step->GetTotalEnergyDeposit();

        m_tot.all[part][reg].steps += 1; m_tot.all[part][reg].ns += ns;
        if (sensitive && edep > 0) { m_tot.sensEdep[reg] += edep / CLHEP::MeV; m_tot.sensHits[reg] += 1; }

        // Descendants inherit the marks of their parent on their first step.
        const int tid = trk->GetTrackID();
        uint32_t mark = 0;
        auto it = m_mark.find(tid);
        if (it != m_mark.end()) mark = it->second;
        else if (trk->GetCurrentStepNumber() == 1) {
          auto ip = m_mark.find(trk->GetParentID());
          if (ip != m_mark.end() && (ip->second & 0xFFFFFFu)) {
            uint32_t pm = ip->second;
            uint32_t own = pm & 0xFFu;
            auto mt = m_markTime.find(trk->GetParentID());
            for (int f = 0; f < kFac; ++f)
              if ((own & (1u << f)) && mt != m_markTime.end() && pre->GetGlobalTime() < mt->second[f]) own &= ~(1u << f);
            uint32_t desc = (pm >> 8) & 0xFFu, ann = (pm >> 16) & 0xFFu;
            uint32_t newDesc = desc | own;  // children of a marked track are descendants
            uint32_t newAnn = ann;
            const G4VProcess* cp = trk->GetCreatorProcess();
            bool isAnn = cp && cp->GetProcessName() == "annihil";
            if (s_debugAnn > 0 && (pm & 0xFFu) && ((pm >> 28) & 1u)) {
              --s_debugAnn;
              std::printf("G5CENSUS child of marked e+: pdg=%d creator=%s\n", trk->GetDefinition()->GetPDGEncoding(),
                          cp ? cp->GetProcessName().c_str() : "none");
            }
            if (isAnn) newAnn |= own;       // first-generation annihilation photons of a marked e+
            mark = (newDesc << 8) | (newAnn << 16) | (pm & 0xFF000000u);
            m_mark[tid] = mark;
          }
        }

        // Part B: e-/e+ in passive calorimeter volumes.
        if ((part == 2 || part == 3) && reg < 2) {
          const int q = part - 2;
          if (sensitive) { m_tot.emSensitive[q][reg].steps += 1; m_tot.emSensitive[q][reg].ns += ns; }
          else {
            m_tot.emPassive[q][reg].steps += 1; m_tot.emPassive[q][reg].ns += ns;
            const double ekin = pre->GetKineticEnergy();
            // The step point safety is 0 on the first step of a track (G4Step::InitializeStep),
            // so take the distance to the surface of the volume from its solid. It is the
            // distance to any other volume only if the volume has no daughters.
            double safety = 0;
            if (lv->GetNoDaughters() == 0) {
              const G4ThreeVector local = pre->GetTouchable()->GetHistory()->GetTopTransform().TransformPoint(pre->GetPosition());
              safety = lv->GetSolid()->DistanceToOut(local);
            }
            if (safety > 0 && ekin > 0) {  // a positron at rest annihilates in its next step anyway
              const double range = G4LossTableManager::Instance()->GetRange(trk->GetDefinition(), ekin, pre->GetMaterialCutsCouple());
              for (int f = 0; f < kFac && f < (int)m_factors.size(); ++f) {
                if ((mark & (1u << f)) || ((mark >> 8) & (1u << f))) continue;
                if (m_factors[f] * range < safety) {
                  int b = ebinOf(ekin / CLHEP::MeV);
                  static int s_debug = std::getenv("G5_CENSUS_DEBUG") ? std::atoi(std::getenv("G5_CENSUS_DEBUG")) : 0;
                  if (s_debug > 0 && f == 0 && ekin > 1.0 * CLHEP::MeV) {
                    --s_debug;
                    std::printf("G5CENSUS mark q=%d ekin=%g MeV range=%g mm safety=%g mm mat=%s pv=%s status=%d\n", q, ekin / CLHEP::MeV,
                                range / CLHEP::mm, safety / CLHEP::mm, pre->GetMaterial()->GetName().c_str(), pv->GetName().c_str(),
                                int(pre->GetStepStatus()));
                  }
                  mark |= (1u << f);
                  mark = (mark & 0x00FFFFFFu) | (uint32_t(b) << 24) | (uint32_t(q) << 28);
                  m_mark[tid] = mark;
                  m_markTime[tid][f] = pre->GetGlobalTime();
                  Lost& l = m_tot.lost[f][q][b];
                  l.tracks += 1; l.markEnergy += ekin / CLHEP::MeV;
                }
              }
            }
          }
        }

        // Book the step to every factor for which this track or an ancestor is marked.
        if (mark & 0xFFFFFFu) {
          const int b = (mark >> 24) & 0xF, q = (mark >> 28) & 0x1;
          for (int f = 0; f < kFac && f < (int)m_factors.size(); ++f) {
            Lost& l = m_tot.lost[f][q][b];
            if (mark & (1u << f)) {
              l.ownSteps += 1; l.ownNs += ns;
              if (sensitive && edep > 0) l.ownSensEdep += edep / CLHEP::MeV;
            } else if ((mark >> 8) & (1u << f)) {
              l.descSteps += 1; l.descNs += ns;
              if (sensitive && edep > 0) {
                if ((mark >> 16) & (1u << f)) { l.annSensEdep += edep / CLHEP::MeV; l.annSensHits += 1; }
                else { l.descSensEdep += edep / CLHEP::MeV; l.descSensHits += 1; }
              }
            }
          }
        }

        // Part A: random-engine state across steps of sampled neutral tracks. A step outside the calorimeters ends
        // the comparison: the track may interact there and come back.
        if ((part == 0 || part == 1) && reg == 2 && tid == m_rngTrack) m_rngTrack = -1;
        if ((part == 0 || part == 1) && reg < 2 && m_rngEvery > 0 && tid % m_rngEvery == 0) {
          size_t h = engineHash();
          const G4StepPoint* post = step->GetPostStepPoint();
          int kind = 2;
          if (post->GetStepStatus() == fGeomBoundary) kind = 0;
          else if (post->GetStepStatus() == fUserDefinedLimit) kind = 1;
          else if (const G4VProcess* p = post->GetProcessDefinedStep()) {
            if (p->GetProcessName() == "StepLimiter") kind = 1;
          }
          uint64_t zero = 0;
          const G4ProcessVector* pvec = trk->GetDefinition()->GetProcessManager()->GetPostStepProcessVector(typeGPIL);
          for (int i = 0; i < int(pvec->entries()) && i < 64; ++i)
            if ((*pvec)[i] && (*pvec)[i]->GetCurrentInteractionLength() >= DBL_MAX) zero |= uint64_t(1) << i;
          if (m_rngTrack == tid && trk->GetCurrentStepNumber() > 1 && kind == 0 && m_rngPrevKind != 2 && h != m_rngHash) {
            const bool left = (m_rngPrevZero & ~zero) != 0;
            m_tot.drew[part][left ? 0 : 1] += 1;
            if (!left && s_debugDraw > 0) {
              --s_debugDraw;
              const G4ThreeVector x = pre->GetPosition();
              std::printf("G5CENSUS draw event=%d track=%d pdg=%d step=%d prev_step=%d pre_kind=%d ekin=%.9g MeV len=%g mm mat=%s->%s "
                          "pv=%s zero=%lx->%lx t=%g ns r=%g z=%g secondaries=%zu\n", evid, tid, trk->GetDefinition()->GetPDGEncoding(),
                          trk->GetCurrentStepNumber(), m_rngStep, int(pre->GetStepStatus()), pre->GetKineticEnergy() / CLHEP::MeV,
                          step->GetStepLength() / CLHEP::mm, pre->GetMaterial()->GetName().c_str(),
                          post->GetMaterial() ? post->GetMaterial()->GetName().c_str() : "none", pv->GetName().c_str(),
                          (unsigned long)m_rngPrevZero, (unsigned long)zero, pre->GetGlobalTime() / CLHEP::ns, x.perp(), x.z(),
                          step->GetSecondaryInCurrentStep()->size());
            }
          }
          m_rngStep = trk->GetCurrentStepNumber();
          m_rngPrevZero = zero;
          if (m_rngTrack == tid && trk->GetCurrentStepNumber() > 1)
            m_tot.rng[part][kind][m_rngPrevKind == 2 ? 1 : 0][h == m_rngHash ? 0 : 1] += 1;
          m_rngTrack = tid; m_rngHash = h; m_rngPrevKind = kind;
        }

        m_last = std::chrono::steady_clock::now();  // exclude this action's own time
      }
    };

  }  // namespace sim
}  // namespace dd4hep

DECLARE_GEANT4ACTION_NS(dd4hep::sim, G5RangeCensusAction)
