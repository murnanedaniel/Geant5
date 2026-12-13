// Vary the number of active A100s without changing the input or the
// part boundaries. Use the same flight and output kernels in all trials.
#include <atomic>
#include <sys/resource.h>
#define G5_REFILL_SCALE
#include "long_fit.cu"
