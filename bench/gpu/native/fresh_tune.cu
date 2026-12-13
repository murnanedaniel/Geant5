#include <csignal>
#include <execinfo.h>
#include <unistd.h>
namespace {
void traceFailure(int sig) {
  void* frames[48];
  int size=backtrace(frames,48);
  backtrace_symbols_fd(frames,size,STDERR_FILENO);
  _exit(128+sig);
}
}
#define G5_FRESH_TUNE
#include "fresh_delivery.cu"
