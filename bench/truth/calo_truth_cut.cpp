// Offline cut of the Geant4 truth record at the calorimeter entry (decision 0009, first step).
//
//   calo_truth_cut <in edm4hep.root> <out edm4hep.root> [--json stats.json] [--keep-tracker-hits] [--em-only]
//
// A particle is dropped from MCParticles when it is born inside one of the four calorimeter regions of the
// Open Data Detector (ECal barrel and endcaps, HCal barrel and endcaps), or when any ancestor was dropped.
// Every hit and calorimeter contribution of a dropped particle is linked to its nearest kept ancestor: the
// particle that entered the calorimeter, or for back-scattered particles the last kept particle above them.
// With --keep-tracker-hits a particle that made a hit in one of the six inner tracker readouts is kept wherever
// it was born, with its nearest kept ancestor as parent. This follows the rule of DD4hep's
// Geant4TCUserParticleHandler, which keeps back-scattered particles that made a tracker hit (that handler also
// asks that the particle ends in the tracking volume, which this tool does not).
// With --em-only a particle born in a calorimeter is dropped only if it is an electron, positron or photon, or if a
// parent of it is one. This is what the two passes of docs/benchmarks/gpu_two_pass.md lose.
// Everything else is copied: the other fields of every hit, the hit order, the event header, the frame
// parameters and the other categories of the file.
//
// The regions are the envelopes of OpenDataDetectorEnvelopes.xml (ODD v4) as cylinders. The barrels are
// 16-sided polygons; a point counts as inside when rmin <= r <= rmax / cos(pi/16), so points in the corners
// just outside a face can count as inside. The cut is a model of a truth handler for this study, not
// production code.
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
#include <fstream>
#include <map>
#include <string>
#include <vector>

namespace {
struct Region {
  const char* name;
  double rmin, rmax, zmin, zmax;  // mm; z is |z|
};
const double kPoly = 1.0 / std::cos(M_PI / 16.0);
const Region kRegions[] = {
    {"ECalBarrel", 1250.0, 1500.0 * kPoly, 0.0, 3050.0},
    {"ECalEndcap", 315.0, 1500.0 * kPoly, 3200.0, 3450.0},
    {"HCalBarrel", 1600.0, 3436.0 * kPoly, 0.0, 3450.0},
    {"HCalEndcap", 355.0, 3436.0 * kPoly, 3600.0, 5436.0},
};

int region(const edm4hep::Vector3d& v) {
  const double r = std::hypot(v.x, v.y), z = std::fabs(v.z);
  for (int i = 0; i < 4; ++i)
    if (r >= kRegions[i].rmin && r <= kRegions[i].rmax && z >= kRegions[i].zmin && z <= kRegions[i].zmax) return i;
  return -1;
}

template <typename T>
void copyParams(const podio::GenericParameters& in, podio::Frame& out) {
  for (const auto& k : in.getKeys<T>()) {
    auto v = in.get<std::vector<T>>(k);
    if (v) out.putParameter(k, *v);
  }
}

struct Stats {
  long events = 0, particles_in = 0, particles_out = 0, born_in_calo = 0, kept_for_tracker_hit = 0;
  long born_by_region[4] = {0, 0, 0, 0};
  std::map<std::string, long> links, relinked;
};
}  // namespace

int main(int argc, char** argv) {
  if (argc < 3) {
    std::fprintf(stderr, "usage: calo_truth_cut <in> <out> [--json stats.json]\n");
    return 2;
  }
  const std::string in = argv[1], out = argv[2];
  std::string json;
  bool keepTracker = false, emOnly = false;
  for (int i = 3; i < argc; ++i) {
    const std::string a = argv[i];
    if (a == "--json" && i + 1 < argc) json = argv[++i];
    else if (a == "--keep-tracker-hits") keepTracker = true;
    else if (a == "--em-only") emOnly = true;
    else {
      std::fprintf(stderr, "unknown argument %s\n", a.c_str());
      return 2;
    }
  }
  const std::vector<std::string> innerTracker = {"PixelBarrelReadout", "PixelEndcapReadout", "ShortStripBarrelReadout",
                                                 "ShortStripEndcapReadout", "LongStripBarrelReadout",
                                                 "LongStripEndcapReadout"};
  podio::ROOTReader reader;
  reader.openFile(in);
  podio::ROOTWriter writer(out);
  Stats st;

  const unsigned n = reader.getEntries("events");
  for (unsigned e = 0; e < n; ++e) {
    podio::Frame f(reader.readEntry("events", e));
    const auto& mc = f.get<edm4hep::MCParticleCollection>("MCParticles");
    const size_t np = mc.size();
    // keep[i]: kept; target[i]: index (old) of the particle that takes the links of i.
    std::vector<char> keep(np, 1);
    std::vector<int> target(np);
    std::vector<char> trackerHit(np, 0);
    if (keepTracker)
      for (const auto& name : innerTracker)
        for (const auto& h : f.get<edm4hep::SimTrackerHitCollection>(name))
          if (h.getParticle().isAvailable()) trackerHit[h.getParticle().getObjectID().index] = 1;
    // Parents come before daughters in the DD4hep record; a second pass makes sure of it anyway.
    for (int pass = 0; pass < 2; ++pass) {
      for (size_t i = 0; i < np; ++i) {
        const auto p = mc[i];
        bool k = true;
        if (p.getGeneratorStatus() == 0) {  // made by Geant4
          if (region(p.getVertex()) >= 0) {
            const auto em = [](int pdg) { return pdg == 11 || pdg == -11 || pdg == 22; };
            bool drop = !emOnly || em(p.getPDG());
            for (const auto& par : p.getParents()) drop = drop || em(par.getPDG());
            if (drop) k = false;
          }
          for (const auto& par : p.getParents())
            if (!keep[par.getObjectID().index]) k = false;
          if (!k && trackerHit[i]) {
            k = true;
            if (pass == 1) ++st.kept_for_tracker_hit;
          }
        }
        keep[i] = k;
      }
    }
    for (size_t i = 0; i < np; ++i) {
      int t = (int)i;
      while (!keep[t]) {
        const auto pars = mc[t].getParents();
        if (pars.size() == 0) break;
        t = pars[0].getObjectID().index;
      }
      target[i] = t;
      if (!keep[i] && mc[i].getGeneratorStatus() == 0) {
        int r = region(mc[i].getVertex());
        if (r >= 0) {
          ++st.born_in_calo;
          ++st.born_by_region[r];
        }
      }
    }
    std::vector<int> newIndex(np, -1);
    edm4hep::MCParticleCollection nmc;
    for (size_t i = 0; i < np; ++i)
      if (keep[i]) {
        newIndex[i] = (int)nmc.size();
        nmc.push_back(mc[i].clone(false));
      }
    for (size_t i = 0; i < np; ++i) {
      if (!keep[i]) continue;
      auto m = nmc[newIndex[i]];
      for (const auto& par : mc[i].getParents()) {
        int j = par.getObjectID().index;
        if (keep[j]) {
          m.addToParents(nmc[newIndex[j]]);
        } else if (keep[target[j]]) {  // a kept back-scattered particle: hang it on the kept ancestor
          m.addToParents(nmc[newIndex[target[j]]]);
          nmc[newIndex[target[j]]].addToDaughters(m);
        }
      }
      for (const auto& d : mc[i].getDaughters()) {
        int j = d.getObjectID().index;
        if (keep[j]) m.addToDaughters(nmc[newIndex[j]]);
      }
    }
    st.particles_in += np;
    st.particles_out += nmc.size();
    auto link = [&](const edm4hep::MCParticle& p, const std::string& coll) -> edm4hep::MCParticle {
      if (!p.isAvailable()) return edm4hep::MCParticle::makeEmpty();
      int i = p.getObjectID().index;
      ++st.links[coll];
      if (target[i] != i) ++st.relinked[coll];
      int j = newIndex[target[i]];
      return j >= 0 ? edm4hep::MCParticle(nmc[j]) : edm4hep::MCParticle::makeEmpty();
    };

    podio::Frame nf;
    copyParams<int>(f.getParameters(), nf);
    copyParams<float>(f.getParameters(), nf);
    copyParams<double>(f.getParameters(), nf);
    copyParams<std::string>(f.getParameters(), nf);
    std::vector<std::string> names = f.getAvailableCollections();
    // Contributions first: the calorimeter hits point to them.
    std::map<std::string, const edm4hep::CaloHitContributionCollection*> contribs;
    for (const auto& name : names) {
      const auto* base = f.get(name);
      if (base->getValueTypeName() != "edm4hep::CaloHitContribution") continue;
      const auto& c = f.get<edm4hep::CaloHitContributionCollection>(name);
      edm4hep::CaloHitContributionCollection nc;
      for (const auto& x : c) {
        auto y = x.clone(false);
        y.setParticle(link(x.getParticle(), name));
        nc.push_back(y);
      }
      contribs[name] = &nf.put(std::move(nc), name);
    }
    for (const auto& name : names) {
      const auto* base = f.get(name);
      const std::string t(base->getValueTypeName());
      if (t == "edm4hep::CaloHitContribution") continue;
      if (name == "MCParticles") {
        continue;
      } else if (t == "edm4hep::SimTrackerHit") {
        const auto& c = f.get<edm4hep::SimTrackerHitCollection>(name);
        edm4hep::SimTrackerHitCollection nc;
        for (const auto& x : c) {
          auto y = x.clone(false);
          y.setParticle(link(x.getParticle(), name));
          nc.push_back(y);
        }
        nf.put(std::move(nc), name);
      } else if (t == "edm4hep::SimCalorimeterHit") {
        const auto& c = f.get<edm4hep::SimCalorimeterHitCollection>(name);
        auto it = contribs.find(name + "Contributions");
        edm4hep::SimCalorimeterHitCollection nc;
        for (const auto& x : c) {
          auto y = x.clone(false);
          for (const auto& con : x.getContributions()) {
            if (it == contribs.end()) {
              std::fprintf(stderr, "no contribution collection for %s\n", name.c_str());
              return 1;
            }
            y.addToContributions((*it->second)[con.getObjectID().index]);
          }
          nc.push_back(y);
        }
        nf.put(std::move(nc), name);
      } else if (t == "edm4hep::EventHeader") {
        const auto& c = f.get<edm4hep::EventHeaderCollection>(name);
        edm4hep::EventHeaderCollection nc;
        for (const auto& x : c) nc.push_back(x.clone());
        nf.put(std::move(nc), name);
      } else {
        std::fprintf(stderr, "collection %s of type %s is not handled\n", name.c_str(), t.c_str());
        return 1;
      }
    }
    nf.put(std::move(nmc), "MCParticles");
    writer.writeFrame(nf, "events");
    ++st.events;
  }
  for (const auto& cat : reader.getAvailableCategories()) {
    if (std::string(cat) == "events") continue;
    for (unsigned e = 0; e < reader.getEntries(std::string(cat)); ++e)
      writer.writeFrame(podio::Frame(reader.readEntry(std::string(cat), e)), std::string(cat));
  }
  writer.finish();

  std::printf("%s: events %ld, particles %ld -> %ld, born in a calorimeter region %ld\n", out.c_str(), st.events,
              st.particles_in, st.particles_out, st.born_in_calo);
  if (!json.empty()) {
    std::ofstream o(json);
    o << "{\"input\": \"" << in << "\", \"events\": " << st.events << ", \"particles_in\": " << st.particles_in
      << ", \"particles_out\": " << st.particles_out << ", \"born_in_calo\": " << st.born_in_calo
      << ", \"kept_for_tracker_hit\": " << st.kept_for_tracker_hit << ", \"born_by_region\": {";
    for (int i = 0; i < 4; ++i) o << (i ? ", " : "") << "\"" << kRegions[i].name << "\": " << st.born_by_region[i];
    o << "}, \"links\": {";
    bool first = true;
    for (const auto& kv : st.links) {
      o << (first ? "" : ", ") << "\"" << kv.first << "\": [" << kv.second << ", " << st.relinked[kv.first] << "]";
      first = false;
    }
    o << "}}\n";
  }
  return 0;
}
