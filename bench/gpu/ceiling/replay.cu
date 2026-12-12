// GPU step ceiling (docs/benchmarks/gpu_step_ceiling.md): replay of recorded calorimeter EM work on one GPU.
//
//   replay <record dir> --mode steps|showers --design queue|warp|warpfill [--events N] [--repeat R] [--k K] [--sort S]
//          [--json out.json]
//
// steps:   every recorded e+-/photon pre-step state gets one complete step (one thread each), secondaries are made,
//          recorded as truth and dropped. Throughput of the step on the recorded mix of states.
// showers: every root of the record (track of kind 1, or the first entry of kind 2) is transported to the end with all its secondaries.
//   queue:    sorted track queue (idea 1): one queue per particle type, K steps per track per launch, survivors and
//             secondaries appended to the next queue; every S launches the queues are sorted by material and energy.
//   warp:     one warp per history (idea 2): a warp takes a root, its lanes take tracks from a stack of that warp; a new
//             root is taken only when the stack and all lanes are empty.
//   warpfill: as warp, but an idle lane takes a new root as soon as the stack of its warp is empty.
#include "tables.h"
#include <cub/cub.cuh>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>
#include <map>
#include <algorithm>
#include <chrono>
#include <glob.h>

using namespace g5c;
#define CK(x) do { cudaError_t e_ = (x); if (e_ != cudaSuccess) { std::fprintf(stderr, "CUDA %s at %s:%d\n", cudaGetErrorString(e_), __FILE__, __LINE__); std::exit(2); } } while (0)

#pragma pack(push, 1)
struct StepRec { int32_t event, track, pdg, step, call, process, status, couple, volume, nsec, draws, planes;
                 double pre[4], post[4], e0, e1, edep, length, safety, dir0[3], dir1[3]; };
struct TrackRec { int32_t event, track, parent, pdg, kind, process, couple, volume, steps, status; double ekin, x[3], time, dir[3]; };
#pragma pack(pop)
static_assert(sizeof(StepRec) == 200 && sizeof(TrackRec) == 104, "record layout");

__device__ inline unsigned aggInc(unsigned* ctr) {
  const unsigned m = __activemask(); const int lane = threadIdx.x & 31, leader = __ffs(m) - 1;
  unsigned base = 0; if (lane == leader) base = atomicAdd(ctr, unsigned(__popc(m)));
  base = __shfl_sync(m, base, leader); return base + __popc(m & ((1u << lane) - 1));
}

struct PushQ {  // design 1: append to the next queue of the particle type
  Track *e, *g; unsigned *ne, *ng, cap; unsigned* lost;
  __device__ void operator()(const Track& t) {
    const bool ph = t.pdg == 22; const unsigned i = aggInc(ph ? ng : ne);
    if (i < cap) (ph ? g : e)[i] = t; else atomicAdd(lost, 1u);
  }
};
struct PushNull { __device__ void operator()(const Track&) {} };
struct PushW {  // design 2: the stack of the warp, overflow to a global list
  Track* st; int* top; int cap; Track* over; unsigned* nover; unsigned capOver; unsigned* lost; unsigned long long* spills;  // spills: a counter in shared memory
  __device__ void operator()(const Track& t) {
    const int i = atomicAdd(top, 1);
    if (i < cap) { st[i] = t; return; }
    atomicSub(top, 1); atomicAdd(spills, 1ull);
    const unsigned j = atomicAdd(nover, 1u); if (j < capOver) over[j] = t; else atomicAdd(lost, 1u);
  }
};

__device__ inline void initCounts(unsigned long long* s) { for (int i = threadIdx.x; i < cCounts; i += blockDim.x) s[i] = 0; __syncthreads(); }
__device__ inline void flushCounts(unsigned long long* s, unsigned long long* g) { __syncthreads(); for (int i = threadIdx.x; i < cCounts; i += blockDim.x) if (s[i]) atomicAdd(&g[i], s[i]); }

template <int PH>
__global__ void __launch_bounds__(128) kSteps(Ctx c, const Track* in, int n) {
  __shared__ unsigned long long cnt[cCounts]; initCounts(cnt); Ctx cc = c; cc.counts = cnt;
  const int i = blockIdx.x * blockDim.x + threadIdx.x;
  if (i < n) { Track t = in[i]; PushNull p; if (PH) stepPhoton(cc, t, p); else stepCharged(cc, t, p); }
  flushCounts(cnt, c.counts);
}

template <int PH>
__global__ void __launch_bounds__(128) kQueue(Ctx c, const Track* in, unsigned n, PushQ push, int K) {
  __shared__ unsigned long long cnt[cCounts]; initCounts(cnt); Ctx cc = c; cc.counts = cnt;
  const unsigned i = blockIdx.x * blockDim.x + threadIdx.x;
  if (i < n) {
    Track t = in[i];
    for (int k = 0; k < K && t.e > 0; ++k) { if (PH) stepPhoton(cc, t, push); else stepCharged(cc, t, push); }
    if (t.e > 0) push(t);
  }
  flushCounts(cnt, c.counts);
}

__global__ void kSortKeys(const Track* t, unsigned n, const Geo* g, unsigned* key, unsigned* idx) {
  const unsigned i = blockIdx.x * blockDim.x + threadIdx.x; if (i >= n) return;
  const int m = g->d[t[i].det].mat[t[i].slice];
  key[i] = (unsigned(m) << 8) | unsigned(lk(log(t[i].e)).i); idx[i] = i;
}
__global__ void kGather(const Track* a, Track* b, const unsigned* idx, unsigned n) {
  const unsigned i = blockIdx.x * blockDim.x + threadIdx.x; if (i < n) b[i] = a[idx[i]];
}

constexpr int kWpb = 4;
__global__ void __launch_bounds__(32 * kWpb) kWarp(Ctx c, const Track* roots, unsigned nRoots, unsigned* nextRoot, Track* stacks, int C,
                                                   Track* over, unsigned* nover, unsigned capOver, unsigned* lost, int fill) {
  __shared__ unsigned long long cnt[cCounts]; __shared__ int top[kWpb];
  if (threadIdx.x < kWpb) top[threadIdx.x] = 0;
  initCounts(cnt); Ctx cc = c; cc.counts = cnt;
  const int w = threadIdx.x >> 5, lane = threadIdx.x & 31;
  Track* st = stacks + size_t(blockIdx.x * kWpb + w) * C;
  PushW push{st, &top[w], C, over, nover, capOver, lost, &cnt[cSpills]};
  Track t; bool has = false, done = false;
  const unsigned FULL = 0xffffffffu;
  while (true) {
    __syncwarp();
    if (!has) { const int i = atomicSub(&top[w], 1) - 1; if (i >= 0) { t = st[i]; has = true; } else atomicAdd(&top[w], 1); }
    __syncwarp();
    const unsigned idle = __ballot_sync(FULL, !has);
    const bool want = fill ? !has : (idle == FULL && lane == 0);
    if (want && !done) { const unsigned r = atomicAdd(nextRoot, 1u); if (r < nRoots) { t = roots[r]; has = true; } else done = true; }
    if (!fill) done = __shfl_sync(FULL, done, 0);
    const unsigned act = __ballot_sync(FULL, has);
    if (act == 0 && __all_sync(FULL, done)) break;
    if (has) { if (t.pdg == 22) stepPhoton(cc, t, push); else stepCharged(cc, t, push); if (t.e <= 0) has = false; }
  }
  flushCounts(cnt, c.counts);
}

// ---------------------------------------------------------------------------------------------------------- host
struct Opt { std::string dir, mode = "showers", design = "queue", json; int events = 1 << 30, repeat = 3, K = 1, sort = 0, skip = 0; };

static std::vector<std::string> globs(const std::string& p) {
  glob_t g; std::vector<std::string> v; if (::glob(p.c_str(), 0, nullptr, &g) == 0) for (size_t i = 0; i < g.gl_pathc; ++i) v.push_back(g.gl_pathv[i]);
  globfree(&g); std::sort(v.begin(), v.end()); return v;
}
template <class T> static std::vector<T> readAll(const std::string& f) {
  std::vector<T> v; FILE* fp = std::fopen(f.c_str(), "rb"); if (!fp) return v;
  std::fseek(fp, 0, SEEK_END); const long n = std::ftell(fp) / sizeof(T); std::fseek(fp, 0, SEEK_SET);
  v.resize(n); if (std::fread(v.data(), sizeof(T), n, fp) != size_t(n)) v.clear(); std::fclose(fp); return v;
}
static unsigned hash3(unsigned a, unsigned b, unsigned c) { unsigned h = a * 0x9E3779B1u ^ (b + 0x7F4A7C15u) * 0x85EBCA77u ^ c * 0xC2B2AE3Du; h ^= h >> 15; h *= 0x2C1B3C6Du; h ^= h >> 12; return h; }

static bool placeHost(const Geo& g, Track& t) {  // host copy of locate(), with a nudge into the stack
  for (int k = 0; k < 3; ++k) t.x[k] += 1e-3 * t.u[k];
  const double r = std::sqrt(t.x[0] * t.x[0] + t.x[1] * t.x[1]), az = std::fabs(t.x[2]);
  for (int k = 0; k < kDets; ++k) {
    const Det& d = g.d[k]; double w;
    if (d.barrel) {
      if (az > d.half) continue;
      double ph = std::atan2(t.x[1], t.x[0]); if (ph < 0) ph += 2 * M_PI;
      const int s = int(std::floor(ph * g.nsides / (2 * M_PI) + 0.5)) % g.nsides; t.stave = s;
      w = t.x[0] * std::cos(2 * M_PI * s / g.nsides) + t.x[1] * std::sin(2 * M_PI * s / g.nsides) - d.start;
    } else { if (r < d.rin || r > d.rout) continue; w = az - d.start; t.stave = 0; }
    if (w < 0 || w >= d.nlayers * d.layerT) continue;
    t.det = k; t.layer = std::min(int(w / d.layerT), d.nlayers - 1);
    const double v = w - t.layer * d.layerT; int s = 0; while (s < d.nslices - 1 && v >= d.cum[s + 1]) ++s; t.slice = s; return true;
  }
  return false;
}

int main(int argc, char** argv) {
  Opt o; o.dir = argc > 1 ? argv[1] : ".";
  for (int i = 2; i + 1 < argc; i += 2) {
    const std::string k = argv[i], v = argv[i + 1];
    if (k == "--mode") o.mode = v; else if (k == "--design") o.design = v; else if (k == "--events") o.events = std::atoi(v.c_str());
    else if (k == "--repeat") o.repeat = std::atoi(v.c_str()); else if (k == "--k") o.K = std::atoi(v.c_str());
    else if (k == "--sort") o.sort = std::atoi(v.c_str()); else if (k == "--json") o.json = v;
    else if (k == "--skip") o.skip = std::atoi(v.c_str());
    else { std::fprintf(stderr, "unknown option %s\n", k.c_str()); return 1; }
  }
  Tables tb; buildTables(tb); Geo geo; buildGeo(geo);
  // --- inputs
  std::vector<Track> roots, stepsE, stepsG; long events = 0, unplaced = 0, recSteps = 0, kinds[5] = {}, reentries = 0;
  double recEdepSens = 0;
  const bool stepsMode = o.mode == "steps";
  int fileIndex = -1;
  for (const std::string& tf : globs(o.dir + "/tracks_*.bin")) {
    if (++fileIndex < o.skip) continue;   // one event per file in the record: --skip leaves out the first files
    if (events >= o.events) break;
    const std::string key = tf.substr(tf.rfind("tracks_") + 7);
    std::vector<TrackRec> T = readAll<TrackRec>(tf);
    std::map<int, int> evs; for (auto& r : T) evs[r.event] = 1;
    const int fileEvents = int(evs.size()); if (!fileEvents) continue;
    // names: volume id -> material, for the recorded deposit in sensitive material
    std::vector<int> volSens; { FILE* fp = std::fopen((o.dir + "/names_" + key.substr(0, key.size() - 4) + ".txt").c_str(), "r"); char b[512];
      while (fp && std::fgets(b, sizeof b, fp)) { char v[256], m[256]; int id; if (std::sscanf(b, "V %d %255s %255s", &id, v, m) == 3) { if (int(volSens.size()) <= id) volSens.resize(id + 1, 0); volSens[id] = !std::strcmp(m, "Silicon") || !std::strcmp(m, "Polystyrene"); } }
      if (fp) std::fclose(fp); }
    std::vector<StepRec> S = readAll<StepRec>(o.dir + "/steps_" + key);
    recSteps += long(S.size());
    for (auto& s : S) if (s.volume >= 0 && s.volume < int(volSens.size()) && volSens[s.volume]) recEdepSens += s.edep;
    // stream identity from the record file (one event each) and the recorded track: the same in every batch and partition
    const unsigned fileKey = hash3(unsigned(fileIndex), 77u, 1u);
    if (stepsMode) {
      for (auto& s : S) {
        if (s.pdg != 22 && std::abs(s.pdg) != 11) continue;
        Track t{}; for (int k = 0; k < 3; ++k) { t.x[k] = s.pre[k]; t.u[k] = s.dir0[k]; }
        t.t = s.pre[3]; t.e = s.e0; t.pdg = s.pdg; t.fresh = s.step == 1; t.root = s.track;
        t.key = hash3(fileKey, unsigned(s.track), unsigned(s.step));
        if (t.e <= 0 || !placeHost(geo, t)) { ++unplaced; continue; }
        (s.pdg == 22 ? stepsG : stepsE).push_back(t);
      }
    } else {
      std::map<std::pair<int, int>, int> entered;  // a track that comes back into a region is a continuation, not a root
      for (auto& r : T) {
        if (r.kind < 0 || r.kind > 4) continue; ++kinds[r.kind];
        if (r.kind != 1 && r.kind != 2) continue;
        if (r.kind == 2 && entered[{r.event, r.track}]++) { ++reentries; continue; }
        Track t{}; for (int k = 0; k < 3; ++k) { t.x[k] = r.x[k]; t.u[k] = r.dir[k]; }
        t.t = r.time; t.e = r.ekin; t.pdg = r.pdg; t.fresh = 1; t.root = int(hash3(fileKey, unsigned(r.track), 3u) & 0x7fffffffu);
        t.key = hash3(fileKey, unsigned(r.track), unsigned(r.kind));
        if (t.e <= 0 || !placeHost(geo, t)) { ++unplaced; continue; }
        roots.push_back(t);
      }
    }
    events += fileEvents;
  }
  if (!events) { std::fprintf(stderr, "no records in %s\n", o.dir.c_str()); return 1; }
  if (const char* m = std::getenv("G5_MAXROOTS")) if (roots.size() > size_t(std::atol(m))) roots.resize(std::atol(m));
  // --- device
  int dev = 0; cudaDeviceProp prop; CK(cudaGetDeviceProperties(&prop, dev));
  Tables* dTb; Geo* dGeo; CK(cudaMalloc(&dTb, sizeof(Tables))); CK(cudaMalloc(&dGeo, sizeof(Geo)));
  CK(cudaMemcpy(dTb, &tb, sizeof(Tables), cudaMemcpyHostToDevice)); CK(cudaMemcpy(dGeo, &geo, sizeof(Geo), cudaMemcpyHostToDevice));
  const unsigned cellMask = (1u << 24) - 1; double* dCells; CK(cudaMalloc(&dCells, sizeof(double) * (cellMask + 1ull)));
  const unsigned long long capTruth = 1ull << 26; int4* dTruth; CK(cudaMalloc(&dTruth, sizeof(int4) * capTruth));
  unsigned long long *dCounts, *dNTruth, *dNOrd; CK(cudaMalloc(&dCounts, 8 * cCounts)); CK(cudaMalloc(&dNTruth, 8)); CK(cudaMalloc(&dNOrd, 8));
  unsigned* dCtl; CK(cudaMalloc(&dCtl, 64));  // 0 ne, 1 ng, 2 lost, 3/4 spills (64 bit), 5 nextRoot, 6 nover
  Ctx c{dTb, dGeo, dCells, cellMask, nullptr, dNOrd, 0, dTruth, dNTruth, capTruth, dCounts, 0};
  std::vector<double> ms; std::vector<unsigned long long> counts(cCounts);
  unsigned lost = 0; unsigned long long spills = 0, truthN = 0; double cellSum = 0; long launches = 0;
  auto reset = [&]() { CK(cudaMemset(dCounts, 0, 8 * cCounts)); CK(cudaMemset(dNTruth, 0, 8)); CK(cudaMemset(dCtl, 0, 64)); CK(cudaMemset(dCells, 0, sizeof(double) * (cellMask + 1ull))); };
  cudaEvent_t a, b; CK(cudaEventCreate(&a)); CK(cudaEventCreate(&b));
  // per repetition: its own time, its own counters, its own rate; losses summed over repetitions
  std::vector<double> rates; std::vector<unsigned long long> repSteps; unsigned lostAll = 0;
  unsigned long long cappedAll = 0; bool repsDiffer = false; std::vector<unsigned long long> firstRep;
  auto rep = [&](float t) {
    std::vector<unsigned long long> cn(cCounts); CK(cudaMemcpy(cn.data(), dCounts, 8 * cCounts, cudaMemcpyDeviceToHost));
    unsigned ct[16]; CK(cudaMemcpy(ct, dCtl, 64, cudaMemcpyDeviceToHost));
    const unsigned long long st = cn[cStepsE] + cn[cStepsG];
    ms.push_back(t); rates.push_back(st / (t * 1e-3)); repSteps.push_back(st); lostAll += ct[2]; cappedAll += cn[cCapped];
    // every physics counter (not the time) has to be the same in every repetition
    std::vector<unsigned long long> phys(cn.begin(), cn.begin() + cSpills);
    if (firstRep.empty()) firstRep = phys; else if (phys != firstRep) repsDiffer = true;
  };
  if (stepsMode) {
    Track *dE, *dG; CK(cudaMalloc(&dE, sizeof(Track) * std::max<size_t>(1, stepsE.size()))); CK(cudaMalloc(&dG, sizeof(Track) * std::max<size_t>(1, stepsG.size())));
    CK(cudaMemcpy(dE, stepsE.data(), sizeof(Track) * stepsE.size(), cudaMemcpyHostToDevice)); CK(cudaMemcpy(dG, stepsG.data(), sizeof(Track) * stepsG.size(), cudaMemcpyHostToDevice));
    for (int r = 0; r < o.repeat + 1; ++r) {
      reset(); CK(cudaEventRecord(a));
      if (stepsE.size()) kSteps<0><<<(stepsE.size() + 127) / 128, 128>>>(c, dE, int(stepsE.size()));
      if (stepsG.size()) kSteps<1><<<(stepsG.size() + 127) / 128, 128>>>(c, dG, int(stepsG.size()));
      CK(cudaEventRecord(b)); CK(cudaEventSynchronize(b)); CK(cudaGetLastError());
      float t; CK(cudaEventElapsedTime(&t, a, b)); if (r) rep(t);  // the first run warms up
    }
  } else if (o.design == "queue") {
    const size_t cap = roots.size() * 4 + (1u << 22);
    Track *q[2][2]; for (auto& x : q) for (auto& y : x) CK(cudaMalloc(&y, sizeof(Track) * cap));  // [type e/g][cur/next]
    unsigned *dKey[2], *dIdx[2]; for (int k = 0; k < 2; ++k) { CK(cudaMalloc(&dKey[k], 4 * cap)); CK(cudaMalloc(&dIdx[k], 4 * cap)); }
    void* tmp = nullptr; size_t tmpB = 0; cub::DeviceRadixSort::SortPairs(tmp, tmpB, dKey[0], dKey[1], dIdx[0], dIdx[1], int(cap)); CK(cudaMalloc(&tmp, tmpB));
    std::vector<Track> re, rg; for (auto& t : roots) (t.pdg == 22 ? rg : re).push_back(t);
    for (int r = 0; r < o.repeat + 1; ++r) {
      reset();
      CK(cudaMemcpy(q[0][0], re.data(), sizeof(Track) * re.size(), cudaMemcpyHostToDevice));
      CK(cudaMemcpy(q[1][0], rg.data(), sizeof(Track) * rg.size(), cudaMemcpyHostToDevice));
      unsigned n[2] = {unsigned(re.size()), unsigned(rg.size())}; int cur = 0; long it = 0;
      CK(cudaDeviceSynchronize()); CK(cudaEventRecord(a));
      while (n[0] + n[1]) {
        CK(cudaMemsetAsync(dCtl, 0, 8));
        if (o.sort && it % o.sort == 0) for (int ty = 0; ty < 2; ++ty) if (n[ty] > 1024) {
          kSortKeys<<<(n[ty] + 255) / 256, 256>>>(q[ty][cur], n[ty], dGeo, dKey[0], dIdx[0]);
          cub::DeviceRadixSort::SortPairs(tmp, tmpB, dKey[0], dKey[1], dIdx[0], dIdx[1], int(n[ty]), 0, 13);
          kGather<<<(n[ty] + 255) / 256, 256>>>(q[ty][cur], q[ty][1 - cur], dIdx[1], n[ty]);
          std::swap(q[ty][cur], q[ty][1 - cur]);
        }
        PushQ push{q[0][1 - cur], q[1][1 - cur], dCtl + 0, dCtl + 1, unsigned(cap), dCtl + 2};
        if (n[0]) kQueue<0><<<(n[0] + 127) / 128, 128>>>(c, q[0][cur], n[0], push, o.K);
        if (n[1]) kQueue<1><<<(n[1] + 127) / 128, 128>>>(c, q[1][cur], n[1], push, o.K);
        launches += (n[0] > 0) + (n[1] > 0);
        CK(cudaMemcpy(n, dCtl, 8, cudaMemcpyDeviceToHost));
        n[0] = std::min<unsigned>(n[0], cap); n[1] = std::min<unsigned>(n[1], cap);
        for (int ty = 0; ty < 2; ++ty) std::swap(q[ty][0], q[ty][1]);
        cur = 0; ++it;
      }
      CK(cudaEventRecord(b)); CK(cudaEventSynchronize(b)); CK(cudaGetLastError());
      float t; CK(cudaEventElapsedTime(&t, a, b)); if (r) rep(t);
    }
    launches /= (o.repeat + 1);
  } else {
    const int fill = o.design == "warpfill", C = 1024;
    int perSm = 0; CK(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&perSm, kWarp, 32 * kWpb, 0));
    const int blocks = std::max(1, perSm) * prop.multiProcessorCount;
    Track *dStacks, *dRoots, *dOver; const unsigned capOver = 1u << 22;
    CK(cudaMalloc(&dStacks, sizeof(Track) * size_t(blocks) * kWpb * C)); CK(cudaMalloc(&dOver, sizeof(Track) * capOver));
    CK(cudaMalloc(&dRoots, sizeof(Track) * std::max<size_t>(capOver, roots.size())));
    std::vector<Track> rs = roots; std::stable_sort(rs.begin(), rs.end(), [](const Track& x, const Track& y) { return x.e > y.e; });  // large showers first
    std::fprintf(stderr, "warp design: %d blocks of %d warps (%d per SM)\n", blocks, kWpb, perSm);
    for (int r = 0; r < o.repeat + 1; ++r) {
      reset(); CK(cudaMemcpy(dRoots, rs.data(), sizeof(Track) * rs.size(), cudaMemcpyHostToDevice));
      unsigned n = unsigned(rs.size());
      CK(cudaDeviceSynchronize()); CK(cudaEventRecord(a));
      while (n) {
        CK(cudaMemsetAsync(dCtl + 5, 0, 8));
        kWarp<<<blocks, 32 * kWpb>>>(c, dRoots, n, dCtl + 5, dStacks, C, dOver, dCtl + 6, capOver, dCtl + 2, fill);
        ++launches;
        CK(cudaMemcpy(&n, dCtl + 6, 4, cudaMemcpyDeviceToHost)); n = std::min(n, capOver);
        if (n) CK(cudaMemcpy(dRoots, dOver, sizeof(Track) * n, cudaMemcpyDeviceToDevice));
      }
      CK(cudaEventRecord(b)); CK(cudaEventSynchronize(b)); CK(cudaGetLastError());
      float t; CK(cudaEventElapsedTime(&t, a, b)); if (r) rep(t);
    }
    launches /= (o.repeat + 1);
  }
  CK(cudaMemcpy(counts.data(), dCounts, 8 * cCounts, cudaMemcpyDeviceToHost));
  unsigned ctl[16]; CK(cudaMemcpy(ctl, dCtl, 64, cudaMemcpyDeviceToHost)); lost = ctl[2]; spills = counts[cSpills];
  CK(cudaMemcpy(&truthN, dNTruth, 8, cudaMemcpyDeviceToHost));
  { std::vector<double> cells(cellMask + 1ull); CK(cudaMemcpy(cells.data(), dCells, sizeof(double) * cells.size(), cudaMemcpyDeviceToHost)); for (double x : cells) cellSum += x; }
  std::sort(ms.begin(), ms.end()); const double med = ms[ms.size() / 2];
  std::vector<double> rs = rates; std::sort(rs.begin(), rs.end());
  const unsigned long long stMin = *std::min_element(repSteps.begin(), repSteps.end()), stMax = *std::max_element(repSteps.begin(), repSteps.end());
  const unsigned long long steps = counts[cStepsE] + counts[cStepsG];
  const char* lim[kLimits] = {"ioni", "brem", "annih", "stepfn", "msc", "user", "range", "geom", "phot", "compt", "conv", "rayl", "late"};
  std::string js = "{\n";
  char buf[512];
  auto add = [&](const char* k, double v, const char* f = "%.6g") { char nb[600]; std::snprintf(nb, sizeof nb, "  \"%s\": ", k); js += nb; std::snprintf(nb, sizeof nb, f, v); js += nb; js += ",\n"; };
  js += "  \"device\": \"" + std::string(prop.name) + "\",\n  \"mode\": \"" + o.mode + "\",\n  \"design\": \"" + (stepsMode ? std::string("steps") : o.design) + "\",\n";
  add("events", events, "%.0f"); add("skip", o.skip, "%.0f"); add("K", o.K, "%.0f"); add("sort_every", o.sort, "%.0f"); add("repeats", double(ms.size()), "%.0f");
  add("recorded_steps", recSteps, "%.0f"); add("recorded_sensitive_edep_MeV", recEdepSens);
  add("inputs", double(stepsMode ? stepsE.size() + stepsG.size() : roots.size()), "%.0f"); add("unplaced_inputs", unplaced, "%.0f"); add("reentries_skipped", reentries, "%.0f");
  for (int k = 0; k < 5; ++k) { std::snprintf(buf, sizeof buf, "track_kind_%d", k); add(buf, kinds[k], "%.0f"); }
  add("ms_median", med); add("ms_min", ms.front()); add("ms_max", ms.back());
  add("steps_e", counts[cStepsE], "%.0f"); add("steps_gamma", counts[cStepsG], "%.0f"); add("planes_walked", counts[cPlanes], "%.0f");
  add("secondaries_e", counts[cSecE], "%.0f"); add("secondaries_gamma", counts[cSecG], "%.0f"); add("dropped", counts[cDropped], "%.0f");
  add("left_stacks", counts[cLeft], "%.0f"); add("late", counts[cLate], "%.0f"); add("stopped", counts[cStopped], "%.0f"); add("draws", counts[cDraws], "%.0f"); add("capped", counts[cCapped], "%.0f");
  for (int k = 0; k < kLimits; ++k) { std::snprintf(buf, sizeof buf, "limit_%s", lim[k]); add(buf, counts[k], "%.0f"); }
  add("truth_records", double(truthN), "%.0f"); add("lost_tracks", lost, "%.0f"); add("spills", double(spills), "%.0f"); add("launches", double(launches), "%.0f");
  add("scored_edep_MeV", cellSum); add("deposited_MeV", counts[cEdep] * 1e-6); add("left_or_cut_MeV", counts[cEout] * 1e-6);
  { double e0 = 0, me = 0; for (auto& t : roots) { e0 += t.e; if (t.pdg == -11) me += 2 * kMe; } add("root_energy_MeV", e0); add("root_energy_plus_positron_mass_MeV", e0 + me); }
  add("steps_per_s", rs[rs.size() / 2]); add("steps_per_s_min", rs.front()); add("steps_per_s_max", rs.back());
  add("steps_min_over_repeats", double(stMin), "%.0f"); add("steps_max_over_repeats", double(stMax), "%.0f"); add("lost_all_repeats", lostAll, "%.0f");
  add("capped_all_repeats", double(cappedAll), "%.0f"); add("repeats_differ", repsDiffer ? 1 : 0, "%.0f");
  add("gpu_ms_per_event", med / events);
  js += "  \"node_ms_per_event_4gpu\": "; std::snprintf(buf, sizeof buf, "%.6g\n}\n", med / events / 4.0); js += buf;
  std::fputs(js.c_str(), stdout);
  if (!o.json.empty()) { FILE* f = std::fopen(o.json.c_str(), "w"); if (f) { std::fputs(js.c_str(), f); std::fclose(f); } }
  return (lostAll || cappedAll) ? 3 : repsDiffer ? 4 : 0;
}
