// Control for the cells that the second pass sums on the device: does a later stage need the single steps?
//
//   sum_contributions <in.root> <out.root> [--time-order] [--events N]
//
// Every calorimeter cell keeps one contribution per particle on each side of the 10 ns cut of the calorimeter
// digitisation (DDCaloDigi, time minus r / 300 plus 0.1), with the energy sum and the earliest time, as
// merge_passes --cells writes it. The contributions inside the cut come first. Use it on a file that went through readout_window. Cell energies, all other
// collections and the order of the cells are unchanged.
// --time-order: nothing is summed, the contributions of each cell are put in the order of their time. DDCaloDigi
// counts the first stored contribution of a cell whatever its time, so its result depends on the order.
#include <edm4hep/CaloHitContributionCollection.h>
#include <edm4hep/EventHeaderCollection.h>
#include <edm4hep/MCParticleCollection.h>
#include <edm4hep/SimCalorimeterHitCollection.h>
#include <edm4hep/SimTrackerHitCollection.h>
#include <podio/Frame.h>
#include <podio/ROOTReader.h>
#include <podio/ROOTWriter.h>

#include <algorithm>
#include <cmath>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>

podio::Frame apply(const podio::Frame& in, bool timeOrder, long& before, long& after) {
  podio::Frame out;
  const auto& mcIn = in.get<edm4hep::MCParticleCollection>("MCParticles");
  if (!mcIn.isValid()) throw std::runtime_error("no MCParticles collection");
  edm4hep::MCParticleCollection mc;
  for (const auto& p : mcIn) mc.push_back(p.clone(false));
  for (std::size_t i = 0; i < mcIn.size(); ++i) {
    auto p = mc[i];
    for (const auto& q : mcIn[i].getParents()) p.addToParents(mc[q.getObjectID().index]);
    for (const auto& q : mcIn[i].getDaughters()) p.addToDaughters(mc[q.getObjectID().index]);
  }
  for (const auto& name : in.getAvailableCollections()) {
    if (name == "MCParticles") continue;
    const podio::CollectionBase* base = in.get(name);
    if (const auto* hits = dynamic_cast<const edm4hep::SimTrackerHitCollection*>(base)) {
      edm4hep::SimTrackerHitCollection keep;
      for (const auto& h : *hits) {
        auto k = h.clone(false);
        k.setParticle(mc[h.getParticle().getObjectID().index]);
        keep.push_back(k);
      }
      out.put(std::move(keep), name);
    } else if (const auto* cells = dynamic_cast<const edm4hep::SimCalorimeterHitCollection*>(base)) {
      edm4hep::SimCalorimeterHitCollection keep;
      edm4hep::CaloHitContributionCollection parts;
      for (const auto& h : *cells) {
        if (timeOrder) {
          std::vector<edm4hep::CaloHitContribution> q(h.getContributions().begin(), h.getContributions().end());
          std::stable_sort(q.begin(), q.end(), [](const auto& a, const auto& b) { return a.getTime() < b.getTime(); });
          auto k = h.clone(false);
          for (const auto& c : q) {
            auto d = c.clone(false);
            d.setParticle(mc[c.getParticle().getObjectID().index]);
            parts.push_back(d);
            k.addToContributions(d);
          }
          before += q.size();
          after += q.size();
          keep.push_back(k);
          continue;
        }
        const auto x = h.getPosition();
        const float dt = std::sqrt(x.x * x.x + x.y * x.y + x.z * x.z) / 300 - 0.1;
        std::map<std::pair<bool, int>, std::pair<double, float>> sum;
        for (const auto& c : h.getContributions()) {
          auto [it, fresh] = sum.try_emplace({c.getTime() - dt >= 10, c.getParticle().getObjectID().index}, 0., c.getTime());
          it->second.first += c.getEnergy();
          it->second.second = std::min(it->second.second, c.getTime());
          ++before;
        }
        auto k = h.clone(false);
        for (const auto& [key, v] : sum) {
          auto c = parts.create();
          c.setEnergy(float(v.first));
          c.setTime(v.second);
          c.setParticle(mc[key.second]);
          k.addToContributions(c);
          ++after;
        }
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
  const auto& par = in.getParameters();
  for (const auto& k : par.getKeys<int>()) out.putParameter(k, *par.get<std::vector<int>>(k));
  for (const auto& k : par.getKeys<float>()) out.putParameter(k, *par.get<std::vector<float>>(k));
  for (const auto& k : par.getKeys<double>()) out.putParameter(k, *par.get<std::vector<double>>(k));
  for (const auto& k : par.getKeys<std::string>()) out.putParameter(k, *par.get<std::vector<std::string>>(k));
  return out;
}

int main(int argc, char** argv) try {
  bool timeOrder = false;
  unsigned limit = ~0u;
  for (int i = 3; i < argc; ++i) {
    const std::string a = argv[i];
    if (a == "--time-order") timeOrder = true;
    else if (a == "--events" && i + 1 < argc) limit = std::stoul(argv[++i]);
    else throw std::runtime_error("unknown option " + a);
  }
  if (argc < 3) throw std::runtime_error("usage: sum_contributions <in.root> <out.root> [--time-order] [--events N]");
  podio::ROOTReader reader;
  reader.openFile(argv[1]);
  podio::ROOTWriter writer(argv[2]);
  long before = 0, after = 0;
  for (const auto& cat : reader.getAvailableCategories()) {
    const std::string c(cat);
    const auto all = unsigned(reader.getEntries(c));
    const auto entries = c == "events" ? std::min(all, limit) : all;
    for (unsigned i = 0; i < entries; ++i) {
      const podio::Frame f(reader.readEntry(c, i));
      if (c == "events") writer.writeFrame(apply(f, timeOrder, before, after), c);
      else writer.writeFrame(f, c);
    }
  }
  writer.finish();
  std::cout << "contributions " << before << " to " << after << std::endl;
  return 0;
} catch (const std::exception& e) {
  std::cerr << "sum_contributions: " << e.what() << std::endl;
  return 1;
}
