// The readout window of decision 0010, applied to a Geant4 output file before any later stage.
//
//   readout_window <in.root> <out.root> [--window NS] [--birth-only] [--stats out.json]
//
// Retarded time of a point: t - |x| / c, with x from the detector origin and c = 299.792458 mm/ns. An item
// belongs to the dataset when its retarded time is at most the window (25 ns):
//   tracker and muon hit (SimTrackerHit)     the stored time and position. DD4hep stores the energy-weighted means
//                                            over the steps of one track in one sensor.
//   calorimeter contribution                 the stored time (end of the step) and the position of its cell: the
//                                            file holds no step position. A cell keeps the contributions inside
//                                            the window, its energy is their sum, and a cell with none is removed.
//   truth particle (MCParticle)              its birth: stored time and vertex.
//
// The record also holds particles born inside the window that DD4hep kept only because of a hit past it. The keep
// rule of the simulation (Geant4FullTruthParticleHandler) is therefore applied again, with the hits inside the
// window. A particle made in the simulation stays if
//   it made a tracker or muon hit itself (not one marked as produced by a secondary), or
//   it was born in the tracker volume, and it has a calorimeter contribution or more than 100 MeV, or
//   it was born outside, and it has a calorimeter contribution and more than 100 MeV.
// Generator particles inside the window always stay. The file does not say whether a contribution is the particle's
// own or that of a secondary that is not on the record, so a few particles stay that the simulation would not keep.
// --birth-only switches this second rule off.
//
// Links: a kept particle whose parents were all removed is linked to the nearest kept ancestors instead, as DD4hep
// does it for particles it does not keep, and a kept hit or contribution of a removed particle is given to the
// nearest kept ancestor. Retarded time does not decrease from parent to child, so a hit inside the window cannot
// belong to a particle born past it, beyond rounding; such hits are counted (hits_of_late_particles). A kept hit
// with no kept ancestor is an error.
// The order of the kept items is unchanged. All other collections, parameters and file categories are copied.
// The end point and end momentum of a particle are those of the input: with a time limit in Geant4 they are the
// point where the track was stopped.
#include <edm4hep/CaloHitContributionCollection.h>
#include <edm4hep/EventHeaderCollection.h>
#include <edm4hep/MCParticleCollection.h>
#include <edm4hep/SimCalorimeterHitCollection.h>
#include <edm4hep/SimTrackerHitCollection.h>
#include <podio/Frame.h>
#include <podio/ROOTReader.h>
#include <podio/ROOTWriter.h>

#include <cmath>
#include <cstdio>
#include <iostream>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
  constexpr double kC = 299.792458;  // mm/ns
  template <typename P> double retarded(double t, const P& x) {
    return t - std::sqrt(double(x.x) * x.x + double(x.y) * x.y + double(x.z) * x.z) / kC;
  }
  constexpr double kTrackerR = 1080, kTrackerZ = 3030;  // mm, tracker_region_rmax and _zmax of the geometry in the image
  constexpr double kMinEkin = 0.1;                      // GeV, part.minimalKineticEnergy of stack/ddsim_golden.py
  std::map<std::string, long> n;  // counts for the statistics file
}

podio::Frame apply(const podio::Frame& in, double window, bool keepRule) {
  podio::Frame out;
  const auto& mcIn = in.get<edm4hep::MCParticleCollection>("MCParticles");
  if (!mcIn.isValid()) throw std::runtime_error("no MCParticles collection");
  edm4hep::MCParticleCollection mcOut;
  std::vector<int> to(mcIn.size(), -1);  // index in the output, -1 if removed
  std::vector<char> ownTracker(mcIn.size(), 0), calo(mcIn.size(), 0), late(mcIn.size(), 0);
  for (const auto& name : in.getAvailableCollections()) {
    const podio::CollectionBase* base = in.get(name);
    if (const auto* hits = dynamic_cast<const edm4hep::SimTrackerHitCollection*>(base)) {
      for (const auto& h : *hits)
        if (!h.isProducedBySecondary() && retarded(h.getTime(), h.getPosition()) <= window && h.getParticle().isAvailable())
          ownTracker[h.getParticle().getObjectID().index] = 1;
    } else if (const auto* cells = dynamic_cast<const edm4hep::SimCalorimeterHitCollection*>(base)) {
      for (const auto& h : *cells)
        for (const auto& c : h.getContributions())
          if (retarded(c.getTime(), h.getPosition()) <= window && c.getParticle().isAvailable())
            calo[c.getParticle().getObjectID().index] = 1;
    }
  }
  auto supported = [&](const edm4hep::MCParticle& p, std::size_t i) {
    if (!p.isCreatedInSimulation() || ownTracker[i]) return true;
    const auto& v = p.getVertex();
    const auto& q = p.getMomentum();
    const double m = p.getMass(), q2 = double(q.x) * q.x + double(q.y) * q.y + double(q.z) * q.z;
    const bool fast = std::sqrt(q2 + m * m) - m > kMinEkin;
    const bool inside = std::hypot(v.x, v.y) <= kTrackerR && std::abs(v.z) <= kTrackerZ;
    return inside ? (calo[i] || fast) : (calo[i] && fast);
  };
  for (std::size_t i = 0; i < mcIn.size(); ++i) {
    const auto p = mcIn[i];
    ++n["particles_in"];
    if (retarded(p.getTime(), p.getVertex()) > window) { late[i] = 1; ++n["particles_late"]; continue; }
    if (keepRule && !supported(p, i)) { ++n["particles_unsupported"]; continue; }
    to[i] = int(mcOut.size());
    mcOut.push_back(p.clone(false));
    ++n["particles_out"];
  }
  // The kept ancestors nearest to a particle, itself included if it is kept.
  auto keptAncestors = [&](int i) {
    std::set<int> found, seen;
    std::vector<int> todo{i};
    while (!todo.empty()) {
      const int k = todo.back();
      todo.pop_back();
      if (!seen.insert(k).second) continue;
      if (to[k] >= 0) { found.insert(to[k]); continue; }
      for (const auto& q : mcIn[k].getParents()) todo.push_back(q.getObjectID().index);
    }
    return found;
  };
  for (std::size_t i = 0; i < mcIn.size(); ++i) {
    if (to[i] < 0) continue;
    auto p = mcOut[to[i]];
    bool lost = false;
    std::set<int> direct;
    for (const auto& q : mcIn[i].getParents()) {
      const int k = to[q.getObjectID().index];
      if (k < 0) lost = true;
      else if (direct.insert(k).second) p.addToParents(mcOut[k]);
    }
    for (const auto& q : mcIn[i].getDaughters()) {
      const int k = to[q.getObjectID().index];
      if (k >= 0) p.addToDaughters(mcOut[k]);
    }
    if (lost && direct.empty()) {
      ++n["particles_reattached"];
      std::set<int> up;
      for (const auto& q : mcIn[i].getParents())
        for (int k : keptAncestors(q.getObjectID().index)) up.insert(k);
      for (int k : up) { p.addToParents(mcOut[k]); mcOut[k].addToDaughters(p); }
    }
  }
  auto owner = [&](const edm4hep::MCParticle& q) {
    if (!q.isAvailable()) throw std::runtime_error("a hit without a particle");
    const int i = q.getObjectID().index;
    if (to[i] >= 0) return mcOut[to[i]];
    ++n["hits_relinked"];
    if (late[i]) ++n["hits_of_late_particles"];
    const auto up = keptAncestors(i);
    if (up.empty()) throw std::runtime_error("a kept hit has no kept ancestor");
    return mcOut[*up.begin()];
  };

  for (const auto& name : in.getAvailableCollections()) {
    if (name == "MCParticles") continue;
    const podio::CollectionBase* base = in.get(name);
    if (const auto* hits = dynamic_cast<const edm4hep::SimTrackerHitCollection*>(base)) {
      edm4hep::SimTrackerHitCollection keep;
      for (const auto& h : *hits) {
        ++n["tracker_hits_in"];
        if (retarded(h.getTime(), h.getPosition()) > window) continue;
        ++n["tracker_hits_out"];
        auto k = h.clone(false);
        k.setParticle(owner(h.getParticle()));
        keep.push_back(k);
      }
      out.put(std::move(keep), name);
    } else if (const auto* cells = dynamic_cast<const edm4hep::SimCalorimeterHitCollection*>(base)) {
      edm4hep::SimCalorimeterHitCollection keep;
      edm4hep::CaloHitContributionCollection parts;
      for (const auto& h : *cells) {
        ++n["cells_in"];
        std::vector<edm4hep::MutableCaloHitContribution> in_window;
        double sum = 0;
        for (const auto& c : h.getContributions()) {
          ++n["contributions_in"];
          if (retarded(c.getTime(), h.getPosition()) > window) continue;
          ++n["contributions_out"];
          auto k = c.clone(false);
          k.setParticle(owner(c.getParticle()));
          sum += c.getEnergy();
          in_window.push_back(k);
        }
        if (in_window.empty()) continue;
        ++n["cells_out"];
        auto k = h.clone(false);
        k.setEnergy(float(sum));  // for every cell, so that two files with the same contributions give the same cells
        for (auto& c : in_window) { parts.push_back(c); k.addToContributions(c); }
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
  out.put(std::move(mcOut), "MCParticles");
  const auto& par = in.getParameters();
  for (const auto& k : par.getKeys<int>()) out.putParameter(k, *par.get<std::vector<int>>(k));
  for (const auto& k : par.getKeys<float>()) out.putParameter(k, *par.get<std::vector<float>>(k));
  for (const auto& k : par.getKeys<double>()) out.putParameter(k, *par.get<std::vector<double>>(k));
  for (const auto& k : par.getKeys<std::string>()) out.putParameter(k, *par.get<std::vector<std::string>>(k));
  return out;
}

int main(int argc, char** argv) try {
  std::string in, out, stats;
  double window = 25.0;
  bool keepRule = true;
  for (int i = 1; i < argc; ++i) {
    const std::string a = argv[i];
    if (a == "--window" && i + 1 < argc) window = std::stod(argv[++i]);
    else if (a == "--stats" && i + 1 < argc) stats = argv[++i];
    else if (a == "--birth-only") keepRule = false;
    else if (in.empty()) in = a;
    else if (out.empty()) out = a;
    else throw std::runtime_error("unexpected argument " + a);
  }
  if (out.empty() || in == out) throw std::runtime_error("usage: readout_window <in.root> <out.root> [--window NS] [--birth-only] [--stats FILE]");
  if (!(window > 0)) throw std::runtime_error("the window must be positive");
  podio::ROOTReader reader;
  reader.openFile(in);
  podio::ROOTWriter writer(out);
  for (const auto& cat : reader.getAvailableCategories()) {
    const std::string c(cat);
    const auto entries = reader.getEntries(c);
    for (unsigned i = 0; i < entries; ++i) {
      const podio::Frame f(reader.readEntry(c, i));
      if (c == "events") { writer.writeFrame(apply(f, window, keepRule), c); ++n["events"]; }
      else writer.writeFrame(f, c);
    }
  }
  writer.finish();
  if (n["events"] == 0) throw std::runtime_error("no events in " + in);
  std::string json = "{\"window_ns\": " + std::to_string(window) + ", \"keep_rule\": " + (keepRule ? "true" : "false");
  for (const char* k : {"events", "particles_in", "particles_out", "particles_late", "particles_unsupported", "particles_reattached", "tracker_hits_in", "tracker_hits_out",
                        "cells_in", "cells_out", "contributions_in", "contributions_out", "hits_relinked", "hits_of_late_particles"})
    json += ", \"" + std::string(k) + "\": " + std::to_string(n[k]);
  json += "}";
  std::cout << "G5_READOUT_WINDOW " << json << std::endl;
  if (!stats.empty()) {
    FILE* f = std::fopen(stats.c_str(), "w");
    if (!f) throw std::runtime_error("cannot write " + stats);
    std::fprintf(f, "%s\n", json.c_str());
    if (std::fclose(f) != 0) throw std::runtime_error("cannot write " + stats);
  }
  return 0;
} catch (const std::exception& e) {
  std::cerr << "readout_window: " << e.what() << std::endl;
  return 1;
}
