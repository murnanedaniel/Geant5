#pragma once
#include "stageout.hh"
#include <atomic>
#include <chrono>
#include <cstdlib>
#include <memory>
#include <stdexcept>
#include <utility>
#include <vector>

namespace shower::recover {
// A count of service calls (including their queue and transfer intervals)
// and early submissions whose helper has yet to enter the service. This
// is a conservative demand signal, not a claim on an actual CUDA stream.
class Claim {
  inline static std::atomic<int> active{0};
  int prior;
  explicit Claim(int n):prior(n) {}
public:
  // Foreground requests always go through. Never wait for a speculative
  // reservation, or keep a reservation while Geant4 consumes the reply.
  Claim():prior(active.fetch_add(1,std::memory_order_relaxed)) {}
  Claim(const Claim&)=delete;
  Claim& operator=(const Claim&)=delete;
  ~Claim() { active.fetch_sub(1,std::memory_order_relaxed); }
  int previous() const { return prior; }
  static std::unique_ptr<Claim> spare(int limit) {
    int n=active.load(std::memory_order_relaxed);
    while (n<limit) {
      if (active.compare_exchange_weak(n,n+1,std::memory_order_relaxed)) {
        try { return std::unique_ptr<Claim>(new Claim(n)); }
        catch (...) {
          active.fetch_sub(1,std::memory_order_relaxed);
          throw;
        }
      }
    }
    return {};
  }
};

struct Input {
  std::shared_ptr<const std::vector<Particle>> particles;
  std::unique_ptr<Claim> claim;
  const Particle* data() const { return particles->data(); }
  std::size_t size() const { return particles->size(); }
};

inline int option(const char* name,int initial,int minimum,int maximum) {
  auto* value=std::getenv(name);
  if (!value) return initial;
  char* end=nullptr;
  auto n=std::strtol(value,&end,10);
  if (end==value || *end || n<minimum || n>maximum)
    throw std::runtime_error(name);
  return int(n);
}

// Collect the service input in final order as tracks arrive. Only the
// owner reads the side array of G4Track pointers. Sealing moves the vector
// allocation, so later pushes cannot invalidate an in-flight prefix.
template<class Pending>
struct Queue {
  using Clock=std::chrono::steady_clock;
  using TrackPointer=decltype(std::declval<Pending>().track);
  std::vector<TrackPointer> tracks;
  std::vector<Particle> input,spare;
  std::shared_ptr<std::vector<Particle>> sealed;
  Clock::time_point begin{};
  int interval=4096,delay=64,limit=2;
  std::size_t next=0,first=0;
  int probes=0,busy=0,soon=0,prior=-1;
  double gather=0.;

  void configure(const stageout::State& stage) {
    if (stage.threshold && !stage.prefetch)
      throw std::runtime_error("G5_RECOVER requires a nonnegative G5_STAGEOUT_ROOTS");
    first=next=std::size_t(stage.threshold);
    delay=option("G5_RECOVER_MS",64,0,60000);
    limit=option("G5_RECOVER_LIMIT",2,1,2);
    interval=option("G5_RECOVER_INTERVAL",4096,1,1<<19);
  }
  bool empty() const { return tracks.empty(); }
  std::size_t size() const { return tracks.size(); }
  std::size_t cut() const { return sealed ? sealed->size() : 0; }

  void push_back(const Pending& p) {
    if (empty()) begin=Clock::now();
    if (size()>=(1u<<19)) throw std::runtime_error("recover root limit");
    tracks.push_back(p.track);
    input.push_back(p.start);
  }
  const Particle& start(std::size_t i) const {
    const auto n=cut();
    return i<n ? (*sealed)[i] : input[i-n];
  }
  Pending operator[](std::size_t i) const { return {tracks[i],start(i)}; }
  void clear() {
    input.clear();
    if (sealed) {
      // The publisher drops its shared reference before setting ready.
      if (sealed.use_count()!=1) throw std::runtime_error("live recover upload");
      spare.swap(*sealed);
      sealed.reset();
      spare.clear();
      // Keep both allocations. The first half must also handle the next
      // large unsplit event, which can be bigger than a typical prefix.
      if (spare.capacity()>input.capacity()) input.swap(spare);
    }
    tracks.clear();
    next=first;
    probes=busy=soon=0;
    prior=-1;
    gather=0.;
  }

  std::unique_ptr<Claim> tryStart() {
    if (size()!=next) return {};
    next+=interval;
    ++probes;
    gather=std::chrono::duration<double,std::milli>(Clock::now()-begin).count();
    if (gather<delay) {
      ++soon;
      return {};
    }
    auto token=Claim::spare(limit);
    if (!token) ++busy;
    return token;
  }
  Input seal(std::unique_ptr<Claim> token) {
    if (!token || sealed || !spare.empty() || input.size()!=size()) throw std::runtime_error("invalid recover split");
    prior=token->previous();
    sealed=std::make_shared<std::vector<Particle>>();
    sealed->swap(input);
    input.swap(spare);
    return {sealed,std::move(token)};
  }
};
}
