#pragma once
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <condition_variable>
#include <future>
#include <mutex>
#include <thread>
#include <stdexcept>
#include <string>

#if !defined(G5_LIVE) || !defined(G5_PATHS) || !defined(G5_GRAPH)
#error "Shared setup requires the live native geometry and path reader"
#endif

namespace shower::setup {
enum class Mode { ordinary, shadow, shared };
inline Mode mode() {
  static const Mode result=[]{
    const char* setting=std::getenv("G5_SETUP_MODE");
    if (!setting || !std::strcmp(setting,"ordinary")) return Mode::ordinary;
    if (!std::strcmp(setting,"shadow")) return Mode::shadow;
    if (!std::strcmp(setting,"shared")) return Mode::shared;
    throw std::runtime_error("unknown native setup mode");
  }();
  return result;
}
inline const char* label() {
  return mode()==Mode::ordinary ? "ordinary" : mode()==Mode::shadow ? "shadow" : "shared";
}
inline int writers() {
  static const int n=[] {
    const char* setting=std::getenv("G5_SETUP_WRITERS");
    if (!setting || !std::strcmp(setting,"0")) return 0;
    if (!std::strcmp(setting,"1")) return 1;
    if (!std::strcmp(setting,"2")) return 2;
    if (!std::strcmp(setting,"4")) return 4;
    throw std::runtime_error("unknown raw summary writer count");
  }();
  return n;
}
using Clock=std::chrono::steady_clock;
inline double ms(Clock::time_point start) {
  return std::chrono::duration<double,std::milli>(Clock::now()-start).count();
}
} // namespace shower::setup
