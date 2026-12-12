// Capture of Bertini cascades in the official run (docs/benchmarks/bertini_capture.md).
//
// G5CascadeRunAction, at the start of each worker run, replaces every Bertini instance in the model lists of the hadronic processes (at rest
// included, and the photonuclear process inside G4GammaGeneralProcess) by a proxy. The proxy forwards every virtual function to the original,
// each call once, and makes no random draw. It adds the thread CPU time of each call to a table by instance and projectile. In mode "record"
// it also writes the inputs, the engine state and two hashes of the calls whose priority lies below a threshold. The electro- and
// muon-nuclear models, which own private Bertini instances, get a proxy that only measures time.
#include <DDG4/Factories.h>
#include <DDG4/Geant4RunAction.h>

#include "G4CascadeInterface.hh"
#include "G4CascadeParameters.hh"
#include "G4Element.hh"
#include "G4Event.hh"
#include "G4EventManager.hh"
#include "G4Exception.hh"
#include "G4GammaGeneralProcess.hh"
#include "G4HadronicInteraction.hh"
#include "G4HadronicInteractionRegistry.hh"
#include "G4HadronicProcess.hh"
#include "G4Material.hh"
#include "G4ParticleTable.hh"
#include "G4ProcessManager.hh"
#include "G4Threading.hh"
#include "Randomize.hh"

#include <atomic>
#include <cstdio>
#include <ctime>
#include <fstream>
#include <map>
#include <mutex>
#include <set>
#include <sstream>
#include <unistd.h>

#include "CascadeRecord.h"

extern char** environ;

namespace {
using namespace g5cascade;

struct Config {
  int record = 0;             // 0: count only; 1: record calls below the threshold
  std::string dir;            // where the files go
  uint64_t runSeed = 0;
  double threshold = 0;       // fraction of the priority range that is recorded
  std::map<std::pair<int, std::string>, double> classThreshold;  // larger thresholds for small classes: instance, particle
  uint64_t contigSeed = 0;    // the process with this run seed records every call of its first contigEvents events
  int contigEvents = 0;
  int keepOutputs = 100;      // records per thread that keep the whole output
};
thread_local Config cfg;  // each worker sets its own copy in begin(), before its first event
std::mutex gmutex;
std::atomic<int> threadCounter{0};

uint64_t mix(uint64_t x) {  // splitmix64
  x += 0x9e3779b97f4a7c15ULL; x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL; x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL; return x ^ (x >> 31);
}
uint64_t cpuNow() { timespec t; clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t); return uint64_t(t.tv_sec) * 1000000000ULL + uint64_t(t.tv_nsec); }

[[noreturn]] void refuse(const std::string& why) {
  std::printf("G5_CASCADE REFUSED: %s\n", why.c_str()); std::fflush(stdout);
  G4Exception("G5Cascade", "g5c001", FatalException, why.c_str());
  std::_Exit(1);
}

struct ThreadState {
  int thread = -1;
  int lastEvent = -1;
  uint32_t ordinal = 0;
  int kept = 0;
  std::map<std::pair<int, std::string>, std::pair<uint64_t, uint64_t>> table;  // calls, CPU ns
  std::FILE* rec = nullptr;
  std::FILE* contig = nullptr;
  std::vector<unsigned char> buf;
};
thread_local ThreadState ts;

class Proxy : public G4HadronicInteraction {
  G4HadronicInteraction* m_orig;
  int m_instance;
  bool m_bertini;

public:
  Proxy(G4HadronicInteraction* orig, int instance, bool bertini)
      : G4HadronicInteraction(orig->GetModelName()), m_orig(orig), m_instance(instance), m_bertini(bertini) {
    G4HadronicInteractionRegistry::Instance()->RemoveMe(this);  // owned by the run action, not by the registry
    SetMinEnergy(orig->GetMinEnergy()); SetMaxEnergy(orig->GetMaxEnergy());
    SetVerboseLevel(orig->GetVerboseLevel()); SetRecoilEnergyThreshold(orig->GetRecoilEnergyThreshold());
  }
  G4HadronicInteraction* original() const { return m_orig; }
  int instance() const { return m_instance; }

  G4HadFinalState* ApplyYourself(const G4HadProjectile& p, G4Nucleus& n) override {
    const G4Event* ev = G4EventManager::GetEventManager()->GetConstCurrentEvent();
    const int event = ev ? ev->GetEventID() : -1;
    if (event != ts.lastEvent) { ts.lastEvent = event; ts.ordinal = 0; }
    const uint32_t ordinal = ts.ordinal++;
    const std::string& pname = p.GetDefinition()->GetParticleName();
    std::FILE* out = nullptr;
    uint64_t prio = 0;
    if (cfg.record && m_bertini) {
      prio = mix(cfg.runSeed ^ mix(uint64_t(uint32_t(event)) ^ mix(ordinal)));
      auto c = cfg.classThreshold.find({m_instance, pname});
      const double thr = c == cfg.classThreshold.end() ? cfg.threshold : c->second;
      if (cfg.contigEvents && cfg.runSeed == cfg.contigSeed && event >= 0 && event < cfg.contigEvents) out = ts.contig;
      else if (double(prio) < thr * 18446744073709551616.0) out = ts.rec;
    }
    RecordHead h;
    std::vector<unsigned long> before;
    if (out) {
      before = G4Random::getTheEngine()->put();
      h.priority = prio; h.runSeed = cfg.runSeed; h.event = event; h.ordinal = ordinal; h.instance = m_instance; h.thread = ts.thread;
      h.pdg = p.GetDefinition()->GetPDGEncoding(); std::snprintf(h.particle, sizeof h.particle, "%s", pname.c_str());
      h.ekin = p.GetKineticEnergy();
      const G4LorentzVector& m = p.Get4Momentum(); h.mom[0] = m.px(); h.mom[1] = m.py(); h.mom[2] = m.pz(); h.mom[3] = m.e();
      h.dir[0] = p.GetMomentumDirection().x(); h.dir[1] = p.GetMomentumDirection().y(); h.dir[2] = p.GetMomentumDirection().z();
      h.bound = p.GetBoundEnergy(); h.time = p.GetGlobalTime(); h.A = n.GetA_asInt(); h.Z = n.GetZ_asInt();
    }
    const uint64_t t0 = cpuNow();
    G4HadFinalState* r = m_orig->ApplyYourself(p, n);
    const uint64_t dt = cpuNow() - t0;
    auto& e = ts.table[{m_instance, pname}]; e.first += 1; e.second += dt;
    if (out) {
      h.cpuNs = dt;
      encodeOutput(r, ts.buf);
      g5cascade::Hash ho; ho.bytes(ts.buf.data(), ts.buf.size()); h.outA = ho.a; h.outB = ho.b;
      const std::vector<unsigned long> after = G4Random::getTheEngine()->put();
      g5cascade::Hash he; for (unsigned long w : after) he.i(int64_t(w)); h.engA = he.a; h.engB = he.b;
      h.nEngine = uint32_t(before.size());
      const bool keep = ts.kept < cfg.keepOutputs; ts.kept += keep;
      h.nOutput = keep ? uint32_t(ts.buf.size()) : 0;
      std::fwrite(&h, sizeof h, 1, out);
      std::fwrite(before.data(), sizeof(unsigned long), before.size(), out);
      if (keep) std::fwrite(ts.buf.data(), 1, ts.buf.size(), out);
    }
    return r;
  }
  G4bool IsApplicable(const G4HadProjectile& p, G4Nucleus& n) override { return m_orig->IsApplicable(p, n); }
  G4double SampleInvariantT(const G4ParticleDefinition* p, G4double plab, G4int Z, G4int A) override { return m_orig->SampleInvariantT(p, plab, Z, A); }
  const std::pair<G4double, G4double> GetFatalEnergyCheckLevels() const override { return m_orig->GetFatalEnergyCheckLevels(); }
  std::pair<G4double, G4double> GetEnergyMomentumCheckLevels() const override { return m_orig->GetEnergyMomentumCheckLevels(); }
  void ModelDescription(std::ostream& o) const override { m_orig->ModelDescription(o); }
  void BuildPhysicsTable(const G4ParticleDefinition& p) override { m_orig->BuildPhysicsTable(p); }
  void InitialiseModel() override { m_orig->InitialiseModel(); }
};

// The master of a multi-threaded run tracks nothing. A serial run (one thread) tracks on the master.
bool skipThread() { return G4Threading::IsMultithreadedApplication() && !G4Threading::IsWorkerThread(); }

bool isVDNuclear(G4HadronicInteraction* m) { return std::string(typeid(*m).name()).find("VDNuclearModel") != std::string::npos; }

void checkSame(Proxy* p, G4HadronicInteraction* o) {
  for (const G4Material* mat : *G4Material::GetMaterialTable()) {
    if (p->IsBlocked(mat) != o->IsBlocked(mat)) refuse("IsBlocked differs for " + mat->GetName());
    for (size_t k = 0; k < mat->GetNumberOfElements(); ++k) {
      const G4Element* el = mat->GetElement(int(k));
      if (p->GetMinEnergy(mat, el) != o->GetMinEnergy(mat, el) || p->GetMaxEnergy(mat, el) != o->GetMaxEnergy(mat, el))
        refuse("energy limits differ for " + mat->GetName() + " " + el->GetName() + " in " + o->GetModelName());
      if (p->IsBlocked(el) != o->IsBlocked(el)) refuse("IsBlocked differs for " + el->GetName());
    }
  }
  if (p->GetFatalEnergyCheckLevels() != o->GetFatalEnergyCheckLevels() || p->GetEnergyMomentumCheckLevels() != o->GetEnergyMomentumCheckLevels())
    refuse("energy check levels differ in " + o->GetModelName());
}

}  // namespace

namespace dd4hep::sim {
class G5CascadeRunAction : public Geant4RunAction {
  int m_record = 0, m_contigEvents = 0, m_keep = 100;
  std::string m_dir, m_thresholds;
  double m_threshold = 0;
  int m_seed = 0, m_contigSeed = -1;
  std::map<G4HadronicInteraction*, Proxy*> m_proxies;  // per worker: this action is thread-local
  std::vector<std::string> m_slots;

  // A process shared by several particles (muon-nuclear, Bertini capture at rest) is wrapped and listed under the first.
  void wrap(G4VProcess* proc, const std::string& particle, std::map<G4HadronicInteraction*, int>& ids, std::set<G4VProcess*>& seen) {
    auto* hp = dynamic_cast<G4HadronicProcess*>(proc);
    if (!hp || !seen.insert(proc).second) return;
    auto& list = hp->GetHadronicInteractionList();
    for (size_t k = 0; k < list.size(); ++k) {
      G4HadronicInteraction* m = list[k];
      if (dynamic_cast<Proxy*>(m)) return;  // installed in an earlier run
      const bool bert = dynamic_cast<G4CascadeInterface*>(m) != nullptr;
      if (!bert && !isVDNuclear(m)) continue;
      auto it = ids.find(m);
      if (it == ids.end()) it = ids.emplace(m, int(ids.size())).first;
      Proxy*& px = m_proxies[m];
      if (!px) { px = new Proxy(m, it->second, bert); checkSame(px, m); }
      list[k] = px;
      std::ostringstream s;
      s << "G5_CASCADE_SLOT instance=" << it->second << " particle=" << particle << " process=" << proc->GetProcessName() << " slot=" << k
        << " model=" << m->GetModelName() << " class=" << typeid(*m).name() << " bertini=" << bert;
      m_slots.push_back(s.str());
    }
  }

public:
  G5CascadeRunAction(Geant4Context* c, const std::string& n) : Geant4RunAction(c, n) {
    declareProperty("Record", m_record); declareProperty("Dir", m_dir); declareProperty("RunSeed", m_seed);
    declareProperty("Threshold", m_threshold); declareProperty("ClassThresholds", m_thresholds);
    declareProperty("ContigSeed", m_contigSeed); declareProperty("ContigEvents", m_contigEvents); declareProperty("KeepOutputs", m_keep);  }

  void begin(const G4Run*) override {
    if (skipThread()) return;
    {
      cfg.record = m_record; cfg.dir = m_dir; cfg.runSeed = uint64_t(m_seed); cfg.threshold = m_threshold;
      cfg.contigSeed = uint64_t(m_contigSeed); cfg.contigEvents = m_contigEvents; cfg.keepOutputs = m_keep;
      cfg.classThreshold.clear();
      if (!m_thresholds.empty()) {
        std::ifstream f(m_thresholds);
        int inst; std::string part; double thr;
        while (f >> inst >> part >> thr) cfg.classThreshold[{inst, part}] = thr;
      }
    }
    if (m_dir.empty()) refuse("no Dir");
    if (ts.thread < 0) ts.thread = threadCounter++;
    std::map<G4HadronicInteraction*, int> ids;
    std::set<G4VProcess*> seen;
    m_slots.clear();
    auto* it = G4ParticleTable::GetParticleTable()->GetIterator();
    it->reset();
    while ((*it)()) {
      G4ParticleDefinition* pd = it->value();
      G4ProcessManager* pm = pd->GetProcessManager();
      if (!pm) continue;
      G4ProcessVector* pv = pm->GetProcessList();
      for (size_t k = 0; k < pv->size(); ++k) {
        G4VProcess* proc = (*pv)[k];
        wrap(proc, pd->GetParticleName(), ids, seen);
        if (auto* gg = dynamic_cast<G4GammaGeneralProcess*>(proc)) if (gg->GetGammaNuclear()) wrap(gg->GetGammaNuclear(), pd->GetParticleName() + "/gammaGeneral", ids, seen);
      }
    }
    // Bertini instances that the walk did not reach, with what owns them where we can tell.
    std::vector<std::string> unreached;
    for (G4HadronicInteraction* m : G4HadronicInteractionRegistry::Instance()->FindAllModels("BertiniCascade"))
      if (!dynamic_cast<Proxy*>(m) && !ids.count(m)) { std::ostringstream s; s << "G5_CASCADE_UNREACHED " << m->GetModelName() << " " << static_cast<void*>(m); unreached.push_back(s.str()); }
    char name[512];
    std::snprintf(name, sizeof name, "%s/rec_%d_%d.bin", m_dir.c_str(), int(getpid()), ts.thread);
    if (m_record && !ts.rec) { ts.rec = std::fopen(name, "wb"); std::snprintf(name, sizeof name, "%s/contig_%d_%d.bin", m_dir.c_str(), int(getpid()), ts.thread); ts.contig = std::fopen(name, "wb"); }
    std::lock_guard<std::mutex> lk(gmutex);
    static bool first = true;
    if (first) {
      first = false;
      std::snprintf(name, sizeof name, "%s/manifest_%d.txt", m_dir.c_str(), int(getpid()));
      std::ofstream f(name);
      f << "run_seed " << m_seed << "\nengine " << G4Random::getTheEngine()->name() << "\nengine_words " << G4Random::getTheEngine()->put().size() << "\n";
      for (const auto& s : m_slots) f << s << "\n";
      for (const auto& s : unreached) f << s << "\n";
      f << "--- G4CascadeParameters\n"; G4CascadeParameters::DumpConfiguration(f);
      f << "--- environment\n";
      for (char** e = environ; *e; ++e) { std::string v(*e); if (v.rfind("G4", 0) == 0 || v.rfind("G5_", 0) == 0) f << v << "\n"; }
      f << "--- libraries\n";
      std::ifstream maps("/proc/self/maps"); std::string line; std::map<std::string, int> seen;
      while (std::getline(maps, line)) { auto p = line.find('/'); if (p != std::string::npos && line.find(".so") != std::string::npos && !seen[line.substr(p)]++) f << line.substr(p) << "\n"; }
      std::printf("G5_CASCADE installed: %zu slots, %zu instances reached, %zu Bertini instances not reached, record=%d\n", m_slots.size(), ids.size(), unreached.size(), m_record);
      std::fflush(stdout);
    }
  }

  void end(const G4Run*) override {
    if (skipThread()) return;
    char name[512];
    std::snprintf(name, sizeof name, "%s/counts_%d_%d.txt", m_dir.c_str(), int(getpid()), ts.thread);
    std::ofstream f(name);
    for (const auto& [k, v] : ts.table) f << k.first << " " << k.second << " " << v.first << " " << v.second << "\n";
    if (ts.rec) std::fflush(ts.rec);
    if (ts.contig) std::fflush(ts.contig);
  }
};
}  // namespace dd4hep::sim

DECLARE_GEANT4ACTION(G5CascadeRunAction)
