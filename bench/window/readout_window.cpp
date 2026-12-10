// The readout window of decision 0010, applied to a Geant4 output file before any later stage.
//
//   readout_window <in.root> <out.root> [--window NS | --no-window] [--event-order] [--keep-rule] [--trace] [--stats out.json]
//   An output name of "none" writes no file: counters and trace only.
//   The statistics file holds the counters, and the number of particles kept in every event in file order.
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
// That is the rule of decision 0010 and the default: hits at most at the window, particles born at most at the window.
//
// --keep-rule (not part of decision 0010): the record also holds particles born inside the window that DD4hep kept
// only because of a hit past it. With this option the keep rule of the simulation (Geant4FullTruthParticleHandler) is
// applied again, with the hits inside the window. A particle made in the simulation stays if
//   it made a tracker or muon hit itself (not one marked as produced by a secondary), or
//   it was born in the tracker volume, and it has a calorimeter contribution or more than 100 MeV, or
//   it was born outside, and it has a calorimeter contribution and more than 100 MeV.
// Generator particles inside the window always stay. The file does not say whether a contribution is the particle's
// own or that of a secondary that is not on the record, so a few particles stay that the simulation would not keep.
//
// Links: a kept particle whose parents were all removed is linked to the nearest kept ancestors instead, as DD4hep
// does it for particles it does not keep, and a kept hit or contribution of a removed particle is given to the
// nearest kept ancestor, counted in generations; of several at the same distance, the first in the record. Retarded
// time does not decrease from parent to child. A hit inside the window can still belong to a particle born past it,
// because a contribution is placed at its cell and not at its step: such hits are counted (hits_of_late_particles)
// and printed with --trace. A kept hit with no kept ancestor is an error.
// --event-order: the events are written in the order of their event numbers, which must be 0 to N - 1. ddsim numbers
// an event by its position in the generator file and writes the events in the order in which the threads finish. The
// tracking stage seeds its random numbers with the position in this file, so without the option the same Geant4 events
// get other random numbers downstream in every attempt. If a number is stored twice (one-thread runs), the first copy
// is kept and the others are counted (events_repeated); the copies are not compared here (bench/gate/bitwise.py does).
// A missing number at the end of the range is not seen: the caller knows the expected number of events.
// Nothing inside an event changes.
// --no-window: no cut at all; every event is copied as it is. Only useful with --event-order.
//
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
#include <memory>
#include <numeric>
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
  std::map<std::string, long> n;                        // counts for the statistics file
  bool g_trace = false;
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
  // The nearest kept ancestor by generation; of several at the same distance the one with the lowest index. -1: none.
  auto nearestKept = [&](int i) {
    std::set<int> level{i}, seen;
    while (!level.empty()) {
      int best = -1;
      for (int k : level) if (to[k] >= 0 && (best < 0 || to[k] < best)) best = to[k];
      if (best >= 0) return best;
      std::set<int> next;
      seen.insert(level.begin(), level.end());
      for (int k : level)
        for (const auto& q : mcIn[k].getParents())
          if (const int j = q.getObjectID().index; !seen.count(j)) next.insert(j);
      level.swap(next);
    }
    return -1;
  };
  auto owner = [&](const edm4hep::MCParticle& q) {
    if (!q.isAvailable()) throw std::runtime_error("a hit without a particle");
    const int i = q.getObjectID().index;
    if (to[i] >= 0) return mcOut[to[i]];
    ++n["hits_relinked"];
    if (late[i]) ++n["hits_of_late_particles"];
    const int k = nearestKept(i);
    if (k < 0) throw std::runtime_error("a kept hit has no kept ancestor");
    // For the record of a review finding: an earlier version took the lowest index over all paths.
    const auto up = keptAncestors(i);
    if (up.size() > 1) ++n["hits_with_several_ancestors"];
    if (*up.begin() != k) ++n["hits_owner_changed"];
    return mcOut[k];
  };

  auto trace = [&](const std::string& c, const edm4hep::MCParticle& p, double t, const auto& x, double e) {
    const auto& v = p.getVertex();
    const double rx = std::sqrt(double(x.x) * x.x + double(x.y) * x.y + double(x.z) * x.z), rv = std::sqrt(v.x * v.x + v.y * v.y + v.z * v.z);
    std::printf("G5_TRACE %s pdg=%d birth_tau_ns=%.6f birth_r_mm=%.3f hit_tau_ns=%.6f hit_r_mm=%.3f hit_t_ns=%.6f birth_t_ns=%.6f e_gev=%.4g\n", c.c_str(), p.getPDG(),
                retarded(p.getTime(), v), rv, retarded(t, x), rx, t, double(p.getTime()), e);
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
        if (g_trace && late[h.getParticle().getObjectID().index]) trace(name, h.getParticle(), h.getTime(), h.getPosition(), h.getEDep());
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
          if (g_trace && late[c.getParticle().getObjectID().index]) trace(name, c.getParticle(), c.getTime(), h.getPosition(), c.getEnergy());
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

// The entries of the events in the order of the event numbers, each number once. The numbers must be 0 to N - 1.
std::vector<unsigned> eventOrder(const std::string& file, unsigned entries) {
  podio::ROOTReader reader;
  reader.openFile(file);
  std::map<long, unsigned> first;
  for (unsigned i = 0; i < entries; ++i) {
    const podio::Frame f(reader.readEntry("events", i, {"EventHeader"}));
    const auto& header = f.get<edm4hep::EventHeaderCollection>("EventHeader");
    if (!header.isValid() || header.size() != 1) throw std::runtime_error("--event-order needs one EventHeader per event");
    if (!first.emplace(long(header[0].getEventNumber()), i).second) ++n["events_repeated"];
  }
  std::vector<unsigned> order;
  for (const auto& [number, entry] : first) {
    if (number != long(order.size())) throw std::runtime_error("--event-order: the event numbers are not 0 to N - 1, next is " + std::to_string(number) + " after " + std::to_string(order.size()) + " events");
    if (entry != order.size()) ++n["events_moved"];
    order.push_back(entry);
  }
  return order;
}

int main(int argc, char** argv) try {
  std::string in, out, stats;
  double window = 25.0;
  bool keepRule = false, sorted = false, cut = true, windowGiven = false;
  for (int i = 1; i < argc; ++i) {
    const std::string a = argv[i];
    if (a == "--window" && i + 1 < argc) { window = std::stod(argv[++i]); windowGiven = true; }
    else if (a == "--stats" && i + 1 < argc) stats = argv[++i];
    else if (a == "--keep-rule") keepRule = true;
    else if (a == "--event-order") sorted = true;
    else if (a == "--no-window") cut = false;
    else if (a == "--trace") g_trace = true;
    else if (in.empty()) in = a;
    else if (out.empty()) out = a;
    else throw std::runtime_error("unexpected argument " + a);
  }
  if (out.empty() || in == out) throw std::runtime_error("usage: readout_window <in.root> <out.root> [--window NS | --no-window] [--event-order] [--keep-rule] [--trace] [--stats FILE]");
  if (!cut && (keepRule || g_trace || windowGiven)) throw std::runtime_error("--no-window goes with none of --window, --keep-rule and --trace");
  if (!(window > 0)) throw std::runtime_error("the window must be positive");
  std::vector<long> perEvent;  // particles kept, in the order of the file
  podio::ROOTReader reader;
  reader.openFile(in);
  std::unique_ptr<podio::ROOTWriter> writer;
  if (out != "none") writer = std::make_unique<podio::ROOTWriter>(out);
  for (const auto& cat : reader.getAvailableCategories()) {
    const std::string c(cat);
    const auto entries = reader.getEntries(c);
    std::vector<unsigned> order(entries);
    std::iota(order.begin(), order.end(), 0u);
    if (c == "events" && sorted) order = eventOrder(in, unsigned(entries));
    for (unsigned i : order) {
      podio::Frame f(reader.readEntry(c, i));
      if (c == "events") {
        const podio::Frame g = cut ? apply(f, window, keepRule) : std::move(f);
        if (writer) writer->writeFrame(g, c);
        ++n["events"];
        perEvent.push_back(long(g.get<edm4hep::MCParticleCollection>("MCParticles").size()));
      } else if (writer) writer->writeFrame(f, c);
    }
  }
  if (writer) writer->finish();
  if (n["events"] == 0) throw std::runtime_error("no events in " + in);
  std::string json = "{\"window_ns\": " + (cut ? std::to_string(window) : std::string("null")) + ", \"event_order\": " + (sorted ? "true" : "false") + ", \"keep_rule\": " + (keepRule ? "true" : "false");
  for (const char* k : {"events", "events_moved", "events_repeated", "particles_in", "particles_out", "particles_late", "particles_unsupported", "particles_reattached", "tracker_hits_in", "tracker_hits_out",
                        "cells_in", "cells_out", "contributions_in", "contributions_out", "hits_relinked", "hits_of_late_particles",
                        "hits_with_several_ancestors", "hits_owner_changed"})
    json += ", \"" + std::string(k) + "\": " + std::to_string(n[k]);
  json += "}";
  std::string list;
  for (long k : perEvent) list += (list.empty() ? "" : ", ") + std::to_string(k);
  const std::string full = json.substr(0, json.size() - 1) + ", \"particles_per_event\": [" + list + "]}";
  std::cout << "G5_READOUT_WINDOW " << json << std::endl;
  if (!stats.empty()) {
    FILE* f = std::fopen(stats.c_str(), "w");
    if (!f) throw std::runtime_error("cannot write " + stats);
    std::fprintf(f, "%s\n", full.c_str());
    if (std::fclose(f) != 0) throw std::runtime_error("cannot write " + stats);
  }
  return 0;
} catch (const std::exception& e) {
  std::cerr << "readout_window: " << e.what() << std::endl;
  return 1;
}
