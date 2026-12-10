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
// float direction x, y, z; float weight.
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

#include <G4DynamicParticle.hh>

#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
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
          static thread_local const Rule* owner = nullptr;
          if (owner != this) { owner = this; lastIn = lastOut = nullptr; }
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

    // Second pass: puts the particles of a sorted bank file into the event. The event generator supplies one
    // particle that does nothing (a geantino); when it is done, the particles of PerEvent physics events of the
    // bank are pushed on the stack: G4 event n gets the bank events FirstEvent + n * PerEvent and following.
    // File (bench/gpu/sort_bank.py): int64 number of events N, int64 offsets[N + 1], then the records. One file per
    // process. The particles get the track ids 1000000001, 1000000002, ... in the order of the file, so track id
    // 1000000000 + k of G4 event n is record offsets[FirstEvent + n * PerEvent] + k - 1 of the bank.
    class G5EmBankSourceAction : public Geant4StackingAction {
      std::string m_file;
      int m_perEvent{1}, m_first{0};
      int m_done{-1};
      static const char* mapped(const std::string& name) {
        static const std::string first = name;
        if (name != first) { std::printf("G5_EM_SOURCE one bank file per process\n"); std::abort(); }
        static const char* base = [&] {
          const int fd = ::open(name.c_str(), O_RDONLY);
          struct stat st;
          if (fd < 0 || ::fstat(fd, &st) != 0) { std::perror(name.c_str()); std::abort(); }
          void* p = ::mmap(nullptr, st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
          if (p == MAP_FAILED) { std::perror("mmap"); std::abort(); }
          const int64_t* h = static_cast<const int64_t*>(p);
          if (st.st_size < 16 || h[0] < 1 || st.st_size < 8 * (h[0] + 2) ||
              st.st_size != 8 * (h[0] + 2) + int64_t(sizeof(Record)) * h[1 + h[0]]) {
            std::printf("G5_EM_SOURCE %s is not a complete bank file\n", name.c_str());
            std::abort();
          }
          return static_cast<const char*>(p);
        }();
        return base;
      }
    public:
      G5EmBankSourceAction(Geant4Context* ctx, const std::string& name) : Geant4StackingAction(ctx, name) {
        declareProperty("File", m_file);
        declareProperty("PerEvent", m_perEvent);
        declareProperty("FirstEvent", m_first);
      }
      void prepare(G4StackManager*) override { m_done = -1; }
      void newStage(G4StackManager* stack) override {
        const int ev = G4EventManager::GetEventManager()->GetConstCurrentEvent()->GetEventID();
        if (m_done == ev) return;
        m_done = ev;
        const char* base = mapped(m_file);
        const int64_t* head = reinterpret_cast<const int64_t*>(base);
        const int64_t n = head[0], lo = m_first + int64_t(ev) * m_perEvent, hi = lo + m_perEvent;
        if (m_perEvent < 1 || lo < 0 || hi > n) {
          std::printf("G5_EM_SOURCE bank has %ld events, events %ld to %ld asked for\n", long(n), long(lo), long(hi) - 1);
          std::abort();
        }
        const Record* rec = reinterpret_cast<const Record*>(base + 8 * (n + 2));
        int id = 1000000000;  // out of the range Geant4 gives to secondaries
        for (int64_t i = head[1 + lo]; i < head[1 + hi]; ++i) {
          const Record& r = rec[i];
          if (r.pdg != 22 && r.pdg != 11 && r.pdg != -11) { std::printf("G5_EM_SOURCE pdg %d\n", r.pdg); std::abort(); }
          const G4ParticleDefinition* d = r.pdg == 22 ? static_cast<const G4ParticleDefinition*>(G4Gamma::Definition())
                                        : r.pdg == 11 ? static_cast<const G4ParticleDefinition*>(G4Electron::Definition())
                                                      : static_cast<const G4ParticleDefinition*>(G4Positron::Definition());
          auto* dyn = new G4DynamicParticle(d, G4ThreeVector(r.dx, r.dy, r.dz).unit(), r.ekin * CLHEP::MeV);
          auto* t = new G4Track(dyn, r.time * CLHEP::ns, G4ThreeVector(r.x, r.y, r.z) * CLHEP::mm);
          t->SetTrackID(++id);
          t->SetParentID(1);
          t->SetWeight(r.weight);
          stack->PushOneTrack(t);
        }
      }
    };

  }  // namespace sim
}  // namespace dd4hep

using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5EmBankStackAction)
DECLARE_GEANT4ACTION(G5EmBankStepAction)
DECLARE_GEANT4ACTION(G5EmBankSourceAction)
