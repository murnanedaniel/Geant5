// Overhead of the fenced time stamp counter (Geant5SlabWalk.cpp tick()) on short calls.
#include <x86intrin.h>
#include <chrono>
#include <cstdio>
#include <cstdint>
#include <vector>
#include <algorithm>
inline std::uint64_t tick() { _mm_lfence(); const std::uint64_t t = __rdtsc(); _mm_lfence(); return t; }
struct P { virtual double gpil(double prev) = 0; virtual ~P() {} };
// The arithmetic of a GammaGeneral call in a known couple: subtract, clamp, multiply, plus a table read.
struct Short : P { double left = 5, len = 3; std::vector<double> tab = std::vector<double>(256, 1.5); int k = 0;
  __attribute__((noinline)) double gpil(double prev) override { left = std::max(left - prev / len, 0.0); if (left == 0) left = 7; len = tab[(k++) & 255] + 1.5; return left * len; } };
// A call with a load that usually misses the caches (random index into 256 MB), as a call that reads a volume or a table far away.
struct Miss : P { std::vector<double> big = std::vector<double>(32u << 20, 1.0); unsigned k = 12345;
  __attribute__((noinline)) double gpil(double prev) override { k = k * 1664525u + 1013904223u; return big[k & ((32u << 20) - 1)] * prev; } };
struct Empty : P { __attribute__((noinline)) double gpil(double) override { return 1.0; } };
// A longer call: about 30 dependent flops.
struct Long : P { double x = 1.1; __attribute__((noinline)) double gpil(double prev) override { for (int i = 0; i < 30; ++i) x = x * 0.999999 + prev * 1e-9; return x; } };
int main() {
  const long N = 20000000;
  auto c0 = std::chrono::steady_clock::now(); auto t0 = __rdtsc();
  volatile double sink = 0; for (int i = 0; i < 1000000; ++i) sink = sink + 1;
  auto t1 = __rdtsc(); double hz = double(t1 - t0) / std::chrono::duration<double>(std::chrono::steady_clock::now() - c0).count();
  double emptyPair = 0; for (long i = 0; i < N; ++i) { auto a = tick(), b = tick(); emptyPair += double(b - a); } emptyPair /= N;
  std::printf("tsc %.3g Hz, empty pair %.1f ticks = %.2f ns\n", hz, emptyPair, emptyPair / hz * 1e9);
  Short s; Empty e; Long l; Miss m; P* ps[4] = {&s, &e, &l, &m}; const char* nm[4] = {"short (GammaGeneral arithmetic)", "empty", "30 dependent flops", "one load missing the caches"};
  for (int j = 0; j < 4; ++j) {
    P* p = ps[j]; double acc = 0;
    auto a = std::chrono::steady_clock::now();
    for (long i = 0; i < N; ++i) acc += p->gpil(0.1 + (i & 7));
    double bulk = std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now() - a).count() / N;
    double fenced = 0;
    for (long i = 0; i < N; ++i) { auto u = tick(); acc += p->gpil(0.1 + (i & 7)); auto v = tick(); fenced += double(v - u); }
    fenced = fenced / N - emptyPair;
    std::printf("%-32s bulk %.2f ns/call; fenced minus empty pair %.2f ns/call; ratio %.2f (acc %g)\n", nm[j], bulk, fenced / hz * 1e9, fenced / hz * 1e9 / bulk, acc);
  }
}
