// Replay of captured Bertini calls (docs/benchmarks/bertini_capture.md).
//   g5_cascade_replay select <corpus out> <n> <class minimum> <rec files...>   the n calls of lowest priority, and up to <class minimum>
//                                                                             calls of each smaller class (instance, particle); prints them
//   g5_cascade_replay run <manifest> <corpus> <order> [repeat] [warm] [times]  order: original, shuffle:<seed>, part:<first>:<count>
//                                                                             the first <warm> repetitions are not timed in cpu_ns_timed;
//                                                                             <times> receives the timed CPU of each call (index,cpu_ns)
// "run" builds FTFP_BERT in a serial run manager, finds the Bertini instances by the same walk as the capture, checks the slots against
// the manifest, and replays each call from its engine state. It prints one line per call, and a summary. The corpus must be read to its
// last byte; the summary gives the number of records read.
#include "G4CascadeInterface.hh"
#include "G4Box.hh"
#include "G4GammaGeneralProcess.hh"
#include "G4HadProjectile.hh"
#include "G4HadronicProcess.hh"
#include "G4IonTable.hh"
#include "G4LogicalVolume.hh"
#include "G4NistManager.hh"
#include "G4Nucleus.hh"
#include "G4PVPlacement.hh"
#include "G4ParticleTable.hh"
#include "G4PhysListFactory.hh"
#include "G4ProcessManager.hh"
#include "G4RunManager.hh"
#include "G4SystemOfUnits.hh"
#include "G4VUserDetectorConstruction.hh"
#include "Randomize.hh"

#include <algorithm>
#include <cstdio>
#include <ctime>
#include <fstream>
#include <map>
#include <random>
#include <set>
#include <sstream>

#include "CascadeRecord.h"
using namespace g5cascade;

namespace {
struct Rec {
  RecordHead h;
  std::vector<unsigned long> engine;
  std::vector<unsigned char> output;
};

bool readRec(std::FILE* f, Rec& r) {
  if (std::fread(&r.h, sizeof r.h, 1, f) != 1) return false;
  if (r.h.magic != 0x47354342 || r.h.version != 1) { std::fprintf(stderr, "bad record\n"); std::exit(2); }
  r.engine.resize(r.h.nEngine); r.output.resize(r.h.nOutput);
  if (std::fread(r.engine.data(), sizeof(unsigned long), r.h.nEngine, f) != r.h.nEngine) return false;
  if (r.h.nOutput && std::fread(r.output.data(), 1, r.h.nOutput, f) != r.h.nOutput) return false;
  return true;
}
void writeRec(std::FILE* f, const Rec& r) {
  std::fwrite(&r.h, sizeof r.h, 1, f);
  std::fwrite(r.engine.data(), sizeof(unsigned long), r.engine.size(), f);
  if (!r.output.empty()) std::fwrite(r.output.data(), 1, r.output.size(), f);
}
uint64_t cpuNow() { timespec t; clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t); return uint64_t(t.tv_sec) * 1000000000ULL + uint64_t(t.tv_nsec); }

class World : public G4VUserDetectorConstruction {
 public:
  G4VPhysicalVolume* Construct() override {
    auto* box = new G4Box("w", 1 * m, 1 * m, 1 * m);
    auto* lv = new G4LogicalVolume(box, G4NistManager::Instance()->FindOrBuildMaterial("G4_Galactic"), "w");
    return new G4PVPlacement(nullptr, {}, lv, "w", nullptr, false, 0);
  }
};

int select(int argc, char** argv) {
  const std::string out = argv[2]; const size_t n = std::stoul(argv[3]); const size_t classMin = std::stoul(argv[4]);
  std::vector<Rec> all;
  for (int i = 5; i < argc; ++i) {
    std::FILE* f = std::fopen(argv[i], "rb"); if (!f) { std::fprintf(stderr, "cannot open %s\n", argv[i]); return 2; }
    Rec r; while (readRec(f, r)) all.push_back(r);
    std::fclose(f);
  }
  std::sort(all.begin(), all.end(), [](const Rec& a, const Rec& b) { return a.h.priority < b.h.priority; });
  std::vector<char> take(all.size(), 0);
  std::map<std::pair<int, std::string>, size_t> perClass;
  for (size_t i = 0; i < all.size() && i < n; ++i) { take[i] = 1; perClass[{all[i].h.instance, all[i].h.particle}]++; }
  for (size_t i = n; i < all.size(); ++i) {
    auto& c = perClass[{all[i].h.instance, all[i].h.particle}];
    if (c < classMin) { take[i] = 2; ++c; }
  }
  std::FILE* f = std::fopen(out.c_str(), "wb");
  size_t k = 0;
  std::printf("index,kind,priority,run_seed,event,ordinal,instance,particle,ekin,A,Z,cpu_ns\n");
  for (size_t i = 0; i < all.size(); ++i) if (take[i]) {
    writeRec(f, all[i]);
    const auto& h = all[i].h;
    std::printf("%zu,%s,%llu,%llu,%d,%u,%d,%s,%.17g,%d,%d,%llu\n", k++, take[i] == 1 ? "lowest" : "class", (unsigned long long)h.priority, (unsigned long long)h.runSeed,
                h.event, h.ordinal, h.instance, h.particle, h.ekin, h.A, h.Z, (unsigned long long)h.cpuNs);
  }
  std::fclose(f);
  std::fprintf(stderr, "read %zu records, wrote %zu\n", all.size(), k);
  return 0;
}

// The same walk as the capture library: particle table order, process list order, slots of the model lists.
std::map<int, G4HadronicInteraction*> walk(std::vector<std::string>& slots) {
  std::map<G4HadronicInteraction*, int> ids;
  std::set<G4VProcess*> seen;  // a process shared by several particles is listed under the first
  auto one = [&](G4VProcess* proc, const std::string& particle) {
    auto* hp = dynamic_cast<G4HadronicProcess*>(proc);
    if (!hp || !seen.insert(proc).second) return;
    auto& list = hp->GetHadronicInteractionList();
    for (size_t k = 0; k < list.size(); ++k) {
      G4HadronicInteraction* m = list[k];
      const bool bert = dynamic_cast<G4CascadeInterface*>(m) != nullptr;
      if (!bert && std::string(typeid(*m).name()).find("VDNuclearModel") == std::string::npos) continue;
      auto it = ids.find(m);
      if (it == ids.end()) it = ids.emplace(m, int(ids.size())).first;
      std::ostringstream s;
      s << "G5_CASCADE_SLOT instance=" << it->second << " particle=" << particle << " process=" << proc->GetProcessName() << " slot=" << k
        << " model=" << m->GetModelName() << " class=" << typeid(*m).name() << " bertini=" << bert;
      slots.push_back(s.str());
    }
  };
  auto* it = G4ParticleTable::GetParticleTable()->GetIterator();
  it->reset();
  while ((*it)()) {
    G4ParticleDefinition* pd = it->value();
    G4ProcessManager* pm = pd->GetProcessManager();
    if (!pm) continue;
    G4ProcessVector* pv = pm->GetProcessList();
    for (size_t k = 0; k < pv->size(); ++k) {
      one((*pv)[k], pd->GetParticleName());
      if (auto* gg = dynamic_cast<G4GammaGeneralProcess*>((*pv)[k])) if (gg->GetGammaNuclear()) one(gg->GetGammaNuclear(), pd->GetParticleName() + "/gammaGeneral");
    }
  }
  std::map<int, G4HadronicInteraction*> byId;
  for (auto& [m, i] : ids) byId[i] = m;
  return byId;
}

int run(int argc, char** argv) {
  const std::string manifest = argv[2], corpus = argv[3], order = argv[4];
  const int repeat = argc > 5 ? std::stoi(argv[5]) : 1;
  const int warm = argc > 6 ? std::stoi(argv[6]) : 0;
  const std::string timesFile = argc > 7 ? argv[7] : "";
  std::vector<std::string> want; std::string engineName;
  { std::ifstream f(manifest); std::string line;
    while (std::getline(f, line)) { if (line.rfind("G5_CASCADE_SLOT", 0) == 0) want.push_back(line); if (line.rfind("engine ", 0) == 0) engineName = line.substr(7); } }
  { std::ifstream maps("/proc/self/maps"); std::string line;
    while (std::getline(maps, line)) if (line.find("libG4processes.so") != std::string::npos) { std::printf("# library %s\n", line.substr(line.find('/')).c_str()); break; } }
  auto* rm = new G4RunManager;
  rm->SetUserInitialization(new World);
  rm->SetUserInitialization(G4PhysListFactory().GetReferencePhysList("FTFP_BERT"));
  rm->Initialize();
  rm->BeamOn(0);
  std::vector<std::string> slots;
  auto models = walk(slots);
  if (slots != want) {
    std::printf("REPLAY STOPPED: the slots differ from the manifest (%zu here, %zu there)\n", slots.size(), want.size());
    for (size_t i = 0; i < std::max(slots.size(), want.size()); ++i) std::printf(" here:  %s\n there: %s\n", i < slots.size() ? slots[i].c_str() : "-", i < want.size() ? want[i].c_str() : "-");
    return 3;
  }
  CLHEP::HepRandomEngine* eng = G4Random::getTheEngine();
  if (eng->name() != engineName) { std::printf("REPLAY STOPPED: engine %s, manifest %s\n", eng->name().c_str(), engineName.c_str()); return 3; }
  std::vector<Rec> recs;
  { std::FILE* f = std::fopen(corpus.c_str(), "rb");
    if (!f) { std::printf("REPLAY STOPPED: cannot open %s\n", corpus.c_str()); return 2; }
    Rec r; while (readRec(f, r)) recs.push_back(r);
    const long at = std::ftell(f); std::fseek(f, 0, SEEK_END); const long end = std::ftell(f); std::fclose(f);
    if (at != end) { std::printf("REPLAY STOPPED: corpus read to byte %ld of %ld\n", at, end); return 2; } }
  std::vector<size_t> idx(recs.size());
  for (size_t i = 0; i < idx.size(); ++i) idx[i] = i;
  if (order.rfind("shuffle:", 0) == 0) { std::mt19937_64 g(std::stoull(order.substr(8))); std::shuffle(idx.begin(), idx.end(), g); }
  else if (order.rfind("part:", 0) == 0) {
    const size_t a = std::stoul(order.substr(5)), n = std::stoul(order.substr(order.find(':', 5) + 1));
    idx.assign(idx.begin() + std::min(a, idx.size()), idx.begin() + std::min(a + n, idx.size()));
  } else if (order != "original") { std::printf("unknown order %s\n", order.c_str()); return 2; }
  size_t bad = 0, badOut = 0, badEng = 0, badMom = 0, badState = 0;
  uint64_t sumReplay = 0, sumCapture = 0, sumTimed = 0;
  std::vector<uint64_t> callTimed(recs.size(), 0);
  std::vector<unsigned char> buf;
  std::printf("index,instance,particle,ekin,A,Z,same_output,same_engine,cpu_ns_replay,cpu_ns_capture\n");
  for (int rep = 0; rep < repeat; ++rep) for (size_t i : idx) {
    const Rec& r = recs[i];
    const G4ParticleDefinition* def = G4ParticleTable::GetParticleTable()->FindParticle(r.h.particle);
    if (!def) def = G4IonTable::GetIonTable()->GetIon(r.h.pdg);
    G4DynamicParticle dp(def, G4ThreeVector(r.h.dir[0], r.h.dir[1], r.h.dir[2]), r.h.ekin);
    G4HadProjectile proj(dp);
    proj.SetGlobalTime(r.h.time); proj.SetBoundEnergy(r.h.bound);
    const G4LorentzVector& m4 = proj.Get4Momentum();
    const bool momOk = m4.px() == r.h.mom[0] && m4.py() == r.h.mom[1] && m4.pz() == r.h.mom[2] && m4.e() == r.h.mom[3];
    G4Nucleus nuc(r.h.A, r.h.Z);
    std::vector<unsigned long> st(r.engine.begin(), r.engine.end());
    eng->get(st);
    const bool stateOk = eng->put() == st;
    G4HadronicInteraction* model = models.at(r.h.instance);
    const uint64_t t0 = cpuNow();
    G4HadFinalState* res = model->ApplyYourself(proj, nuc);
    const uint64_t dt = cpuNow() - t0;
    if (rep >= warm) { sumTimed += dt; callTimed[i] += dt; }
    encodeOutput(res, buf);
    Hash ho; ho.bytes(buf.data(), buf.size());
    Hash he; for (unsigned long w : eng->put()) he.i(int64_t(w));
    const bool outOk = ho.a == r.h.outA && ho.b == r.h.outB, engOk = he.a == r.h.engA && he.b == r.h.engB;
    if (res) { for (size_t k = 0; k < res->GetNumberOfSecondaries(); ++k) delete res->GetSecondary(k)->GetParticle(); res->Clear(); }
    bad += !(outOk && engOk && momOk && stateOk); badOut += !outOk; badEng += !engOk; badMom += !momOk; badState += !stateOk;  // every repetition
    if (rep == 0) {
      sumReplay += dt; sumCapture += r.h.cpuNs;
      std::printf("%zu,%d,%s,%.17g,%d,%d,%d,%d,%llu,%llu\n", i, r.h.instance, r.h.particle, r.h.ekin, r.h.A, r.h.Z, int(outOk), int(engOk),
                  (unsigned long long)dt, (unsigned long long)r.h.cpuNs);
      if (!outOk && !r.output.empty()) {
        size_t k = 0; while (k < buf.size() && k < r.output.size() && buf[k] == r.output[k]) ++k;
        std::printf("# record %zu: output differs first at byte %zu of %zu (captured %zu)\n", i, k, buf.size(), r.output.size());
      }
    }
  }
  std::printf("# SUMMARY order=%s repeat=%d warm=%d records=%zu calls=%zu differ=%zu output=%zu engine=%zu momentum=%zu state=%zu cpu_ratio_replay_over_capture=%.4f cpu_ns_timed=%llu\n",
              order.c_str(), repeat, warm, recs.size(), idx.size(), bad, badOut, badEng, badMom, badState, sumCapture ? double(sumReplay) / double(sumCapture) : 0.0,
              (unsigned long long)sumTimed);
  if (!timesFile.empty()) {
    std::FILE* t = std::fopen(timesFile.c_str(), "w");
    if (!t) { std::printf("REPLAY STOPPED: cannot write %s\n", timesFile.c_str()); return 2; }
    std::fprintf(t, "index,cpu_ns\n");
    for (size_t i : idx) std::fprintf(t, "%zu,%llu\n", i, (unsigned long long)callTimed[i]);
    std::fclose(t);
  }
  delete rm;
  return bad ? 1 : 0;
}
}  // namespace

int main(int argc, char** argv) {
  if (argc >= 6 && std::string(argv[1]) == "select") return select(argc, argv);
  if (argc >= 5 && std::string(argv[1]) == "run") return run(argc, argv);
  std::fprintf(stderr, "usage: see the head of replay.cpp\n");
  return 2;
}
