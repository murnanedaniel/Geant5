// Two-pass study of EM transport on GPUs (docs/benchmarks/gpu_two_pass.md), host side.
//
// The actions stop e-, e+ and gamma so that another program can transport them:
//   Regions empty   every e-, e+ and gamma, before its first step (the host with no EM transport). A primary
//                   is stopped after its first step, because the DD4hep truth record needs it tracked.
//   Regions set     those that enter one of these detector regions, at the boundary step, and those born
//                   inside one, before their first step. EM transport elsewhere is untouched.
// With BankDir set, each stopped particle is written to a binary file, one file per thread. Record (80 bytes,
// little endian): int32 event, track, parent, pdg; int16 creator process type, subtype; int32 flag (0 born
// inside, 1 entered, 2 found inside after a step); double x, y, z (mm), time (ns), kinetic energy (MeV);
// float direction x, y, z; float weight. track is 0 for a particle born inside (Geant4 has not numbered it).
// RetardedTime (ns, 0: off): a particle with t - |x|/c later than this is stopped and not written.
// A stopped particle leaves no energy deposit and, if it was never tracked, no truth record.
#include <DDG4/Factories.h>
#include <DDG4/Geant4Context.h>
#include <DDG4/Geant4StackingAction.h>
#include <DDG4/Geant4SteppingAction.h>

#include <CLHEP/Units/PhysicalConstants.h>
#include <CLHEP/Units/SystemOfUnits.h>
#include <G4Electron.hh>
#include <G4Event.hh>
#include <G4EventManager.hh>
#include <G4Gamma.hh>
#include <G4LogicalVolume.hh>
#include <G4Positron.hh>
#include <G4Region.hh>
#include <G4StackManager.hh>
#include <G4Step.hh>
#include <G4Track.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VProcess.hh>
#include <G4VTouchable.hh>

#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <unistd.h>
#include <vector>

namespace dd4hep {
  namespace sim {
    namespace {
      struct Record {
        int32_t event, track, parent, pdg;
        int16_t procType, procSubType;
        int32_t flag;
        double x, y, z, time, ekin;
        float dx, dy, dz, weight;
      };
      static_assert(sizeof(Record) == 80);

      struct Counts {
        std::atomic<long> born{0}, entered{0}, found{0}, late{0}, users{0};
      };
      Counts& counts() { static Counts c; return c; }

      // One open file per thread, closed (and flushed) when the thread ends.
      struct BankFile {
        std::FILE* f{nullptr};
        ~BankFile() { if (f) std::fclose(f); }
        void write(const std::string& dir, const Record& r) {
          if (!f) {
            static std::atomic<int> serial{0};
            const std::string name = dir + "/bank_" + std::to_string(::getpid()) + "_" + std::to_string(serial++) + ".bin";
            f = std::fopen(name.c_str(), "wb");
            if (!f) { std::perror(name.c_str()); std::abort(); }
            std::setvbuf(f, nullptr, _IOFBF, 4 << 20);
          }
          if (std::fwrite(&r, sizeof r, 1, f) != 1) { std::perror("G5EmBank"); std::abort(); }
        }
      };

      struct Rule {
        std::vector<std::string> regions;
        std::string bank;
        double retarded{0};

        static bool em(const G4Track* t) {
          const G4ParticleDefinition* d = t->GetDefinition();
          return d == G4Electron::Definition() || d == G4Positron::Definition() || d == G4Gamma::Definition();
        }
        bool inside(const G4VPhysicalVolume* pv) const {
          const G4Region* r = pv ? pv->GetLogicalVolume()->GetRegion() : nullptr;
          if (!r) return false;
          static thread_local const G4Region* lastIn = nullptr;
          static thread_local const G4Region* lastOut = nullptr;
          if (r == lastIn) return true;
          if (r == lastOut) return false;
          for (const auto& n : regions)
            if (r->GetName() == n) { lastIn = r; return true; }
          lastOut = r;
          return false;
        }
        void take(const G4Track* t, const G4ThreeVector& x, const G4ThreeVector& dir, double time, double ekin, int flag) const {
          Counts& c = counts();
          if (retarded > 0 && (time - x.mag() / CLHEP::c_light) / CLHEP::ns > retarded) {
            c.late.fetch_add(1, std::memory_order_relaxed);
            return;
          }
          (flag == 0 ? c.born : flag == 1 ? c.entered : c.found).fetch_add(1, std::memory_order_relaxed);
          if (bank.empty()) return;
          const G4VProcess* p = t->GetCreatorProcess();
          const G4Event* ev = G4EventManager::GetEventManager()->GetConstCurrentEvent();
          Record r{ev ? ev->GetEventID() : -1, t->GetTrackID(), t->GetParentID(), t->GetDefinition()->GetPDGEncoding(),
                   int16_t(p ? p->GetProcessType() : -1), int16_t(p ? p->GetProcessSubType() : -1), flag,
                   x.x() / CLHEP::mm, x.y() / CLHEP::mm, x.z() / CLHEP::mm, time / CLHEP::ns, ekin / CLHEP::MeV,
                   float(dir.x()), float(dir.y()), float(dir.z()), float(t->GetWeight())};
          static thread_local BankFile file;
          file.write(bank, r);
        }
      };
    }  // namespace

    class G5EmBankStackAction : public Geant4StackingAction {
      Rule m_rule;
    public:
      G5EmBankStackAction(Geant4Context* ctx, const std::string& name) : Geant4StackingAction(ctx, name) {
        declareProperty("Regions", m_rule.regions);
        declareProperty("BankDir", m_rule.bank);
        declareProperty("RetardedTime", m_rule.retarded);
        ++counts().users;
      }
      ~G5EmBankStackAction() override {
        Counts& c = counts();
        if (--c.users == 0)
          std::printf("G5_EM_BANK regions=%zu retarded_ns=%g born=%ld entered=%ld found_inside=%ld late_not_written=%ld\n",
                      m_rule.regions.size(), m_rule.retarded, c.born.load(), c.entered.load(), c.found.load(), c.late.load());
      }
      TrackClassification classifyNewTrack(G4StackManager*, const G4Track* t) override {
        if (!Rule::em(t) || t->GetCurrentStepNumber() > 0) return TrackClassification();
        if (m_rule.regions.empty()) {
          if (t->GetParentID() == 0) return TrackClassification();
        } else {
          const G4VTouchable* touch = t->GetTouchable();
          if (!touch || !m_rule.inside(touch->GetVolume())) return TrackClassification();
        }
        m_rule.take(t, t->GetPosition(), t->GetMomentumDirection(), t->GetGlobalTime(), t->GetKineticEnergy(), 0);
        return TrackClassification(fKill);
      }
    };

    class G5EmBankStepAction : public Geant4SteppingAction {
      Rule m_rule;
    public:
      G5EmBankStepAction(Geant4Context* ctx, const std::string& name) : Geant4SteppingAction(ctx, name) {
        declareProperty("Regions", m_rule.regions);
        declareProperty("BankDir", m_rule.bank);
        declareProperty("RetardedTime", m_rule.retarded);
      }
      void operator()(const G4Step* step, G4SteppingManager*) override {
        G4Track* t = step->GetTrack();
        if (t->GetTrackStatus() != fAlive || !Rule::em(t)) return;
        const G4StepPoint* post = step->GetPostStepPoint();
        if (!m_rule.regions.empty() && !m_rule.inside(post->GetPhysicalVolume())) return;
        const int flag = m_rule.inside(step->GetPreStepPoint()->GetPhysicalVolume()) ? 2 : 1;
        m_rule.take(t, post->GetPosition(), post->GetMomentumDirection(), post->GetGlobalTime(), post->GetKineticEnergy(), flag);
        t->SetTrackStatus(fStopAndKill);
      }
    };

  }  // namespace sim
}  // namespace dd4hep

using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5EmBankStackAction)
DECLARE_GEANT4ACTION(G5EmBankStepAction)
