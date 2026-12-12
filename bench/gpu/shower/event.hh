#pragma once
#include "track.hh"
#include <algorithm>
#include <map>
#include <stdexcept>
#include <vector>

namespace shower {
// Host bookkeeping for a batch. There is exactly one transport owner per
// live track. A vacancy belongs to an interaction and can outlive its track.
class Event {
 public:
  enum class Owner { cpu, gpu, ended };
  struct Record {
    Identity id;
    Owner owner;
    std::uint64_t lastStep;
  };

  explicit Event(std::uint64_t event) : event_(event) {}

  void enter(const Identity& id, Owner origin, std::uint64_t lastStep) {
    if (id.event!=event_ || !id.track || !id.root || origin==Owner::ended)
      throw std::runtime_error("invalid event entry");
    if (id.track!=id.root && (!tracks_.count(id.root) || !tracks_.count(id.parent)))
      throw std::runtime_error("missing particle ancestry");
    if (!tracks_.emplace(id.track, Record{id,origin,lastStep}).second)
      throw std::runtime_error("duplicate track");
    ++live_;
  }

  void move(const Particle& p, Owner source, Owner target) {
    auto& r=tracks_.at(p.id.track);
    if (source==target || source==Owner::ended || r.owner!=source ||
        r.id.event!=p.id.event || r.id.root!=p.id.root || r.id.parent!=p.id.parent ||
        r.id.pdg!=p.id.pdg || r.id.creator!=p.id.creator || p.step<r.lastStep)
      throw std::runtime_error("invalid ownership transition");
    if (target==Owner::ended) --live_;
    r.owner=target;
    r.lastStep=p.step;
  }

  void registerVacancy(const Return& v) {
    if (v.reason!=Transfer::vacancy || v.particle.id.event!=event_ ||
        !tracks_.count(v.particle.id.track) || !(v.bindingMeV>0) ||
        !vacancies_.emplace(key(v),v.bindingMeV).second)
      throw std::runtime_error("duplicate or invalid vacancy");
  }
  void resolveVacancy(const Return& v,double deposit,double daughters) {
    auto it=vacancies_.find(key(v));
    if (v.particle.id.event!=event_ || it==vacancies_.end() || !(deposit>=0 && daughters>=0) ||
        std::abs(it->second-(deposit+daughters))>1.e-12)
      throw std::runtime_error("unbalanced atomic deexcitation");
    vacancies_.erase(it);
  }
  bool finished() const { return live_==0 && vacancies_.empty(); }

  // Share the same sort and arithmetical order with the device output.
  std::vector<Cell> cells(std::vector<Contribution>& contributions) const {
    if (!finished()) throw std::runtime_error("event has pending work");
    std::sort(contributions.begin(),contributions.end(),ContributionOrder{});
    std::vector<Cell> hits;
    for (std::size_t i=0;i<contributions.size();) {
      const auto& begin=contributions[i];
      std::size_t j=i;
      while (j<contributions.size()) {
        const auto& c=contributions[j];
        if (c.collection!=begin.collection || c.cell!=begin.cell) break;
        const auto& owner=tracks_.at(c.particle.track);
        if (c.particle.event!=event_ || c.particle.root!=owner.id.root ||
            c.step>owner.lastStep || !(c.depositGeV>=0))
          throw std::runtime_error("invalid contribution");
        ++j;
      }
      hits.push_back(sumCell(contributions.data(),i,j));
      i=j;
    }
    return hits;
  }

 private:
  using VacancyKey=std::pair<std::uint64_t,std::uint64_t>;
  static VacancyKey key(const Return& v) { return {v.particle.id.track,v.particle.step}; }
  std::uint64_t event_,live_{};
  std::map<std::uint64_t,Record> tracks_;
  std::map<VacancyKey,double> vacancies_;
};
}
