// The indexed flight and charged placement query use one compact frame
// and offset. Reuse the unmodified frontier check on every charged entry.
#define G5_BRANCH_FACES
#define G5_SHAPE_CACHE
#include "refill.cu"
