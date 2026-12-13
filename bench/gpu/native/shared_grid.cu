// Use out-of-line physics calls shared by the ordinary and cooperative
// kernels. Keep the same data, arithmetic flags, and exact comparator.
#define G5_SHARED_PHYSICS
#include "cooperative.cu"
