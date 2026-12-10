// The readout window of decision 0010 applied inside the Geant4 job (docs/benchmarks/readout_window.md).
//
//   G5ReadoutAction   at the end of an event it removes every hit, calorimeter contribution and truth particle past
//                     Window (ns) from memory, before the output action of DD4hep reads them. Window=0 removes nothing
//                     and only times the output action.
//
// The rule is that of bench/window/readout_window.cpp, and the file must be the one that tool makes from the full
// output. So every value is first rounded as Geant4Output2EDM4hep stores it: times, contribution energies and cell
// positions are float, tracker hit positions and particle vertices are double. The retarded time is t - |x| / c.
//   tracker and muon hit       the stored time and position
//   calorimeter contribution   its stored time and the position of its cell. The order of the contributions that stay
//                              is unchanged. The cell energy is the sum of their stored energies, and a cell with
//                              none is removed.
//   truth particle             its birth
// A hit or contribution of a removed particle goes to the nearest kept ancestor, counted in generations; of several
// at the same distance to the one with the lowest index. A kept particle that lost all its parents is linked to the
// nearest kept ancestors.
//
// Two things differ from the tool, and both are counted in the report:
//   producedBySecondary  the writer derives this flag from the owner of a tracker hit, so a tracker hit of a removed
//                        particle is marked. The tool keeps the flag of the input. (tracker_hits_relinked)
//   daughter order       DD4hep keeps daughters in a sorted set, where the tool appends. (particles_reattached)
//
// The action has to run after Geant4ParticleHandler, which fills the particle map in an end-of-event callback, and before
// the output action. DDSim adds the event actions of the steering file before its output action, and the event
// sequence of DD4hep calls the callbacks before the actions.
#include <DDG4/Factories.h>
#include <DDG4/Geant4Data.h>
#include <DDG4/Geant4EventAction.h>
#include <DDG4/Geant4HitCollection.h>
#include <DDG4/Geant4Particle.h>

#include <CLHEP/Units/SystemOfUnits.h>
#include <G4Event.hh>
#include <G4HCofThisEvent.hh>

#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace dd4hep {
  namespace sim {
    namespace {
      struct Counts {
        long particlesIn{0}, particlesOut{0}, reattached{0}, trackerIn{0}, trackerOut{0}, cellsIn{0}, cellsOut{0},
          contribIn{0}, contribOut{0}, trackerRelinked{0}, contribRelinked{0}, lostLinks{0};
      };
      std::atomic<long> g_n[12], g_events{0}, g_filterNs{0}, g_outputNs{0};
      std::atomic<double> g_window{-1};

      constexpr double kC = 299.792458;  // mm/ns
      inline double retarded(double t, double x, double y, double z) { return t - std::sqrt(x * x + y * y + z * z) / kC; }
      long nsSince(std::chrono::steady_clock::time_point t0) {
        return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now() - t0).count();
      }
    }

    class G5ReadoutAction : public Geant4EventAction {
      typedef Geant4ParticleMap::ParticleMap Particles;
      double m_window{25};
      std::chrono::steady_clock::time_point m_done;

      // The kept ancestors nearest to a particle on every path upwards, itself included if it is kept.
      static void keptAncestors(const Particles& all, const std::vector<int>& to, int id, std::set<int>& seen, std::set<int>& found) {
        if (id < 0 || id >= int(to.size()) || !seen.insert(id).second) return;
        if (to[id] >= 0) { found.insert(to[id]); return; }
        if (const auto p = all.find(id); p != all.end())
          for (int q : p->second->parents) keptAncestors(all, to, q, seen, found);
      }
      // The nearest kept ancestor by generation, of several at the same distance the one with the lowest index. -1: none.
      static int nearestKept(const Particles& all, const std::vector<int>& to, int id) {
        std::set<int> level{id}, seen;
        while (!level.empty()) {
          int best = -1;
          for (int k : level) if (to[k] >= 0 && (best < 0 || to[k] < best)) best = to[k];
          if (best >= 0) return best;
          std::set<int> next;
          seen.insert(level.begin(), level.end());
          for (int k : level)
            if (const auto p = all.find(k); p != all.end())
              for (int q : p->second->parents)
                if (q >= 0 && q < int(to.size()) && !seen.count(q)) next.insert(q);
          level.swap(next);
        }
        return -1;
      }

      // Removes the late particles. orphan[track] is 1 for a Geant4 track whose particle was removed.
      void filterParticles(Geant4ParticleMap& map, Counts& n, std::vector<char>& orphan) const {
        Particles& all = map.particleMap;
        n.particlesIn += long(all.size());
        std::vector<int> to(all.empty() ? 0 : std::size_t(all.rbegin()->first) + 1, -1);  // new id, -1 if removed
        int next = 0;
        for (const auto& [id, p] : all) {
          if (id < 0) except("a particle with a negative id");
          const double t = float(p->time / CLHEP::ns);
          if (retarded(t, p->vsx / CLHEP::mm, p->vsy / CLHEP::mm, p->vsz / CLHEP::mm) <= m_window) to[id] = next++;
        }
        n.particlesOut += next;
        if (next == int(all.size()) && next == int(to.size())) return;
        // Links, in the old ids of the map and the new ids of the sets.
        std::map<int, std::set<int>> parents, daughters;
        auto known = [&](int q) { return q >= 0 && q < int(to.size()) && all.count(q); };
        for (const auto& [id, p] : all) {
          if (to[id] < 0) continue;
          std::set<int>&up = parents[id], &down = daughters[to[id]];
          bool lost = false;
          for (int q : p->parents) {
            if (!known(q)) { if (q >= 0) ++n.lostLinks; }
            else if (to[q] < 0) lost = true;
            else up.insert(to[q]);
          }
          for (int q : p->daughters) {
            if (!known(q)) ++n.lostLinks;
            else if (to[q] >= 0) down.insert(to[q]);
          }
          if (lost && up.empty()) {
            ++n.reattached;
            std::set<int> seen;
            for (int q : p->parents) keptAncestors(all, to, q, seen, up);
            for (int q : up) daughters[q].insert(to[id]);
          }
        }
        // Tracks of removed particles.
        std::map<int, int> heir;
        for (auto& [track, id] : map.equivalentTracks) {
          if (id < 0 || id >= int(to.size())) continue;
          if (to[id] >= 0) { id = to[id]; continue; }
          auto h = heir.find(id);
          if (h == heir.end()) h = heir.emplace(id, nearestKept(all, to, id)).first;
          if (track >= 0) {
            if (track >= int(orphan.size())) orphan.resize(std::size_t(track) + 1, 0);
            orphan[track] = h->second < 0 ? 2 : 1;
          }
          id = h->second;
        }
        Particles kept;
        for (auto& [id, p] : all) {
          if (to[id] < 0) { p->release(); continue; }  // the map holds one reference, as in Geant4ParticleMap::clear
          p->id = to[id];
          p->parents = std::move(parents[id]);
          p->daughters = std::move(daughters[to[id]]);
          kept.emplace_hint(kept.end(), to[id], p);
        }
        all.swap(kept);
      }

      bool relinked(const std::vector<char>& orphan, int track) const {
        if (track < 0 || track >= int(orphan.size()) || !orphan[track]) return false;
        if (orphan[track] == 2) except("a hit in the window has no kept ancestor");
        return true;
      }

      void filterTracker(Geant4HitCollection& coll, Counts& n, const std::vector<char>& orphan) const {
        std::vector<Geant4Tracker::Hit*> hits = coll.releaseHits<Geant4Tracker::Hit>();
        coll.clear();
        n.trackerIn += long(hits.size());
        for (Geant4Tracker::Hit* h : hits) {
          const double t = float(h->truth.time / CLHEP::ns);
          const auto& x = h->position;
          if (retarded(t, x.x() / CLHEP::mm, x.y() / CLHEP::mm, x.z() / CLHEP::mm) > m_window) { delete h; continue; }
          n.trackerRelinked += relinked(orphan, h->truth.trackID);
          coll.add(h);
          ++n.trackerOut;
        }
      }

      void filterCells(Geant4HitCollection& coll, Counts& n, const std::vector<char>& orphan) const {
        std::vector<Geant4Calorimeter::Hit*> hits = coll.releaseHits<Geant4Calorimeter::Hit>();
        coll.clear();
        n.cellsIn += long(hits.size());
        for (Geant4Calorimeter::Hit* h : hits) {
          const double x = float(h->position.x() / CLHEP::mm), y = float(h->position.y() / CLHEP::mm), z = float(h->position.z() / CLHEP::mm);
          double sum = 0;
          std::size_t kept = 0;
          n.contribIn += long(h->truth.size());
          for (std::size_t i = 0; i < h->truth.size(); ++i) {
            auto& c = h->truth[i];
            if (retarded(float(c.time / CLHEP::ns), x, y, z) > m_window) continue;
            n.contribRelinked += relinked(orphan, c.trackID);
            sum += float(c.deposit / CLHEP::GeV);
            if (kept != i) h->truth[kept] = c;
            ++kept;
          }
          if (!kept) { delete h; continue; }
          h->truth.resize(kept);
          h->energyDeposit = double(float(sum)) * CLHEP::GeV;  // the writer divides by GeV: exact for a float
          n.contribOut += long(kept);
          coll.add(h);
          ++n.cellsOut;
        }
      }

    public:
      G5ReadoutAction(Geant4Context* ctx, const std::string& name) : Geant4EventAction(ctx, name) {
        declareProperty("Window", m_window);
        eventAction().callAtFinal(this, &G5ReadoutAction::written);
      }
      void begin(const G4Event*) override {}
      void end(const G4Event* event) override {
        const auto t0 = std::chrono::steady_clock::now();
        if (g_events.fetch_add(1) == 0) g_window.store(m_window);
        G4HCofThisEvent* hce = event->GetHCofThisEvent();
        if (m_window > 0 && hce) {
          auto* map = context()->event().extension<Geant4ParticleMap>(false);
          if (!map || !map->isValid()) except("no truth record at the end of the event");
          Counts n;
          std::vector<char> orphan;
          filterParticles(*map, n, orphan);
          for (int i = 0; i < int(hce->GetNumberOfCollections()); ++i) {
            auto* coll = dynamic_cast<Geant4HitCollection*>(hce->GetHC(i));
            if (!coll) except("collection %d is not one of DD4hep", i);
            if (coll->type().type() == typeid(Geant4Tracker::Hit)) filterTracker(*coll, n, orphan);
            else if (coll->type().type() == typeid(Geant4Calorimeter::Hit)) filterCells(*coll, n, orphan);
            else except("collection %s has a type this action does not know", coll->GetName().c_str());
          }
          const long v[12] = {n.particlesIn, n.particlesOut, n.reattached, n.trackerIn, n.trackerOut, n.cellsIn, n.cellsOut,
                              n.contribIn, n.contribOut, n.trackerRelinked, n.contribRelinked, n.lostLinks};
          for (int i = 0; i < 12; ++i) g_n[i].fetch_add(v[i], std::memory_order_relaxed);
        }
        g_filterNs.fetch_add(nsSince(t0), std::memory_order_relaxed);
        m_done = std::chrono::steady_clock::now();
      }
      // Called after the output action: the time since end() is that of the output, with the wait for its lock.
      void written(const G4Event*) { g_outputNs.fetch_add(nsSince(m_done), std::memory_order_relaxed); }
    };
  }
}
// The record in the log of a run, called by stack/ddsim_golden.py after the event loop. window_ns is the value the
// action used, not the option. The two times are summed over the threads.
extern "C" void g5_readout_report() {
  using namespace dd4hep::sim;
  static const char* const name[12] = {"particles_in", "particles_out", "particles_reattached", "tracker_hits_in", "tracker_hits_out", "cells_in", "cells_out",
                                       "contributions_in", "contributions_out", "tracker_hits_relinked", "contributions_relinked", "lost_links"};
  std::printf("G5_READOUT window_ns=%g events=%ld", g_window.load(), g_events.load());
  for (int i = 0; i < 12; ++i) std::printf(" %s=%ld", name[i], g_n[i].load());
  std::printf(" filter_s=%.3f output_s=%.3f\n", g_filterNs.load() * 1e-9, g_outputNs.load() * 1e-9);
  std::fflush(stdout);
}
using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5ReadoutAction)
