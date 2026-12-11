// Every step of the event in a binary file, in the layout of the device record (celeritas/user/StepDump.cc of the
// Celeritas patch), to compare Geant4 and Celeritas process by process. For single particles: 92 bytes per step.
//
// G5StepDumpAction, property Prefix. Files per thread: <prefix>steps_<n>.bin and <prefix>names_<n>.txt, which lists
// "P <id> <process that defined the step>" and "V <id> <volume> <material>".
// Record, little endian: int32 event, track, parent, pdg, process, step number, volume; float kinetic energy before
// and after, deposit (MeV), length (mm), direction before [3] and after [3], position before [3] and after [3] (mm).
#include <DDG4/Factories.h>
#include <DDG4/Geant4SteppingAction.h>

#include <G4Event.hh>
#include <G4EventManager.hh>
#include <G4LogicalVolume.hh>
#include <G4Step.hh>
#include <G4Track.hh>
#include <G4VProcess.hh>
#include <G4Material.hh>

#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <unordered_map>
#include <vector>

namespace dd4hep::sim {
  class G5StepDumpAction : public Geant4SteppingAction {
    struct Record {
      int32_t event, track, parent, pdg, process, step, volume;
      float before, after, deposit, length;
      float dir0[3], dir1[3], pos0[3], pos1[3];
    };
    static_assert(sizeof(Record) == 92);
    std::string m_prefix;
    std::FILE *m_out{nullptr}, *m_names{nullptr};
    std::unordered_map<const void*, int> m_process, m_volume;

    static std::FILE* open(const std::string& name, const char* mode) {
      std::FILE* f = std::fopen(name.c_str(), mode);
      if (!f) { std::perror(name.c_str()); std::abort(); }
      return f;
    }
    int id(std::unordered_map<const void*, int>& map, const void* p, const char* kind, const std::string& name) {
      const auto [it, fresh] = map.try_emplace(p, int(map.size()));
      if (fresh) std::fprintf(m_names, "%s %d %s\n", kind, it->second, name.c_str()), std::fflush(m_names);
      return it->second;
    }
  public:
    G5StepDumpAction(Geant4Context* c, const std::string& n) : Geant4SteppingAction(c, n) { declareProperty("Prefix", m_prefix); }
    ~G5StepDumpAction() override {
      if (m_out && std::fclose(m_out) != 0) { std::perror("G5StepDump"); std::abort(); }
      if (m_names) std::fclose(m_names);
    }
    void operator()(const G4Step* s, G4SteppingManager*) override {
      if (!m_out) {
        static std::atomic<int> serial{0};
        const std::string n = std::to_string(serial++);
        m_out = open(m_prefix + "steps_" + n + ".bin", "wb");
        m_names = open(m_prefix + "names_" + n + ".txt", "w");
      }
      const G4Track* t = s->GetTrack();
      const G4StepPoint *a = s->GetPreStepPoint(), *b = s->GetPostStepPoint();
      const G4VProcess* p = b->GetProcessDefinedStep();
      const G4LogicalVolume* v = a->GetPhysicalVolume()->GetLogicalVolume();
      Record r;
      r.event = G4EventManager::GetEventManager()->GetConstCurrentEvent()->GetEventID();
      r.track = t->GetTrackID();
      r.parent = t->GetParentID();
      r.pdg = t->GetParticleDefinition()->GetPDGEncoding();
      r.process = id(m_process, p, "P", p ? p->GetProcessName() : "none");
      r.step = t->GetCurrentStepNumber();
      r.volume = id(m_volume, v, "V", v->GetName() + " " + v->GetMaterial()->GetName());
      r.before = a->GetKineticEnergy();
      r.after = b->GetKineticEnergy();
      r.deposit = s->GetTotalEnergyDeposit();
      r.length = s->GetStepLength();
      for (int k = 0; k < 3; ++k) {
        r.dir0[k] = a->GetMomentumDirection()[k];
        r.dir1[k] = b->GetMomentumDirection()[k];
        r.pos0[k] = a->GetPosition()[k];
        r.pos1[k] = b->GetPosition()[k];
      }
      if (std::fwrite(&r, sizeof r, 1, m_out) != 1) { std::perror("G5StepDump"); std::abort(); }
    }
  };
}  // namespace dd4hep::sim

using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5StepDumpAction)
