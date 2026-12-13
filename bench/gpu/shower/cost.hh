#pragma once
// Diagnostic only. Store both sides of the live API for a pair of events.
// Replaying a later generation with the earlier one cannot produce a shower.
#include "service.hh"
#include <algorithm>
#include <array>
#include <cstdio>
#include <cstring>
#include <stdexcept>
#include <vector>

namespace shower::cost {
template<class T> SHOWER_HD inline bool bits(const T& x,const T& y) {
#ifdef __CUDA_ARCH__
  auto* a=reinterpret_cast<const unsigned char*>(&x);
  auto* b=reinterpret_cast<const unsigned char*>(&y);
  for (unsigned i=0;i<sizeof(T);++i) if (a[i]!=b[i]) return false;
  return true;
#else
  return std::memcmp(&x,&y,sizeof(T))==0;
#endif
}
SHOWER_HD inline bool same(const Outcome& a,const Outcome& b) {
  // Compare all semantic fields, excluding alignment bytes.
  const auto& x=a.next;
  const auto& y=b.next;
  static_assert(sizeof(Identity)==40 && sizeof(Vec)==24 && sizeof(Secondary)==64);
  if (!bits(x.id,y.id) || !bits(x.position,y.position) || !bits(x.direction,y.direction) ||
      !bits(x.polarization,y.polarization) || !bits(x.timeNs,y.timeNs) ||
      !bits(x.kineticMeV,y.kineticMeV) || !bits(x.weight,y.weight) ||
      x.placement!=y.placement || x.step!=y.step || x.nextRandomBlock!=y.nextRandomBlock ||
      !bits(x.depth,y.depth) || !bits(x.rangeAtEntry,y.rangeAtEntry) ||
      !bits(x.rangeFactor,y.rangeFactor) || !bits(x.minimum,y.minimum) ||
      x.boundary!=y.boundary || x.firstScatter!=y.firstScatter || x.atRest!=y.atRest) return false;
  for (int i=0;i<2;++i)
    if (!bits(x.cache[i].energy,y.cache[i].energy) || !bits(x.cache[i].rate,y.cache[i].rate) ||
        x.cache[i].couple!=y.cache[i].couple) return false;
  if (a.count!=b.count) return false;
  for (int i=0;i<a.count;++i) if (!bits(a.children[i],b.children[i])) return false;
  return bits(a.deposit,b.deposit) && bits(a.dropped,b.dropped) &&
      bits(a.restFromMatter,b.restFromMatter) && bits(a.restToMatter,b.restToMatter) &&
      a.process==b.process && a.draws==b.draws && bits(a.path,b.path) &&
      bits(a.geometric,b.geometric) && a.walked==b.walked && a.transfer==b.transfer &&
      a.atom==b.atom && a.shell==b.shell && bits(a.vacancyEnergy,b.vacancyEnergy) &&
      a.terminated==b.terminated && a.late==b.late;
}
struct Slot {
  Particle input;
  Outcome answer;
  Contribution hit;
  Score score;
  double residual;
};
using Wave=std::vector<Slot>;
struct ClockSum {
  long steps{},launches{};
  double kernel{},exchange{};
  void add(int n,const TransferStats& s) {
    steps+=n;
    ++launches;
    kernel+=s.kernelMs;
    exchange+=s.roundTripMs;
  }
};
struct Replay {
  std::array<std::vector<Wave>,2> events;
  void record(int event,int n,const Particle* in,const Outcome* out,
              const Contribution* hit,const Score* score,const double* residual) {
    if (event<1 || event>2) return;
    if (!hit) throw std::runtime_error("cost check needs hits");
    auto& wave=events[event-1].emplace_back(n);
    for (int i=0;i<n;++i) {
      auto& s=wave[i];
      s.input=in[i];
      s.answer=out[i];
      s.score=score[i];
      if (s.score!=Score::none) s.hit=hit[i];
      s.residual=residual[i];
    }
  }
  void measure(const DeviceAPI& api) {
    static_assert(sizeof(Contribution)==104);
    std::vector<Particle> in(capacity);
    std::vector<Outcome> out(capacity);
    std::vector<Contribution> hit(capacity);
    std::vector<Score> score(capacity);
    std::vector<double> residual(capacity);
    std::vector<const Slot*> original(capacity);
    if (events[0].empty() || events[1].empty()) throw std::runtime_error("missing pair");
    enum Mode {single,paired,packed,charged,photon,count};
    const char* names[]={"single","paired","packed","charged","photon"};
    for (int rep=0;rep<3;++rep) for (int j=0;j<count;++j) {
      int mode=(j+2*rep)%count;
      int n=0;
      ClockSum all,small;
      auto launch=[&]() {
        if (n==0) return;
        TransferStats perf{};
        if (api.run(n,in.data(),out.data(),hit.data(),score.data(),residual.data(),&perf))
          throw std::runtime_error(api.error());
        all.add(n,perf);
        if (n<1024) small.add(n,perf);
        for (int i=0;i<n;++i) {
          auto& s=*original[i];
          if (s.score!=score[i] || !same(s.answer,out[i]) || !bits(s.residual,residual[i]) ||
              (s.score!=Score::none && !bits(s.hit,hit[i])))
            throw std::runtime_error("repacked wave changed a result");
        }
        n=0;
      };
      auto append=[&](const Wave& wave) {
        for (auto& s:wave) {
          bool gamma=s.input.id.pdg==22;
          if ((mode==charged && gamma) || (mode==photon && !gamma)) continue;
          in[n]=s.input;
          original[n]=&s;
          if (++n==capacity) launch();
        }
      };
      if (mode==paired) {
        for (std::size_t i=0;i<std::max(events[0].size(),events[1].size());++i) {
          for (auto& e:events) if (i<e.size()) append(e[i]);
          launch();
        }
      } else {
        for (auto& e:events) for (auto& wave:e) {
          append(wave);
          if (mode==single) launch();
        }
        launch();
      }
      std::printf("G5_REPLAY mode=%s rep=%d checked=%ld launches=%ld kernel_ms=%.12g exchange_ms=%.12g "
                  "small_steps=%ld small_launches=%ld small_kernel_ms=%.12g small_exchange_ms=%.12g\n",
                  names[mode],rep,all.steps,all.launches,all.kernel,all.exchange,
                  small.steps,small.launches,small.kernel,small.exchange);
      std::fflush(stdout);
    }
  }
};
}
