#pragma once
#include <cmath>
namespace g5c {
#ifdef G5_PAIRED_WORDS
__device__ __constant__ int pairedWords;
__device__ int invalidPair;

// The upper 27 and lower 26 bits are exactly representable. Multiplying
// by powers of two is exact here, as is adding the half unit to the low
// part. Both forms round only once at the final sum, with the same ties.
__device__ __forceinline__ double pairValue(unsigned x,unsigned y) {
  double hi=double(int(x>>5));
  double lo=double(int(y>>6));
  return hi*0x1p-27 + (lo+0.5)*0x1p-53;
}
// Keep the dynamic array index out of the timed code path so that
// ptxas can hold the paired words in registers across two calls.
__device__ __noinline__ double indexedValue(unsigned i,unsigned x0,unsigned x1,
                                           unsigned x2,unsigned x3) {
  unsigned words[4]={x0,x1,x2,x3};
  const unsigned long long hi=words[i]>>5,lo=words[i+1]>>6;
  return ((hi<<26)+lo+0.5)*(1.0/9007199254740992.0);
}
#endif
// Philox4x32-10, counter based: key = track key, counter = (ctr, root). Each block gives two doubles of 53 bits.
struct Rng {
  unsigned k0, k1, c0, c1, n;
  unsigned b[4];
  int draws;
  __device__ void block() {
    unsigned x0 = c0, x1 = c1, x2 = 0x9E3779B9u, x3 = 0, kk0 = k0, kk1 = k1;
#pragma unroll
    for (int r = 0; r < 10; ++r) {
      const unsigned long long p0 = 0xD2511F53ull * x0, p1 = 0xCD9E8D57ull * x2;
      const unsigned y0 = unsigned(p1 >> 32) ^ x1 ^ kk0, y1 = unsigned(p1), y2 = unsigned(p0 >> 32) ^ x3 ^ kk1, y3 = unsigned(p0);
      x0 = y0; x1 = y1; x2 = y2; x3 = y3; kk0 += 0x9E3779B9u; kk1 += 0xBB67AE85u;
    }
    b[0] = x0; b[1] = x1; b[2] = x2; b[3] = x3; ++c0; n = 0;
  }
  __device__ double u() {
    if (n >= 4) block();
#ifdef G5_PAIRED_WORDS
    unsigned i=n;
    n+=2;
    ++draws;
    double value=pairValue(i ? b[2] : b[0],i ? b[3] : b[1]);
    if (pairedWords) return value;
    double ref=indexedValue(i,b[0],b[1],b[2],b[3]);
    if (__double_as_longlong(ref)!=__double_as_longlong(value)) atomicOr(&invalidPair,1);
    return ref;
#else
    const unsigned long long hi = b[n] >> 5, lo = b[n + 1] >> 6;
    n += 2; ++draws;
    return ((hi << 26) + lo + 0.5) * (1.0 / 9007199254740992.0);
#endif
  }
  __device__ double gauss() {  // Box-Muller, one value per call as CLHEP's RandGaussQ uses one draw: two draws here
    const double r = sqrt(-2.0 * log(u()));
    return r * cospi(2.0 * u());
  }
  __device__ int poisson(double mean) {
    if (mean > 16.0) { const double v = mean + sqrt(mean) * gauss(); return v < 0 ? 0 : int(v + 0.5); }
    const double lim = exp(-mean); double p = u(); int k = 0;
    while (p > lim) { p *= u(); ++k; }
    return k;
  }
};
__device__ inline void rotateUz(double* v, const double* n) {  // v given in the frame of n, as CLHEP rotateUz
  const double u1 = n[0], u2 = n[1], u3 = n[2], up = u1 * u1 + u2 * u2;
  if (up > 0) {
    const double s = sqrt(up), px = v[0], py = v[1], pz = v[2];
    v[0] = (u1 * u3 * px - u2 * py) / s + u1 * pz;
    v[1] = (u2 * u3 * px + u1 * py) / s + u2 * pz;
    v[2] = -s * px + u3 * pz;
  } else if (u3 < 0) { v[0] = -v[0]; v[2] = -v[2]; }
}
 }
