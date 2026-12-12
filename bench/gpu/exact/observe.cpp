// Only linked into the instrumented CPU build. Never modify a tracking process.
#include "hooks.hh"
#include "G4HepEmData.hh"
#include "G4HepEmParameters.hh"
#include "G4HepEmParametersInit.hh"
#include "G4HepEmMaterialInit.hh"
#include "G4HepEmElectronInit.hh"
#include "G4HepEmGammaInit.hh"
#include <csignal>
#include <execinfo.h>
#include "G4HepEmState.hh"
#include "G4HepEmDataJsonIO.hh"
#include "G4Box.hh"
#include "G4Trd.hh"
#include "G4Electron.hh"
#include "G4Positron.hh"
#include "G4EmParameters.hh"
#include "G4Event.hh"
#include "G4EventManager.hh"
#include "G4Field.hh"
#include "G4FieldManager.hh"
#include "G4Navigator.hh"
#include "G4ProcessManager.hh"
#include "G4ProductionCutsTable.hh"
#include "G4Region.hh"
#include "G4ScreeningMottCrossSection.hh"
#include "G4Step.hh"
#include "G4TransportationManager.hh"
#include "G4UrbanMscModel.hh"
#include "G4VMultipleScattering.hh"
#include "G4WentzelOKandVIxSection.hh"
#include <atomic>
#include <cmath>
#include <cstdio>
#include <dlfcn.h>
#include <filesystem>
#include <fstream>
#include <map>
#include <unistd.h>

namespace exact {
// Read the four persistent Urban variables at entry, before GPIL. Explicit
// instantiation permits naming a private member without altering class layout.
template<class Tag, auto M> struct Access {
  friend auto member(Tag) { return M; }
};
#define FIELD(x) struct x { friend auto member(x); }; template struct Access<x, &G4UrbanMscModel::x>
FIELD(rangeinit);
FIELD(fr);
FIELD(tlimitmin);
FIELD(firstStep);
#undef FIELD

template<class T> void put(FILE* file, const T& x) {
  if (!file || std::fwrite(&x, sizeof x, 1, file) != 1) std::abort();
}

// Tabulate the material terms, including the Mott polynomial at five
// interpolation nodes. Angular sampling and the soft/hard split stay on device.
struct Cross : G4WentzelOKandVIxSection {
  void write(FILE* f, int sign) {
    const G4ParticleDefinition* part = G4Electron::ElectronDefinition();
    if (sign > 0) part = G4Positron::PositronDefinition();
    Initialise(part, std::cos(G4EmParameters::Instance()->MscThetaLimit()));
    if (!fMottXSection || fNucFormfactor != fExponentialNF) std::abort();
    auto* cuts = G4ProductionCutsTable::GetProductionCutsTable();
    for (int i = 0; i < int(cuts->GetTableSize()); ++i) {
      auto* m = cuts->GetMaterialCutsCouple(i)->GetMaterial();
      int n = int(m->GetNumberOfElements());
      std::vector<Element> a(n);
      for (int k = 0; k < grid; ++k) {
        double energy = std::pow(10., 1 + 0.01*k);
        double limit = SetupKinematic(energy, m);
        double transport = 0;
        for (int j = 0; j < n; ++j) {
          int z = m->GetElement(j)->GetZasInt();
          double density = m->GetVecNbOfAtomsPerVolume()[j];
          SetupTarget(z, cuts->GetEnergyCutsVector(1)->at(i));
          transport += density * ComputeTransportCrossSectionPerAtom(limit);
          auto& el = a[j];
          el = {double(z), density*kinFactor, screenZ, formfactA, 1-cosTetMaxElec,
                fMottFactor, {}, targetMass};
          fMottXSection->SetupKinematic(energy, z);
          for (int l = 0; l < 5; ++l)
            el.mott[l] = fMottXSection->RatioMottRutherfordCosT(0.375*l);
        }
        put(f, Wentzel{i, sign, k, n, 1-limit, transport > 0 ? 1/transport : 1.e30, m->GetRadlen(), factB});
        for (auto& el : a) put(f, el);
      }
    }
  }
};

void exportTables() {
  if (!std::getenv("EXACT_TABLES")) return;
  const std::string path = std::getenv("EXACT_TABLES");
  auto previous = std::signal(SIGSEGV, [](int sig) {
    void* frames[64];
    int n = backtrace(frames,64);
    backtrace_symbols_fd(frames,n,2);
    std::_Exit(128+sig);
  });
  std::fprintf(stderr,"Exporting tables at end of run\n");
  G4HepEmState state{new G4HepEmParameters{},new G4HepEmData{}};
  InitHepEmParameters(state.fParameters);
  InitG4HepEmData(state.fData);
  InitMaterialAndCoupleData(state.fData,state.fParameters);
  InitElectronData(state.fData,state.fParameters,true,2);
  InitElectronData(state.fData,state.fParameters,false,2);
  InitGammaData(state.fData,state.fParameters,2);
  std::fprintf(stderr,"Writing tables\n");
  std::ofstream os(path + "/hep.json");
  G4HepEmStateToJson(os, &state);
  os.close();
  if (!os) std::abort();
  FILE* f = std::fopen((path + "/wentzel.bin").c_str(), "wb");
  std::fprintf(stderr,"Writing Wentzel tables\n");
  Cross{}.write(f, -1);
  Cross{}.write(f, 1);
  if (std::fclose(f)) std::abort();
  std::signal(SIGSEGV, previous);
}

unsigned long draws() {
  static auto fn = reinterpret_cast<unsigned long(*)()>(dlsym(RTLD_DEFAULT, "g5_engine_draws"));
  return fn ? fn() : 0;
}

int event() { return G4EventManager::GetEventManager()->GetConstCurrentEvent()->GetEventID(); }
Vec xyz(G4ThreeVector v) { return {v.x(),v.y(),v.z()}; }
struct Writer {
  FILE *input{}, *ref{}, *places{}, *walk{};
  Input s{};
  double length{};
  G4Navigator nav;
  std::map<std::vector<int>,int> ids;
  Writer() {
    if (!std::getenv("EXACT_DIR")) return;
    if (std::filesystem::current_path().filename() != "w000") return;
    static std::atomic<int> next{};
    std::string name = std::string(std::getenv("EXACT_DIR")) + "/" + std::to_string(next++);
    auto open = [&](const char* kind) {
      auto* f = std::fopen((name + kind).c_str(), "wb");
      if (!f) std::abort();
      return f;
    };
    input = open(".input"); ref = open(".ref"); places = open(".places"); walk = open(".walk");
    nav.SetWorldVolume(G4TransportationManager::GetTransportationManager()->GetNavigatorForTracking()->GetWorldVolume());
  }
  ~Writer() {
    for (auto* f : {input,ref,places,walk}) if (f && std::fclose(f)) std::abort();
  }
  int placement(const G4VTouchable& h) {
    Placement p{};
    p.depth = h.GetHistoryDepth()+1;
    if (p.depth > 16) std::abort();
    std::vector<int> key;
    for (int i = 0; i < p.depth; ++i) {
      key.push_back(p.id[i] = h.GetVolume(i)->GetInstanceID());
      key.push_back(p.copy[i] = h.GetCopyNumber(i));
    }
    auto [it, added] = ids.try_emplace(key, int(ids.size()));
    if (added) {
      auto* lv = h.GetVolume()->GetLogicalVolume();
      p.couple = lv->GetMaterialCutsCouple() ? lv->GetMaterialCutsCouple()->GetIndex() : -1;
      p.plate = lv->GetRegion() && lv->GetRegion()->GetName().rfind("G5Absorber",0) == 0;
      const auto& tf = h.GetHistory()->GetTopTransform();
      p.origin = xyz(tf.TransformPoint({0,0,0}));
      for (int i = 0; i < 3; ++i) {
        G4ThreeVector u;
        u[i] = 1;
        p.axis[i] = xyz(tf.TransformAxis(u));
      }
      if (!lv->GetNoDaughters()) {
        if (auto* b = dynamic_cast<G4Box*>(lv->GetSolid())) {
          p.shape = 1;
          p.half = {b->GetXHalfLength(),b->GetYHalfLength(),b->GetZHalfLength()};
        } else if (auto* t = dynamic_cast<G4Trd*>(lv->GetSolid())) {
          p.shape = 2;
          p.half = {(t->GetXHalfLength1()+t->GetXHalfLength2())/2,
                    (t->GetYHalfLength1()+t->GetYHalfLength2())/2,t->GetZHalfLength()};
          p.sx = (t->GetXHalfLength2()-p.half.x)/p.half.z;
          p.sy = (t->GetYHalfLength2()-p.half.y)/p.half.z;
        }
      }
      put(places,p);
    }
    return it->second;
  }
};
thread_local Writer out;
bool recording() { return out.input != nullptr; }

void begin(const G4Track* t, double previous) {
  if (!out.input) return;
  auto* touch = t->GetNextTouchable();
  if (!touch || !touch->GetVolume()) return;
  auto* reg = touch->GetVolume()->GetLogicalVolume()->GetRegion();
  if (!reg) return;
  const auto& name = reg->GetName();
  if (name != "ECalBarrelRegion" && name != "ECalEndcapRegion" && name != "HCalBarrelRegion" &&
      name != "HCalEndcapRegion" && name != "G5AbsorberECal" && name != "G5AbsorberHCal") return;
  auto& s = out.s;
  s = {};
  out.length = 0;
  s.event = event(); s.track = t->GetTrackID(); s.step = t->GetCurrentStepNumber();
  s.pdg = t->GetDefinition()->GetPDGEncoding();
  s.rest = t->GetTrackStatus() == fStopButAlive;
  s.previous = previous;
  auto* a = t->GetStep()->GetPostStepPoint();
  s.safety = a->GetSafety(); s.status = a->GetStepStatus(); s.boundary = s.status == fGeomBoundary;
  s.time = t->GetGlobalTime(); s.energy = t->GetKineticEnergy();
  auto x = t->GetPosition(), d = t->GetMomentumDirection();
  s.pos = xyz(x); s.dir = xyz(d);
  s.volume = out.placement(*touch);
  s.neighbor = -1;
  if (!s.rest) {
    auto* fm = G4TransportationManager::GetTransportationManager()->GetFieldManager();
    if (auto* field = fm->GetDetectorField()) {
      double point[] = {x.x(),x.y(),x.z(),s.time}, value[6]{};
      field->GetFieldValue(point,value);
      if (value[0] || value[1]) std::abort();
      s.bz = value[2]/CLHEP::tesla;
    }
    // Independent geometry query. No use of the actual step or its endpoint.
    out.nav.ResetHierarchyAndLocate(x,d,*touch);
    s.distance = out.nav.ComputeStep(x,d,1.e6,s.isotropic);
    if (s.distance < 1.e6) {
      out.nav.SetGeometricallyLimitedStep();
      if (out.nav.LocateGlobalPointAndSetup(x+s.distance*d,&d,true,false))
        s.neighbor = out.placement(*out.nav.CreateTouchableHistoryHandle()());
    }
  }
  for (auto& v : s.left) v = -1;
  auto* list = t->GetDefinition()->GetProcessManager()->GetProcessList();
  bool urban = false;
  for (int i = 0; i < int(list->size()); ++i) {
    auto* p = (*list)[i];
    if (auto* m = dynamic_cast<G4VMultipleScattering*>(p)) {
      for (int j = 0; j < m->NumberOfModels(); ++j) {
        if (auto* u = dynamic_cast<G4UrbanMscModel*>(m->GetModelByIndex(j))) {
          s.first = u->*member(firstStep{});
          s.initial = u->*member(rangeinit{});
          s.factor = u->*member(fr{});
          s.minimum = u->*member(tlimitmin{});
          urban = true;
        }
      }
    }
    const auto& n = p->GetProcessName();
    int k = n=="eIoni" ? 0 : n=="eBrem" ? 1 : n=="annihil" ? 2 :
      (n=="electronNuclear" || n=="positronNuclear") ? 3 : n=="CoulombScat" ? 4 : -1;
    if (k >= 0) {
      s.left[k] = p->GetNumberOfInteractionLengthLeft();
      s.mfp[k] = p->GetCurrentInteractionLength();
    }
  }
  if (!urban) std::abort();
}
void geometric(double l) { out.length = l; }
void finish(const G4Step* step) {
  auto* t = step->GetTrack();
  if (!out.input || std::abs(t->GetDefinition()->GetPDGEncoding()) != 11) return;
  const auto& s = out.s;
  if (s.track != t->GetTrackID() || s.step != t->GetCurrentStepNumber() || s.event != event()) std::abort();
  put(out.input, s);
  put(out.ref, Reference{s.event,s.track,s.step,t->GetTrackStatus(),out.length,step->GetStepLength()});
}
void plane(const G4Track* t, const G4LogicalVolume* from, const G4LogicalVolume* to, Vec x,
           double time, Vec y, double end, int n, int why, unsigned long before) {
  if (out.walk) put(out.walk,Walk{event(),t->GetTrackID(),t->GetCurrentStepNumber()+n,
    from->GetMaterialCutsCouple()->GetIndex(),to ? to->GetMaterialCutsCouple()->GetIndex() : -1,
    why,x,xyz(t->GetMomentumDirection()),y,time,t->GetKineticEnergy(),end,draws()-before});
}
}
