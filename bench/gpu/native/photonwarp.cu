// Opt-in photon kernel for the fresh columnar delivery experiment.
// Unset G5_PHOTON_WARP keeps the control graph in the same executable.
#include <cstring>
#define G5_PHOTON_WARP_BUILD
#include "fresh_columns.cu"
