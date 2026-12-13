#pragma once
#include "packet.hh"
#include <array>
#include <chrono>
#include <cstdlib>
#include <exception>
#include <future>
#include <memory>
#include <stdexcept>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#if !defined(G5_STREAM_PLAY) || !defined(G5_EMPTY) || !defined(G5_STREAM) || !defined(G5_STACK_TRACE)
#error G5_STAGEOUT needs compact streaming playback and the stack observer
#endif
#if defined(G5_AUDIT) || defined(G5_READBACK) || defined(G5_DUAL) || defined(G5_PASSIVE) || defined(G5_STACK_RECEIPT)
#error G5_STAGEOUT uses the async.cu ABI and normal daughter disposition
#endif

namespace shower::stageout {
using Clock=std::chrono::steady_clock;

struct Delivery {
  odd::Response response{};
  Clock::time_point begin{},end{};
};

// The library owns the response in a thread_local Client. A future alone
// would allow that thread to exit before the last Geant4 daughter runs.
// Keep the client parked until its reader explicitly releases the lease.
class Request {
  std::promise<void> release;
  std::future<Delivery> ready;
  std::thread owner;
public:
  template<class Input>
  Request(const odd::Native* native,std::string root,std::string active,Input input) {
    std::promise<Delivery> result;
    ready=result.get_future();
    owner=std::thread([native,root=std::move(root),active=std::move(active),
                       input=std::move(input),result=std::move(result),
                       done=release.get_future()]() mutable {
      // Use the existing device pool. This thread touches no Geant4 state.
      try {
        if (native->open(root.c_str(),active.c_str())) throw std::runtime_error(native->error());
        Delivery d;
        d.begin=Clock::now();
        if (native->run(input.data(),int(input.size()),&d.response))
          throw std::runtime_error(native->error());
        d.end=Clock::now();
        // Drop the upload and any admission claim before publication.
        // Only the thread-local response has to survive playback.
        input=Input{};
        result.set_value(d);
      } catch (...) {
        result.set_exception(std::current_exception());
        return;
      }
      done.wait();
    });
  }
  Request(const Request&)=delete;
  Request& operator=(const Request&)=delete;
  Delivery receive() { return ready.get(); }
  ~Request() {
    release.set_value();
    owner.join();
  }
};

// Both parts stay at fixed addresses until all the child table entries
// have gone away. Only the reader can mutate the two consumption budgets.
struct Part {
  std::unique_ptr<Request> request;
  odd::Response batch{};
  int remaining{},empty{};
};

struct State {
  std::array<Part,2> parts;
  // A speculative prefix can coexist with a preceding flush. Never replace
  // either published response when gathering more roots.
  std::unique_ptr<Request> early;
  int threshold=8192;
  bool prefetch=true;

  void configure() {
    if (const char* text=std::getenv("G5_STAGEOUT_ROOTS")) {
      char* end=nullptr;
      long n=std::strtol(text,&end,10);
      if (end==text || *end || n<-(1<<19) || n>(1<<19))
        throw std::runtime_error("invalid G5_STAGEOUT_ROOTS");
      prefetch=n>0;
      threshold=int(n<0 ? -n : n);
    }
    const auto* mode=std::getenv("G5_ASYNC_SERVICE");
    if (threshold && (!mode || std::string(mode)!="1"))
      throw std::runtime_error("stageout requires G5_ASYNC_SERVICE=1");
  }

  void retire() {
    for (const auto& part:parts)
      if (part.remaining || part.empty)
        throw std::runtime_error("unconsumed stageout response");
    for (auto& part:parts) {
      part.batch={};
      part.request.reset();
    }
  }
};
}
