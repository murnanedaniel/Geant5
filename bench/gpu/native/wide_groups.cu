// A separate, higher-memory experiment for 80 GB A100s only.
#include <atomic>
#include <sys/resource.h>
#define G5_WIDE_GROUPS
#include "refill.cu"
