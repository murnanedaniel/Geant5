// A compact observer of the Geant4 stepping actions on both routes.
// Keep it out of the timing pools. Count only pre-points in the six regions.
#include <DDG4/Factories.h>
#include <DDG4/Geant4SteppingAction.h>
#include <DDG4/Geant4TrackingAction.h>
#include <G4Event.hh>
#include <G4EventManager.hh>
#include <G4LogicalVolume.hh>
#include <G4Region.hh>
#include <G4StackManager.hh>
#include <G4Step.hh>
#include <G4Track.hh>
#include <G4VPhysicalVolume.hh>
#include <G4VProcess.hh>
#include <algorithm>
#include <cstdio>
#include <dlfcn.h>
#include <map>
#include <string>
#include <vector>

namespace dd4hep::sim {
namespace {
using Counter=unsigned long (*)();
unsigned long countDraws() {
  static auto counter=reinterpret_cast<Counter>(dlsym(RTLD_DEFAULT,"g5_engine_draws"));
  return counter ? counter() : 0;
}
struct Counters {
  int event=-1, prior=0;
  unsigned long previousDraw=0;
  long charged{},photons{},planes{},secondaries{},sensitive{};
  double deposit{},visible{};
  std::map<int,long> processes;
  std::map<std::pair<int,int>,long> drawHist;
  std::vector<int> live;

  void write() {
    if (event<0) return;
    std::printf("G5_WORKLOAD event=%d charged=%ld photons=%ld planes=%ld secondary=%ld "
                "sensitive=%ld deposit=%.12g visible=%.12g\n",event,charged,photons,planes,
                secondaries,sensitive,deposit,visible);
    for (auto [code,n]:processes) std::printf("G5_WORKPROC %d %d %ld\n",event,code,n);
    for (auto [id,n]:drawHist) std::printf("G5_WORKDRAW %d %d %d %ld\n",event,id.first,id.second,n);
    std::printf("G5_WORKLIVE %d",event);
    for (int n:live) std::printf(" %d",n);
    std::printf("\n");
    std::fflush(stdout);
  }
};
thread_local Counters counters;
}
class G5StepRecordTrackAction : public Geant4TrackingAction {
  std::vector<std::string> regions;
  std::string prefix;
 public:
  G5StepRecordTrackAction(Geant4Context* c,const std::string& n):Geant4TrackingAction(c,n) {
    declareProperty("Prefix",prefix);
    declareProperty("Regions",regions);
  }
  void begin(const G4Track* t) override {
    auto& s=counters;
    int current=G4EventManager::GetEventManager()->GetConstCurrentEvent()->GetEventID();
    if (current!=s.event) {
      s.write();
      s=Counters{};
      s.event=current;
      s.previousDraw=countDraws();
    }
    s.prior=t->GetCurrentStepNumber();
  }
  void end(const G4Track*) override {}
};
class G5StepRecordStepAction : public Geant4SteppingAction {
  std::vector<std::string> regions;
  std::string prefix;
 public:
  G5StepRecordStepAction(Geant4Context* c,const std::string& n):Geant4SteppingAction(c,n) {
    declareProperty("Prefix",prefix);
    declareProperty("Regions",regions);
  }
  void operator()(const G4Step* step,G4SteppingManager*) override {
    auto& s=counters;
    const auto* t=step->GetTrack();
    auto now=countDraws();
    int draws=int(now-s.previousDraw);
    s.previousDraw=now;
    int crossed=t->GetCurrentStepNumber()-s.prior-1;
    s.prior=t->GetCurrentStepNumber();
    int pdg=t->GetDefinition()->GetPDGEncoding();
    if (pdg!=22 && std::abs(pdg)!=11) return;
    auto* v=step->GetPreStepPoint()->GetPhysicalVolume();
    auto* region=v ? v->GetLogicalVolume()->GetRegion() : nullptr;
    if (!region || std::find(regions.begin(),regions.end(),region->GetName())==regions.end()) return;
    if ((s.charged+s.photons)%1024==0)
      s.live.push_back(G4EventManager::GetEventManager()->GetStackManager()->GetNUrgentTrack()+1);
    if (pdg==22) {
      ++s.photons;
      s.planes+=std::max(0,crossed);
    } else ++s.charged;
    s.secondaries+=step->GetNumberOfSecondariesInCurrentStep();
    s.deposit+=step->GetTotalEnergyDeposit();
    if (v->GetLogicalVolume()->GetSensitiveDetector() && step->GetTotalEnergyDeposit()>0) {
      ++s.sensitive;
      s.visible+=step->GetTotalEnergyDeposit();
    }
    auto* p=step->GetPostStepPoint()->GetProcessDefinedStep();
    ++s.processes[p ? 1000*p->GetProcessType()+p->GetProcessSubType() : -1];
    if (now) ++s.drawHist[{pdg,draws}];
  }
};
void flushWorkload() { counters.write(); counters.event=-1; }
}
using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5StepRecordTrackAction)
DECLARE_GEANT4ACTION(G5StepRecordStepAction)
