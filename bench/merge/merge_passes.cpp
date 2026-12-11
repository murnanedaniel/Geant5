// One Geant4 output file from the two passes of docs/benchmarks/gpu_two_pass.md.
//
//   merge_passes <first.root> <out.root> --bank-event B [--per-event K] [--second-first F] [--stats out.json]
//                [--cells <cells.bin>]... [--check-run] <second.root>[@offset]...
//                [--events N]
//
// <first.root>    output of the first pass, made with --em-stop calo --em-bank.
// <second.root>   output of the second pass on the sorted bank, made with --em-owner-truth.
// --events        merge only the first N events of <first.root>.
// B               bank event of event 0 of <first.root>: worker index times events per worker (sort_bank.py).
// K, F            --em-source-per-event and --em-source-first of the second pass. Event n of a second-pass file holds
//                 the bank events F + n K to F + n K + K - 1. All second-pass files of one call share K and F; give
//                 one call per range, or an offset per file.
// --cells         calorimeter cells that the second pass summed on the device (bench/plugin/src/Geant5Cells.cpp). The
//                 second-pass files then must not hold calorimeter hits, unless --check-run is given (a run with
//                 G5_CELER_CELLS=2 holds both): the hits are then left out.
//
// The truth record is that of the first pass, unchanged. Each particle of a second-pass event stands for one owner:
// its vertex x is the code owner + 2^20 * (position of the physics event in the Geant4 event), with the owner an index
// in MCParticles of the first pass; its generator status must be the code + 1 in the low 16 bits. Contributions of
// the second pass go into the cell of the first pass with the same cell ID (energy added, contributions appended) or
// into a new cell. A summed cell gives one contribution per owner and time class, with the energy sum and the earliest time, and a
// second one for the energy past the readout window; its particle code (PDG) is 0. Tracker and muon hits are appended
// and marked as produced by a secondary. An event of the first pass that the second pass does not hold is an error, as
// is a hit without an owner.
#include <edm4hep/CaloHitContributionCollection.h>
#include <edm4hep/EventHeaderCollection.h>
#include <edm4hep/MCParticleCollection.h>
#include <edm4hep/SimCalorimeterHitCollection.h>
#include <edm4hep/SimTrackerHitCollection.h>
#include <podio/Frame.h>
#include <podio/ROOTReader.h>
#include <podio/ROOTWriter.h>

#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

#include <array>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <map>
#include <memory>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>

namespace {
  constexpr int kOwners = 1 << 20;
  std::map<std::string, double> n;

  long eventNumber(const podio::Frame& f) {
    const auto& h = f.get<edm4hep::EventHeaderCollection>("EventHeader");
    if (!h.isValid() || h.size() != 1) throw std::runtime_error("an event without one EventHeader");
    return h[0].getEventNumber();
  }

  // Owner code of a second-pass particle.
  long code(const edm4hep::MCParticle& p) {
    if (!p.isAvailable()) throw std::runtime_error("a second-pass hit without a particle");
    const double x = p.getVertex().x;
    const long c = long(x);
    if (double(c) != x || ((c + 1) & 0xffff) != (p.getGeneratorStatus() & 0xffff))
      throw std::runtime_error("a second-pass particle without a valid owner code (file of an older plugin?)");
    if (c < 0) throw std::runtime_error("a second-pass hit without an owner");
    return c;
  }
  int owner(long code, std::size_t particles) {
    if (std::size_t(code % kOwners) >= particles) throw std::runtime_error("an owner outside the truth record of the first pass");
    return int(code % kOwners);
  }

  // One Geant4 event of the second pass, with its hits sorted by physics event.
  struct Batch {
    struct Part { unsigned hit, contribution; int owner; };
    podio::Frame frame;
    std::map<std::string, std::vector<std::vector<Part>>> parts;
    Batch(podio::Frame&& f, long perEvent, bool noCalo, bool checkRun) : frame(std::move(f)) {
      for (const auto& name : frame.getAvailableCollections()) {
        const podio::CollectionBase* base = frame.get(name);
        const auto* hits = dynamic_cast<const edm4hep::SimTrackerHitCollection*>(base);
        const auto* cells = dynamic_cast<const edm4hep::SimCalorimeterHitCollection*>(base);
        if (!hits && !cells) continue;
        auto& v = parts[name];
        v.resize(perEvent);
        auto add = [&](const edm4hep::MCParticle& p, unsigned i, unsigned j) {
          const long c = code(p);
          if (c / kOwners >= perEvent) throw std::runtime_error("a hit of an event past the batch: wrong --per-event?");
          v[c / kOwners].push_back({i, j, int(c % kOwners)});
        };
        if (hits)
          for (unsigned i = 0; i < hits->size(); ++i) add((*hits)[i].getParticle(), i, 0);
        if (cells) {
          if (noCalo && checkRun) continue;
          if (noCalo && cells->size()) throw std::runtime_error("calorimeter hits in a second-pass file used with --cells");
          for (unsigned i = 0; i < cells->size(); ++i) {
            const auto h = (*cells)[i];
            unsigned j = 0;
            for (const auto& q : h.getContributions()) add(q.getParticle(), i, j++);
          }
        }
      }
    }
  };

  // Record of Geant5Cells.cpp. The records of one bank event are contiguous and sorted by collection and cell.
  struct CellRecord {
    int32_t event, owner;
    uint64_t cell;
    double energy;  // MeV
    float time;     // ns
    uint32_t steps;
    float x, y, z;  // mm
    int32_t collection;
  };
  static_assert(sizeof(CellRecord) == 48);
  const std::array<std::string, 4> kCellCollections{"ECalBarrelCollection", "ECalEndcapCollection", "HCalBarrelCollection",
                                                    "HCalEndcapCollection"};
  using CellRange = std::pair<const CellRecord*, const CellRecord*>;

  void readCells(const std::string& name, std::unordered_map<long, CellRange>& where) {
    const int fd = ::open(name.c_str(), O_RDONLY);
    struct stat st;
    if (fd < 0 || ::fstat(fd, &st) != 0) throw std::runtime_error("cannot read " + name);
    if (st.st_size % sizeof(CellRecord)) throw std::runtime_error("incomplete cell file " + name);
    if (st.st_size == 0) { ::close(fd); return; }
    void* p = ::mmap(nullptr, st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
    ::close(fd);
    if (p == MAP_FAILED) throw std::runtime_error("cannot map " + name);
    const auto* r = static_cast<const CellRecord*>(p);
    const auto* end = r + st.st_size / sizeof(CellRecord);
    while (r != end) {
      const auto* q = r;
      while (q != end && q->event == r->event) ++q;
      if (!where.emplace(r->event, CellRange{r, q}).second)
        throw std::runtime_error("cells of bank event " + std::to_string(r->event) + " in two places");
      r = q;
    }
  }
}

// records: summed cells of this event, or nullptr if the calorimeter hits are in the second-pass file
podio::Frame merge(const podio::Frame& a, const Batch& batch, int pos, const CellRange* records) {
  const podio::Frame& b = batch.frame;
  podio::Frame out;
  const auto& mcIn = a.get<edm4hep::MCParticleCollection>("MCParticles");
  if (!mcIn.isValid()) throw std::runtime_error("no MCParticles collection");
  edm4hep::MCParticleCollection mc;
  for (const auto& p : mcIn) mc.push_back(p.clone(false));
  for (std::size_t i = 0; i < mcIn.size(); ++i) {
    auto p = mc[i];
    for (const auto& q : mcIn[i].getParents()) p.addToParents(mc[q.getObjectID().index]);
    for (const auto& q : mcIn[i].getDaughters()) p.addToDaughters(mc[q.getObjectID().index]);
  }
  for (const auto& name : a.getAvailableCollections()) {
    if (name == "MCParticles") continue;
    const podio::CollectionBase* base = a.get(name);
    const podio::CollectionBase* other = b.get(name);
    if (const auto* hits = dynamic_cast<const edm4hep::SimTrackerHitCollection*>(base)) {
      edm4hep::SimTrackerHitCollection all;
      for (const auto& h : *hits) {
        auto k = h.clone(false);
        k.setParticle(mc[h.getParticle().getObjectID().index]);
        all.push_back(k);
        ++n["tracker_hits_first"];
      }
      const auto* more = dynamic_cast<const edm4hep::SimTrackerHitCollection*>(other);
      if (!more) throw std::runtime_error("second pass has no collection " + name);
      for (const auto& part : batch.parts.at(name)[pos]) {
        const int o = owner(part.owner, mc.size());
        auto k = (*more)[part.hit].clone(false);
        k.setParticle(mc[o]);
        k.setProducedBySecondary(true);
        all.push_back(k);
        ++n["tracker_hits_second"];
      }
      out.put(std::move(all), name);
    } else if (const auto* cells = dynamic_cast<const edm4hep::SimCalorimeterHitCollection*>(base)) {
      const auto* more = dynamic_cast<const edm4hep::SimCalorimeterHitCollection*>(other);
      if (!more) throw std::runtime_error("second pass has no collection " + name);
      struct Cell { edm4hep::SimCalorimeterHit hit; double energy; std::vector<edm4hep::MutableCaloHitContribution> parts; };
      std::vector<Cell> all;
      std::unordered_map<uint64_t, std::size_t> where;
      all.reserve(cells->size() + more->size());
      for (const auto& h : *cells) {
        if (!where.emplace(h.getCellID(), all.size()).second) throw std::runtime_error("two cells with one ID in " + name);
        Cell c{h, h.getEnergy(), {}};
        for (const auto& q : h.getContributions()) {
          auto k = q.clone(false);
          k.setParticle(mc[q.getParticle().getObjectID().index]);
          c.parts.push_back(k);
        }
        n["energy_first_gev"] += h.getEnergy();
        all.push_back(std::move(c));
      }
      n["cells_first"] += cells->size();
      auto cellAt = [&](uint64_t id, auto&& make) -> Cell& {
        const auto [it, fresh] = where.emplace(id, all.size());
        if (fresh) all.push_back(Cell{make(), 0, {}});
        ++n[fresh ? "cells_new" : "cells_shared"];
        return all[it->second];
      };
      auto append = [&](Cell& c, edm4hep::MutableCaloHitContribution k, int o, double energy) {
        k.setParticle(mc[o]);
        c.parts.push_back(k);
        c.energy += energy;
        n["energy_second_gev"] += energy;
        ++n["contributions_second"];
      };
      std::size_t last = std::size_t(-1);
      Cell* c = nullptr;
      for (const auto& part : batch.parts.at(name)[pos]) {
        const auto h = (*more)[part.hit];
        if (part.hit != last) c = &cellAt(h.getCellID(), [&] { return h; });
        last = part.hit;
        const auto q = h.getContributions(part.contribution);
        append(*c, q.clone(false), owner(part.owner, mc.size()), q.getEnergy());
      }
      if (records) {
        const CellRecord* before = nullptr;
        for (const auto* r = records->first; r != records->second; ++r) {
          const int col = r->collection & 3;
          if (r->collection < 0 || r->collection > 11) throw std::runtime_error("a cell record without a collection");
          if (kCellCollections[col] != name) continue;
          if (r->owner < 0 || std::size_t(r->owner) >= mc.size()) throw std::runtime_error("a cell record without a valid owner");
          if (!before || before->cell != r->cell) {
            c = &cellAt(r->cell, [&] {
              edm4hep::MutableSimCalorimeterHit h;
              h.setCellID(r->cell);
              h.setPosition({r->x, r->y, r->z});
              return edm4hep::SimCalorimeterHit(h);
            });
          }
          before = r;
          const double energy = 1e-3 * r->energy;
          edm4hep::MutableCaloHitContribution k;
          k.setEnergy(float(energy));
          k.setTime(r->time);
          append(*c, k, r->owner, energy);
          ++n["cell_records"];
        }
      }
      edm4hep::SimCalorimeterHitCollection keep;
      edm4hep::CaloHitContributionCollection parts;
      for (auto& c : all) {
        auto k = c.hit.clone(false);
        k.setEnergy(float(c.energy));
        for (auto& q : c.parts) { parts.push_back(q); k.addToContributions(q); }
        keep.push_back(k);
      }
      out.put(std::move(parts), name + "Contributions");
      out.put(std::move(keep), name);
    } else if (dynamic_cast<const edm4hep::CaloHitContributionCollection*>(base)) {
      continue;  // written with its cells
    } else if (const auto* header = dynamic_cast<const edm4hep::EventHeaderCollection*>(base)) {
      edm4hep::EventHeaderCollection keep;
      for (const auto& h : *header) keep.push_back(h.clone());
      out.put(std::move(keep), name);
    } else {
      throw std::runtime_error("collection " + name + " has a type this tool does not know");
    }
  }
  out.put(std::move(mc), "MCParticles");
  const auto& par = a.getParameters();
  for (const auto& k : par.getKeys<int>()) out.putParameter(k, *par.get<std::vector<int>>(k));
  for (const auto& k : par.getKeys<float>()) out.putParameter(k, *par.get<std::vector<float>>(k));
  for (const auto& k : par.getKeys<double>()) out.putParameter(k, *par.get<std::vector<double>>(k));
  for (const auto& k : par.getKeys<std::string>()) out.putParameter(k, *par.get<std::vector<std::string>>(k));
  return out;
}

int main(int argc, char** argv) try {
  std::string first, outName, stats;
  std::vector<std::string> second, cellFiles;
  bool checkRun = false;
  long events = -1, bankEvent = -1, perEvent = 1, secondFirst = 0;
  for (int i = 1; i < argc; ++i) {
    const std::string a = argv[i];
    const bool more = i + 1 < argc;
    if (a == "--bank-event" && more) bankEvent = std::stol(argv[++i]);
    else if (a == "--per-event" && more) perEvent = std::stol(argv[++i]);
    else if (a == "--second-first" && more) secondFirst = std::stol(argv[++i]);
    else if (a == "--events" && more) events = std::stol(argv[++i]);
    else if (a == "--check-run") checkRun = true;
    else if (a == "--cells" && more) cellFiles.push_back(argv[++i]);
    else if (a == "--stats" && more) stats = argv[++i];
    else if (a.rfind("--", 0) == 0) throw std::runtime_error("unexpected argument " + a);
    else if (first.empty()) first = a;
    else if (outName.empty()) outName = a;
    else second.push_back(a);
  }
  if (second.empty() || bankEvent < 0 || perEvent < 1)
    throw std::runtime_error("usage: merge_passes <first.root> <out.root> --bank-event B [--per-event K] [--second-first F] [--stats FILE] [--cells <cells.bin>]... <second.root>[@offset]...");

  // Where each Geant4 event of the second pass is: event number to file and entry.
  std::vector<std::unique_ptr<podio::ROOTReader>> readers;
  std::map<long, std::pair<std::size_t, unsigned>> where;
  for (const auto& arg : second) {
    // <file>@<offset>: the events of this file count from <offset> (several second-pass processes in one merge)
    const auto at = arg.rfind('@');
    const bool hasOffset = at != std::string::npos && at + 1 < arg.size() && arg.find_first_not_of("0123456789", at + 1) == std::string::npos;
    const long offset = hasOffset ? std::stol(arg.substr(at + 1)) : 0;
    readers.push_back(std::make_unique<podio::ROOTReader>());
    readers.back()->openFile(hasOffset ? arg.substr(0, at) : arg);
    const unsigned entries = readers.back()->getEntries("events");
    for (unsigned i = 0; i < entries; ++i) {
      const podio::Frame f(readers.back()->readEntry("events", i, {"EventHeader"}));
      if (!where.emplace(offset + eventNumber(f), std::make_pair(readers.size() - 1, i)).second)
        throw std::runtime_error("second pass holds an event twice");
    }
  }

  std::unordered_map<long, CellRange> cells;
  for (const auto& name : cellFiles) readCells(name, cells);

  std::unique_ptr<Batch> batch;  // the last one read
  std::pair<std::size_t, unsigned> batchAt;
  podio::ROOTReader reader;
  reader.openFile(first);
  podio::ROOTWriter writer(outName);
  for (const auto& cat : reader.getAvailableCategories()) {
    const std::string c(cat);
    const auto entries = reader.getEntries(c);
    for (unsigned i = 0; i < entries; ++i) {
      if (c == "events" && events >= 0 && long(i) >= events) break;
      const podio::Frame f(reader.readEntry(c, i));
      if (c != "events") { writer.writeFrame(f, c); continue; }
      const long k = bankEvent + eventNumber(f) - secondFirst;
      const auto it = k < 0 ? where.end() : where.find(k / perEvent);
      if (it == where.end()) throw std::runtime_error("no second pass for bank event " + std::to_string(k + secondFirst));
      if (!batch || batchAt != it->second) {
        batch.reset();
        batch = std::make_unique<Batch>(podio::Frame(readers[it->second.first]->readEntry("events", it->second.second)), perEvent,
                                        !cellFiles.empty(), checkRun);
        batchAt = it->second;
      }
      const auto found = cells.find(k + secondFirst);
      if (!cellFiles.empty() && found == cells.end()) throw std::runtime_error("no cells for bank event " + std::to_string(k + secondFirst));
      writer.writeFrame(merge(f, *batch, int(k % perEvent), cellFiles.empty() ? nullptr : &found->second), c);
      ++n["events"];
    }
  }
  writer.finish();
  if (n["events"] == 0) throw std::runtime_error("no events in " + first);
  std::string json = "{\"events\": " + std::to_string(long(n["events"]));
  for (const char* k : {"tracker_hits_first", "tracker_hits_second", "cells_first", "cells_shared", "cells_new", "contributions_second", "cell_records",
                        "energy_first_gev", "energy_second_gev"})
    json += ", \"" + std::string(k) + "\": " + std::to_string(n[k]);
  json += "}";
  std::cout << "G5_MERGE " << json << std::endl;
  if (!stats.empty()) {
    FILE* f = std::fopen(stats.c_str(), "w");
    if (!f) throw std::runtime_error("cannot write " + stats);
    std::fprintf(f, "%s\n", json.c_str());
    if (std::fclose(f) != 0) throw std::runtime_error("cannot write " + stats);
  }
  return 0;
} catch (const std::exception& e) {
  std::cerr << "merge_passes: " << e.what() << std::endl;
  return 1;
}
