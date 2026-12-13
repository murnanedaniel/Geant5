// Lower-memory variant. Only the original input index crosses
// the boundary between kernels. Both costs remain in the clock.
#define G5_BREM_REPLAY
#include "brem_wave.cu"
