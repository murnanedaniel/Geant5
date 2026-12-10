// Two values per instruction in the scattering angle and in the fluctuation loop (X37, docs/benchmarks/short_tests.md).
// A model of the work, not the code of Geant4: the exponentials and logarithms that one sampled angle needs, with the dependencies
// between them, once one after the other with G4Exp and G4Log, and once with the independent ones in pairs. The pairs do the same
// operations in the same order on two doubles at a time (SSE2, as the build). Every result is compared bit by bit.
//   g++ -O3 -march=x86-64 -mtune=generic -std=c++20 -pthread -I<geant4 include> pair_replay.cpp -o pair_replay && ./pair_replay <threads> <calls per thread>
#include <G4Exp.hh>
#include <G4Log.hh>

#include <emmintrin.h>

#include <algorithm>
#include <barrier>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <thread>
#include <vector>

namespace {
  using V = __m128d;
  inline V k(double c) { return _mm_set1_pd(c); }
  inline V blend(V m, V a, V b) { return _mm_or_pd(_mm_and_pd(m, a), _mm_andnot_pd(m, b)); }

  // exp of two values: Cephes rational form, constants of G4Exp.hh
  inline V exp2(V in) {
    using namespace G4ExpConsts;
    const V t = _mm_add_pd(_mm_mul_pd(k(LOG2E), in), k(0.5));
    __m128i n = _mm_cvttpd_epi32(t);
    const __m128 f = _mm_cvtpd_ps(t);   // the sign is taken from the float, as in G4Exp
    n = _mm_sub_epi32(n, _mm_srli_epi32(_mm_castps_si128(f), 31));
    const V px = _mm_cvtepi32_pd(n);
    V x = _mm_sub_pd(in, _mm_mul_pd(px, k(6.93145751953125E-1)));
    x = _mm_sub_pd(x, _mm_mul_pd(px, k(1.42860682030941723212E-6)));
    const V xx = _mm_mul_pd(x, x);
    V p = _mm_add_pd(_mm_mul_pd(k(PX1exp), xx), k(PX2exp));
    p = _mm_mul_pd(_mm_add_pd(_mm_mul_pd(p, xx), k(PX3exp)), x);
    V q = _mm_add_pd(_mm_mul_pd(k(QX1exp), xx), k(QX2exp));
    q = _mm_add_pd(_mm_mul_pd(q, xx), k(QX3exp));
    q = _mm_add_pd(_mm_mul_pd(q, xx), k(QX4exp));
    V r = _mm_div_pd(p, _mm_sub_pd(q, p));
    r = _mm_add_pd(k(1.), _mm_mul_pd(k(2.), r));
    const __m128i e = _mm_slli_epi64(_mm_unpacklo_epi32(_mm_add_epi32(n, _mm_set1_epi32(1023)), _mm_setzero_si128()), 52);
    r = _mm_mul_pd(r, _mm_castsi128_pd(e));
    r = blend(_mm_cmpgt_pd(in, k(EXP_LIMIT)), k(std::numeric_limits<double>::infinity()), r);
    return _mm_andnot_pd(_mm_cmplt_pd(in, k(-EXP_LIMIT)), r);
  }

  // log of two positive values: Cephes rational form
  inline V log2(V in) {
    const __m128i b = _mm_castpd_si128(in);
    const __m128i e = _mm_shuffle_epi32(_mm_srli_epi64(b, 52), _MM_SHUFFLE(3, 1, 2, 0));
    V fe = _mm_cvtepi32_pd(_mm_sub_epi32(e, _mm_set1_epi32(1023)));
    V x = _mm_or_pd(_mm_and_pd(in, _mm_castsi128_pd(_mm_set1_epi64x(0x800FFFFFFFFFFFFFLL))), k(0.5));
    const V big = _mm_cmpgt_pd(x, k(G4LogConsts::SQRTH));
    fe = _mm_add_pd(fe, _mm_and_pd(big, k(1.)));
    x = _mm_add_pd(x, _mm_andnot_pd(big, x));
    x = _mm_sub_pd(x, k(1.));
    static constexpr double P[] = {1.01875663804580931796E-4, 4.97494994976747001425E-1, 4.70579119878881725854E0,
                                   1.44989225341610930846E1, 1.79368678507819816313E1, 7.70838733755885391666E0};
    static constexpr double Q[] = {1.12873587189167450590E1, 4.52279145837532221105E1, 8.29875266912776603211E1,
                                   7.11544750618563894466E1, 2.31251620126765340583E1};
    V p = k(P[0]), q = _mm_add_pd(x, k(Q[0]));
    for (int i = 1; i < 6; ++i) p = _mm_add_pd(_mm_mul_pd(p, x), k(P[i]));
    for (int i = 1; i < 5; ++i) q = _mm_add_pd(_mm_mul_pd(q, x), k(Q[i]));
    const V x2 = _mm_mul_pd(x, x);
    V r = _mm_div_pd(_mm_mul_pd(_mm_mul_pd(p, x), x2), q);
    r = _mm_sub_pd(r, _mm_mul_pd(fe, k(2.121944400546905827679e-4)));
    r = _mm_sub_pd(r, _mm_mul_pd(k(0.5), x2));
    r = _mm_add_pd(x, r);
    return _mm_add_pd(r, _mm_mul_pd(fe, k(0.693359375)));
  }
  inline void pexp(double a, double b, double& ra, double& rb) { const V r = exp2(_mm_set_pd(b, a)); ra = _mm_cvtsd_f64(r); rb = _mm_cvtsd_f64(_mm_unpackhi_pd(r, r)); }
  inline void plog(double a, double b, double& ra, double& rb) { const V r = log2(_mm_set_pd(b, a)); ra = _mm_cvtsd_f64(r); rb = _mm_cvtsd_f64(_mm_unpackhi_pd(r, r)); }

  struct In { double tau, y, l, u0, u1; };   // path over mean free path, path and mean free path over radiation length, two random numbers
  struct Out { double v[9]; };

  template <bool pair> __attribute__((noinline)) void angle(const In& in, Out& o) {
    double lt, ly, m1 = 1 - in.tau, m2 = 1 - 2.5 * in.tau, lb, lx, eb, ex;
    if (pair) plog(in.tau, in.y, lt, ly); else { ly = G4Log(in.y); lt = G4Log(in.tau); }
    if (in.tau >= 0.01) {
      if (pair) pexp(-in.tau, -2.5 * in.tau, m1, m2); else { m1 = G4Exp(-in.tau); m2 = G4Exp(-2.5 * in.tau); }
    }
    const double t0 = std::min(0.5, 0.05 * std::sqrt(in.y) * (1 + 0.038 * ly)), x = t0 * t0 * (1 - t0 * t0 / 12);
    const double u = G4Exp(lt / 6), ll = G4Log(in.l);
    const double xsi = std::max(1.9, 2.3 + u * (0.1 - 0.2 * u) + 0.02 * ll), c = std::abs(xsi - 2) < 0.001 ? 2.001 : xsi, c1 = c - 1;
    const double ea = G4Exp(-xsi), b1 = 2 + (c - xsi) * x, bx = c * x;
    if (pair) { plog(b1, bx, lb, lx); pexp(lb * c1, lx * c1, eb, ex); } else { eb = G4Exp(G4Log(b1) * c1); ex = G4Exp(G4Log(bx) * c1); }
    const double d = ex / eb;
    const double last = in.u0 < 0.9 ? 1 + G4Log(ea + in.u1 * (1 - ea)) * x : 1 + x * (c - xsi - c * G4Exp(-G4Log((1 - d) * in.u1 + d) / c1));
    o = {{m1, m2, t0, u, xsi, ea, d, last, ll}};
  }

  template <bool pair> __attribute__((noinline)) double ionise(const double* r, int n, double w, double w3) {
    double loss = 0;
    int i = 0;
    if (pair) {
      const V one = k(1.), vw = k(w), v3 = k(w3);
      for (; i + 1 < n; i += 2) {
        const V q = _mm_div_pd(v3, _mm_sub_pd(one, _mm_mul_pd(vw, _mm_loadu_pd(r + i))));
        loss += _mm_cvtsd_f64(q);
        loss += _mm_cvtsd_f64(_mm_unpackhi_pd(q, q));
      }
    }
    for (; i < n; ++i) loss += w3 / (1. - w * r[i]);
    return loss;
  }

  struct Rng { std::uint64_t s; double operator()() { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return double(s >> 11) * 0x1p-53 + 0x1p-60; } };
  double now() { return std::chrono::duration<double, std::nano>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
  bool same(const void* a, const void* b, std::size_t n) { return std::memcmp(a, b, n) == 0; }
}  // namespace

int main(int argc, char** argv) {
  const int threads = argc > 1 ? std::atoi(argv[1]) : 1;
  const long calls = argc > 2 ? std::atol(argv[2]) : 1000000;
  if (threads < 1 || calls < 1) { std::fprintf(stderr, "usage: pair_replay <threads> <calls per thread>, both at least 1\n"); return 2; }
  constexpr int kBlock = 1024, kKinds = 2, kLens = 6, lens[kLens] = {1, 2, 4, 8, 16, 32};
  std::barrier sync(threads);
  struct Res { double t[kKinds][2] = {}, g[kLens][2] = {}; long bad = 0, badpair = 0; };
  std::vector<Res> res(threads);
  std::vector<std::thread> pool;
  for (int id = 0; id < threads; ++id)
    pool.emplace_back([&, id] {
      Res& r = res[id];
      Rng u{88172645463325252ULL + 7919ULL * id};
      std::vector<In> in(kBlock);
      std::vector<Out> a(kBlock), b(kBlock);
      // the pair functions over their whole range
      for (long i = 0; i < calls; ++i) {
        const double p = 1420 * (u() - 0.5), q = 4 * (u() - 0.5), s = std::exp(1000 * (u() - 0.5)), t = 2 * u();
        double x, y;
        pexp(p, q, x, y); const double ep = G4Exp(p), eq = G4Exp(q);
        r.badpair += !same(&x, &ep, 8) + !same(&y, &eq, 8);
        plog(s, t, x, y); const double ls = G4Log(s), lt = G4Log(t);
        r.badpair += !same(&x, &ls, 8) + !same(&y, &lt, 8);
      }
      for (int kind = 0; kind < kKinds; ++kind)
        for (long done = 0; done < calls; done += kBlock) {
          for (In& i : in) {   // kind 0: tau of 1e-6 to 1e-2, kind 1: 1e-2 to 1
            i.tau = kind ? std::pow(10., -2 * u()) : std::pow(10., -2 - 4 * u());
            i.l = std::pow(10., 4 * u() - 2); i.y = i.tau * i.l; i.u0 = u(); i.u1 = u();
          }
          const bool first = (done / kBlock) & 1;
          if (done == 0) sync.arrive_and_wait();
          for (int s = 0; s < 2; ++s) {
            const double t0 = now();
            if (bool(s) == first) for (int i = 0; i < kBlock; ++i) angle<false>(in[i], a[i]);
            else for (int i = 0; i < kBlock; ++i) angle<true>(in[i], b[i]);
            r.t[kind][bool(s) == first ? 0 : 1] += now() - t0;
          }
          for (int i = 0; i < kBlock; ++i) r.bad += !same(&a[i], &b[i], sizeof(Out));
        }
      std::vector<double> x(kBlock * 32);
      double sa[kBlock], sb[kBlock];
      for (int l = 0; l < kLens; ++l)
        for (long done = 0; done < calls; done += kBlock) {
          for (double& v : x) v = u();
          const double w = u(), w3 = 1e-5 * (1 + u());
          const bool first = (done / kBlock) & 1;
          for (int s = 0; s < 2; ++s) {
            const double t0 = now();
            if (bool(s) == first) for (int i = 0; i < kBlock; ++i) sa[i] = ionise<false>(&x[32 * i], lens[l], w, w3);
            else for (int i = 0; i < kBlock; ++i) sb[i] = ionise<true>(&x[32 * i], lens[l], w, w3);
            r.g[l][bool(s) == first ? 0 : 1] += now() - t0;
          }
          r.bad += !same(sa, sb, sizeof sa);
        }
    });
  for (std::thread& t : pool) t.join();
  long bad = 0, badpair = 0;
  Res sum;
  for (const Res& r : res) {
    bad += r.bad; badpair += r.badpair;
    for (int s = 0; s < 2; ++s) {
      for (int i = 0; i < kKinds; ++i) sum.t[i][s] += r.t[i][s];
      for (int i = 0; i < kLens; ++i) sum.g[i][s] += r.g[i][s];
    }
  }
  const double n = double(threads) * ((calls + kBlock - 1) / kBlock * kBlock);
  std::printf("threads %d, calls per thread and case %ld, pair functions: %ld of %.3g values differ, results: %ld differ\n", threads, calls, badpair, 4. * calls * threads, bad);
  // 3.04 million e- and e+ steps per event, 122.2 node-ms per event, 256 threads: the most that the difference can save
  const double share = 100 * 3.04e6 / (122.2e6 * 256);
  for (int i = 0; i < kKinds; ++i)
    std::printf("angle, tau %s 0.01: %.1f ns one by one, %.1f ns in pairs, at most %.2f%% of the time of an event\n", i ? "above" : "below", sum.t[i][0] / n, sum.t[i][1] / n, share * (sum.t[i][0] - sum.t[i][1]) / n);
  for (int i = 0; i < kLens; ++i)
    std::printf("ionisation, %2d numbers: %.1f ns one by one, %.1f ns in pairs, at most %.2f%%\n", lens[i], sum.g[i][0] / n, sum.g[i][1] / n, share * (sum.g[i][0] - sum.g[i][1]) / n);
  return bad || badpair;
}
