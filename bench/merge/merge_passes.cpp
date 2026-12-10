// One Geant4 output file from the two passes of docs/benchmarks/gpu_two_pass.md.
//
//   merge_passes <first.root> <out.root> --bank-event B [--per-event K] [--second-first F] [--stats out.json] <second.root>[@offset]...
//
// <first.root>    output of the first pass, made with --em-stop calo --em-bank.
// <second.root>   output of the second pass on the sorted bank, made with --em-owner-truth.
// B               bank event of event 0 of <first.root>: worker index times events per worker (sort_bank.py).
// K, F            --em-source-per-event and --em-source-first of the second pass. Event n of a second-pass file holds
//                 the bank events F + n K to F + n K + K - 1. All second-pass files of one call share K and F; give
//                 one call per range.
//
// The truth record is that of the first pass, unchanged. Each particle of a second-pass event stands for one owner:
// generator status = 1 + owner + 2^20 * (position of the physics event in the Geant4 event), with the owner an index
// in MCParticles of the first pass. Contributions of the second pass go into the cell of the first pass with the same
// cell ID (energy added, contributions appended) or into a new cell. Tracker and muon hits are appended and marked as
// produced by a secondary. An event of the first pass that no second-pass file holds is an error, as is a hit
// without an owner.
#include <edm4hep/CaloHitContributionCollection.h>
#include <edm4hep/EventHeaderCollection.h>
#include <edm4hep/MCParticleCollection.h>
#include <edm4hep/SimCalorimeterHitCollection.h>
#include <edm4hep/SimTrackerHitCollection.h>
#include <podio/Frame.h>
#include <podio/ROOTReader.h>
#include <podio/ROOTWriter.h>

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

  // Owner of a second-pass particle if it belongs to position pos of the Geant4 event, else -1.
  int owner(const edm4hep::MCParticle& p, int pos, std::size_t particles) {
    if (!p.isAvailable()) throw std::runtime_error("a second-pass hit without a particle");
    const int s = p.getGeneratorStatus() - 1;
    if (s < 0) throw std::runtime_error("a second-pass hit without an owner");
    if (s / kOwners != pos) return -1;
    if (std::size_t(s % kOwners) >= particles) throw std::runtime_error("an owner outside the truth record of the first pass");
    return s % kOwners;
  }
}

podio::Frame merge(const podio::Frame& a, const podio::Frame& b, int pos) {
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
      for (const auto& h : *more) {
        const int o = owner(h.getParticle(), pos, mc.size());
        if (o < 0) continue;
        auto k = h.clone(false);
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
      for (const auto& h : *more) {
        Cell* c = nullptr;
        for (const auto& q : h.getContributions()) {
          const int o = owner(q.getParticle(), pos, mc.size());
          if (o < 0) continue;
          if (!c) {
            const auto [it, fresh] = where.emplace(h.getCellID(), all.size());
            if (fresh) { all.push_back(Cell{h, 0, {}}); ++n["cells_new"]; }
            else ++n["cells_shared"];
            c = &all[it->second];
          }
          auto k = q.clone(false);
          k.setParticle(mc[o]);
          c->parts.push_back(k);
          c->energy += q.getEnergy();
          n["energy_second_gev"] += q.getEnergy();
          ++n["contributions_second"];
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
  std::vector<std::string> second;
  long bankEvent = -1, perEvent = 1, secondFirst = 0;
  for (int i = 1; i < argc; ++i) {
    const std::string a = argv[i];
    const bool more = i + 1 < argc;
    if (a == "--bank-event" && more) bankEvent = std::stol(argv[++i]);
    else if (a == "--per-event" && more) perEvent = std::stol(argv[++i]);
    else if (a == "--second-first" && more) secondFirst = std::stol(argv[++i]);
    else if (a == "--stats" && more) stats = argv[++i];
    else if (a.rfind("--", 0) == 0) throw std::runtime_error("unexpected argument " + a);
    else if (first.empty()) first = a;
    else if (outName.empty()) outName = a;
    else second.push_back(a);
  }
  if (second.empty() || bankEvent < 0 || perEvent < 1)
    throw std::runtime_error("usage: merge_passes <first.root> <out.root> --bank-event B [--per-event K] [--second-first F] [--stats FILE] <second.root>[@offset]...");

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

  podio::ROOTReader reader;
  reader.openFile(first);
  podio::ROOTWriter writer(outName);
  for (const auto& cat : reader.getAvailableCategories()) {
    const std::string c(cat);
    const auto entries = reader.getEntries(c);
    for (unsigned i = 0; i < entries; ++i) {
      const podio::Frame f(reader.readEntry(c, i));
      if (c != "events") { writer.writeFrame(f, c); continue; }
      const long k = bankEvent + eventNumber(f) - secondFirst;
      const auto it = k < 0 ? where.end() : where.find(k / perEvent);
      if (it == where.end()) throw std::runtime_error("no second pass for bank event " + std::to_string(k + secondFirst));
      const podio::Frame g(readers[it->second.first]->readEntry("events", it->second.second));
      writer.writeFrame(merge(f, g, int(k % perEvent)), c);
      ++n["events"];
    }
  }
  writer.finish();
  if (n["events"] == 0) throw std::runtime_error("no events in " + first);
  std::string json = "{\"events\": " + std::to_string(long(n["events"]));
  for (const char* k : {"tracker_hits_first", "tracker_hits_second", "cells_first", "cells_shared", "cells_new", "contributions_second",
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
