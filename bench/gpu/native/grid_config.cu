// Pass the launch descriptor by reference to grid-constant storage.
// The model interface gets its own shallow descriptor, never a const cast.
#define G5_GRID_CONFIG
#include "refill.cu"
