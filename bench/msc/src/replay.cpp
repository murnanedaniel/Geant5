// Replay of recorded G4UrbanMscModel::SampleScattering calls (docs/benchmarks/simd_events.md).
//   g5_msc_replay select <corpus out> <max calls> <rec files...>
//       whole windows of the records; if there are more than <max calls>, windows by a hash of (run seed, event, window) until the
//       corpus is full. Prints the windows, calls and the share of calls that return before SampleCosineTheta.
//   g5_msc_replay run <corpus> <scalar|lanes> <passes> <block>
//       the windows are dealt to four streams. Per block of <block> calls (block/4 from each stream): the engines are set to the recorded
//       states and the results to the values at entry (not timed); the block runs (timed, CLOCK_MONOTONIC and thread CPU); every output
//       and the engine state after each call are compared bit for bit with the record (not timed). Prints a summary line.
#include <algorithm>
#include <cerrno>
#include <cinttypes>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fcntl.h>
#include <map>
#include <memory>
#include <string>
#include <sys/mman.h>
#include <sys/stat.h>
#include <tuple>
#include <unistd.h>
#include <vector>

#include "Kernels.h"
#include "MscRecord.h"

using namespace g5msc;

namespace {
uint64_t mix(uint64_t x) {
  x += 0x9e3779b97f4a7c15ULL; x = (x ^ (x >> 30)) * 0xbf58476d1ce4e5b9ULL; x = (x ^ (x >> 27)) * 0x94d049bb133111ebULL; return x ^ (x >> 31);
}
uint64_t nsNow(clockid_t c) { timespec t; clock_gettime(c, &t); return uint64_t(t.tv_sec) * 1000000000ULL + uint64_t(t.tv_nsec); }

struct Mapped {
  const Record* rec = nullptr;
  size_t n = 0;
};
Mapped mapFile(const char* name) {
  const int fd = open(name, O_RDONLY);
  if (fd < 0) { std::fprintf(stderr, "cannot open %s\n", name); std::exit(2); }
  struct stat s; fstat(fd, &s);
  if (s.st_size % sizeof(Record)) { std::fprintf(stderr, "%s: %lld bytes, not a whole number of records\n", name, (long long)s.st_size); std::exit(2); }
  Mapped m; m.n = size_t(s.st_size) / sizeof(Record);
  if (m.n) {
    void* p = mmap(nullptr, size_t(s.st_size), PROT_READ, MAP_SHARED, fd, 0);
    if (p == MAP_FAILED) { std::fprintf(stderr, "mmap %s: %s\n", name, std::strerror(errno)); std::exit(2); }
    m.rec = static_cast<const Record*>(p);
  }
  close(fd);
  return m;
}

typedef std::tuple<uint32_t, uint64_t, int32_t, int32_t, uint32_t> WinKey;  // process, run seed, thread, event, window
WinKey key(const Record& r) { return WinKey(r.pid, r.runSeed, r.thread, r.event, r.window); }

int select(int argc, char** argv) {
  const char* out = argv[2]; const size_t maxCalls = std::stoul(argv[3]);
  std::map<WinKey, std::vector<const Record*>> win;
  size_t total = 0;
  for (int i = 4; i < argc; ++i) {
    Mapped m = mapFile(argv[i]);
    for (size_t k = 0; k < m.n; ++k) win[key(m.rec[k])].push_back(&m.rec[k]);
    total += m.n;
  }
  std::vector<std::pair<uint64_t, const std::vector<const Record*>*>> order;
  for (auto& [k, v] : win) {
    std::sort(v.begin(), v.end(), [](const Record* a, const Record* b) { return a->ordinal < b->ordinal; });
    for (size_t j = 1; j < v.size(); ++j)
      if (v[j]->ordinal != v[j - 1]->ordinal + 1) { std::fprintf(stderr, "window with a gap\n"); return 2; }
    order.emplace_back(mix(std::get<1>(k) ^ mix(uint64_t(uint32_t(std::get<3>(k))) ^ mix(std::get<4>(k) ^ mix(uint64_t(std::get<0>(k)) << 20 ^ uint64_t(std::get<2>(k)))))), &v);
  }
  std::sort(order.begin(), order.end());
  std::FILE* f = std::fopen(out, "wb");
  size_t calls = 0, windows = 0, early = 0, dir = 0, disp = 0, posi = 0, alg96 = 0;
  std::map<std::pair<uint32_t, int32_t>, size_t> perEvent;  // process, event
  for (auto& [h, v] : order) {
    if (calls + v->size() > maxCalls) continue;
    for (const Record* r : *v) {
      std::fwrite(r, sizeof *r, 1, f);
      early += G4UrbanMscLanes::EarlyExit(r->in);
      dir += std::memcmp(r->in.propDir, r->out.propDir, sizeof r->in.propDir) != 0;
      disp += r->out.disp[0] != 0 || r->out.disp[1] != 0 || r->out.disp[2] != 0;
      posi += (r->in.flags & G4UrbanMscLanes::kPositronCorrection) != 0;
      alg96 += (r->in.flags & G4UrbanMscLanes::kAlg96) != 0;
    }
    calls += v->size(); ++windows; perEvent[{v->front()->pid, v->front()->event}] += v->size();
  }
  std::fclose(f);
  std::printf("records %zu windows %zu; corpus windows %zu calls %zu events %zu\n", total, win.size(), windows, calls, perEvent.size());
  std::printf("SELECT calls=%zu early_exit=%.4f direction_written=%.4f displacement=%.4f positron_correction=%.4f alg96=%.4f\n", calls,
              double(early) / calls, double(dir) / calls, double(disp) / calls, double(posi) / calls, double(alg96) / calls);
  return 0;
}

int run(char** argv) {
  const Mapped m = mapFile(argv[2]);
  const std::string mode = argv[3];
  const int passes = std::atoi(argv[4]);
  const size_t block = std::stoul(argv[5]);
  if (mode != "scalar" && mode != "lanes") { std::fprintf(stderr, "mode scalar or lanes\n"); return 2; }
  if (block % 4 || block == 0) { std::fprintf(stderr, "block must be a multiple of 4\n"); return 2; }
  // Windows in corpus order, dealt to four streams.
  std::vector<std::pair<size_t, size_t>> windows;  // first, count
  for (size_t i = 0; i < m.n;) {
    size_t j = i + 1;
    while (j < m.n && key(m.rec[j]) == key(m.rec[i])) ++j;
    windows.emplace_back(i, j - i); i = j;
  }
  std::vector<size_t> stream[4];
  for (size_t w = 0; w < windows.size(); ++w)
    for (size_t k = 0; k < windows[w].second; ++k) stream[w % 4].push_back(windows[w].first + k);
  const size_t per = block / 4;
  const size_t len = std::min({stream[0].size(), stream[1].size(), stream[2].size(), stream[3].size()});
  const size_t nblocks = len / per;  // the calls after the last whole block of every stream are left out
  std::unique_ptr<CLHEP::MixMaxRng[]> eng(new CLHEP::MixMaxRng[block]);
  std::vector<G4UrbanMscLanes::Result> res(block);
  std::vector<const G4UrbanMscLanes::Params*> pp(block);
  std::vector<CLHEP::MixMaxRng*> ep(block);
  std::vector<G4UrbanMscLanes::Result*> rp(block);
  std::vector<const Record*> rec(block);
  std::vector<unsigned long> st(kEngineWords);
  for (size_t i = 0; i < block; ++i) { ep[i] = &eng[i]; rp[i] = &res[i]; }
  uint64_t wall = 0, cpu = 0, calls = 0, differ = 0, engDiffer = 0;
  LaneStats ls;
  int shown = 0;
  for (int pass = 0; pass < passes; ++pass) {
    for (size_t b = 0; b < nblocks; ++b) {
      for (int k = 0; k < 4; ++k)
        for (size_t j = 0; j < per; ++j) {
          const size_t i = size_t(k) * per + j;
          rec[i] = &m.rec[stream[k][b * per + j]];
          pp[i] = &rec[i]->in;
          for (int w = 0; w < kEngineWords; ++w) st[w] = rec[i]->engIn[w];
          if (!eng[i].get(st)) { std::fprintf(stderr, "engine state rejected\n"); return 2; }
          G4UrbanMscLanes::Init(rec[i]->in, res[i]);
          res[i].disp[0] = -1.0;  // must be written
        }
      const uint64_t w0 = nsNow(CLOCK_MONOTONIC), c0 = nsNow(CLOCK_THREAD_CPUTIME_ID);
      if (mode == "scalar") {
        runScalar(pp.data(), ep.data(), rp.data(), block);
      } else {
        const size_t first[4] = {0, per, 2 * per, 3 * per}, n[4] = {per, per, per, per};
        runLanes(pp.data(), ep.data(), rp.data(), first, n, ls);
      }
      wall += nsNow(CLOCK_MONOTONIC) - w0; cpu += nsNow(CLOCK_THREAD_CPUTIME_ID) - c0; calls += block;
      for (size_t i = 0; i < block; ++i) {
        const bool bad = std::memcmp(&res[i], &rec[i]->out, sizeof res[i]) != 0;
        const std::vector<unsigned long> after = eng[i].put();
        bool badEng = after.size() != size_t(kEngineWords);
        for (int w = 0; !badEng && w < kEngineWords; ++w) badEng = after[w] != rec[i]->engOut[w];
        differ += bad; engDiffer += badEng;
        if ((bad || badEng) && shown < 10) {
          ++shown;
          const Record& r = *rec[i];
          std::printf("DIFF event=%d ordinal=%" PRIu64 " flags=%u early=%d out:", r.event, r.ordinal, r.in.flags, int(G4UrbanMscLanes::EarlyExit(r.in)));
          const double* a = &res[i].disp[0]; const double* e = &r.out.disp[0];
          for (size_t q = 0; q < sizeof res[i] / sizeof(double); ++q)
            if (std::memcmp(a + q, e + q, sizeof(double))) std::printf(" [%zu] %.17g/%.17g", q, a[q], e[q]);
          std::printf(" engine=%s\n", badEng ? "differs" : "same");
        }
      }
    }
  }
  std::printf("SUMMARY mode=%s calls=%" PRIu64 " differ=%" PRIu64 " engine_differ=%" PRIu64 " ns_per_call_wall=%.3f ns_per_call_cpu=%.3f "
              "rounds=%" PRIu64 " lane_fill=%.4f early=%" PRIu64 " corpus=%zu blocks=%zu passes=%d\n",
              mode.c_str(), calls, differ, engDiffer, double(wall) / calls, double(cpu) / calls, ls.rounds,
              ls.rounds ? double(ls.busy) / (4.0 * ls.rounds) : 0.0, ls.early, m.n, nblocks, passes);
  return differ || engDiffer ? 1 : 0;
}
}  // namespace

int main(int argc, char** argv) {
  if (argc >= 5 && std::string(argv[1]) == "select") return select(argc, argv);
  if (argc == 6 && std::string(argv[1]) == "run") return run(argv);
  std::fprintf(stderr, "usage: g5_msc_replay select <out> <max calls> <rec...> | run <corpus> <scalar|lanes> <passes> <block>\n");
  return 2;
}
