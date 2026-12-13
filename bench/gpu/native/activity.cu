// Timings with CUPTI enabled are for attribution only. Collect the first
// scored pass between two complete activity flushes.
#include <cupti.h>
#include <atomic>
#include <cstdio>
#include <mutex>
#include <cstdlib>
#include <stdexcept>
#include <string>
namespace timeline {
std::mutex lock;
FILE* file=nullptr;
std::atomic<bool> enabled{false};
std::atomic<unsigned long long> lost{0};
std::atomic<int> failure{0};

void check(CUptiResult status) {
  if (status==CUPTI_SUCCESS) return;
  const char* what=nullptr;
  cuptiGetResultString(status,&what);
  throw std::runtime_error(what ? what : "CUPTI error");
}
void CUPTIAPI allocate(uint8_t** buffer,size_t* bytes,size_t* records) {
  *records=0;
  *bytes=8u<<20;
  *buffer=static_cast<uint8_t*>(std::malloc(*bytes));
  if (!*buffer) std::abort();
}
void CUPTIAPI process(CUcontext ctx,uint32_t stream,uint8_t* buffer,size_t,size_t bytes) {
  if (enabled.load() && bytes) {
    std::lock_guard<std::mutex> guard(lock);
    CUpti_Activity* row=nullptr;
    CUptiResult status;
    while ((status=cuptiActivityGetNextRecord(buffer,bytes,&row))==CUPTI_SUCCESS) {
      if (row->kind==CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL) {
        auto& k=*reinterpret_cast<CUpti_ActivityKernel9*>(row);
        std::fprintf(file,"%u\t%u\t%llu\t%llu\t%d\t%d\t%u\t%u\t0\t%s\n",k.deviceId,k.streamId,
                     (unsigned long long)k.start,(unsigned long long)k.end,k.gridX,k.blockX,
                     k.registersPerThread,k.localMemoryPerThread,k.name);
      } else if (row->kind==CUPTI_ACTIVITY_KIND_MEMCPY) {
        auto& x=*reinterpret_cast<CUpti_ActivityMemcpy6*>(row);
        std::fprintf(file,"%u\t%u\t%llu\t%llu\t0\t0\t0\t0\t%llu\tcopy%u\n",x.deviceId,x.streamId,
                     (unsigned long long)x.start,(unsigned long long)x.end,(unsigned long long)x.bytes,x.copyKind);
      }
    }
    if (status!=CUPTI_ERROR_MAX_LIMIT_REACHED) failure.store(status);
  }
  size_t count=0;
  auto status=cuptiActivityGetNumDroppedRecords(ctx,stream,&count);
  if (status!=CUPTI_SUCCESS) failure.store(status);
  lost.fetch_add(count);
  std::free(buffer);
}
void open() {
  file=std::fopen("activity.tsv","wx");
  if (!file) throw std::runtime_error("activity file");
  std::fprintf(file,"device\tstream\tbegin\tend\tgrid\tblock\tregisters\tlocal_bytes\tbytes\tname\n");
  check(cuptiActivityRegisterCallbacks(allocate,process));
  check(cuptiActivityEnable(CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL));
  check(cuptiActivityEnable(CUPTI_ACTIVITY_KIND_MEMCPY));
}
void start() {
  check(cuptiActivityFlushAll(0));
  lost.store(0);
  enabled.store(true);
}
void finish() {
  check(cuptiActivityFlushAll(0));
  enabled.store(false);
  check(cuptiActivityDisable(CUPTI_ACTIVITY_KIND_MEMCPY));
  check(cuptiActivityDisable(CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL));
  std::lock_guard<std::mutex> guard(lock);
  if (std::fclose(file) || lost.load() || failure.load()) throw std::runtime_error("incomplete activity records");
  std::puts("complete activity capture");
}
}
#define G5_ACTIVITY_TIMELINE
#include "fresh_delivery.cu"
