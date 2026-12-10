#pragma once
#include <cstddef>

namespace {
  // Fused multiply-add instructions in the code of one library: VEX or EVEX prefix, opcode map 0F38, operand prefix 66,
  // opcode 96 to 9F, A6 to AF or B6 to BF. Data that looks like one would stop the run as well, which is the safe side.
  inline long fused(const unsigned char* p, size_t n) {
    auto op = [](unsigned char c) { const int l = c & 15, u = c >> 4; return (u == 9 || u == 10 || u == 11) && l >= 6; };
    long k = 0;
    for (size_t i = 0; i + 6 < n; ++i) {
      if (p[i] == 0xC4) k += (p[i + 1] & 31) == 2 && (p[i + 2] & 3) == 1 && op(p[i + 3]);
      else if (p[i] == 0x62) k += (p[i + 1] & 15) == 2 && (p[i + 2] & 7) == 5 && op(p[i + 4]);
    }
    return k;
  }
}  // namespace
