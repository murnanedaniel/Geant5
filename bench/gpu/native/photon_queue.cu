// Only the tiled graph uses the compressed photon queues. Mode zero
// still stores the original Particle and updates planes per collision.
#include <cstddef>
#define G5_PHOTON_QUEUE
#include "refill.cu"
