// Standalone interface so the CPU plugin never imports CUDA headers.
// One instance per worker process, one stream per worker.
#include "load.cuh"
#include "service.hh"
#include <chrono>
#include <string>

namespace shower {
namespace {
struct Device {
  Models models{};
  Particle* tracks{};
  Outcome* outcomes{};
  Contribution* contributions{};
  Score* scores{};
  double* errors{};
  cudaEvent_t begin{},end{};
  TransferStats settings{};
  std::string message;

  void initialize(const char* directory,const char* geometry,const char* alignment) {
    if (tracks) return;
    check(cudaSetDevice(0)); // one visible GPU per worker
    cudaDeviceProp prop{};
    check(cudaGetDeviceProperties(&prop,0));
    require(std::string(prop.name).find("A100")!=std::string::npos,"expected an A100");
    models=importModels(directory,geometry,alignment);
    tracks=allocate<Particle>(capacity);
    outcomes=allocate<Outcome>(capacity);
    contributions=allocate<Contribution>(capacity);
    scores=allocate<Score>(capacity);
    errors=allocate<double>(capacity);
    check(cudaEventCreate(&begin));
    check(cudaEventCreate(&end));
    cudaFuncAttributes attr{};
    int blocks=0;
    check(cudaFuncGetAttributes(&attr,transportStep));
    check(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&blocks,transportStep,128,0));
    settings.registers=attr.numRegs;
    settings.stackBytes=attr.localSizeBytes;
    settings.occupancy=double(blocks*128)/prop.maxThreadsPerMultiProcessor;
    std::size_t freeBytes,total;
    check(cudaMemGetInfo(&freeBytes,&total));
    settings.peakBytes=total-freeBytes;
    std::printf("G5_DEVICE name=%s pci=%d capacity=%d registers=%u local=%u occupancy=%g used=%lu\n",
                prop.name,prop.pciBusID,capacity,settings.registers,settings.stackBytes,settings.occupancy,
                static_cast<unsigned long>(settings.peakBytes));
  }
  void run(int n,const Particle* in,Outcome* out,Contribution* hit,
           Score* scoreOut,double* errorOut,TransferStats& stats) {
    require(n>0 && n<=capacity && tracks,"bad device batch");
    auto start=std::chrono::steady_clock::now();
    check(cudaMemcpy(tracks,in,n*sizeof(Particle),cudaMemcpyHostToDevice));
    check(cudaEventRecord(begin));
    transportStep<<<(n+127)/128,128>>>(models,tracks,n,outcomes,hit ? contributions : nullptr,scores,errors);
    check(cudaGetLastError());
    check(cudaEventRecord(end));
    check(cudaMemcpy(out,outcomes,n*sizeof(Outcome),cudaMemcpyDeviceToHost));
    check(cudaMemcpy(errorOut,errors,n*sizeof(double),cudaMemcpyDeviceToHost));
    check(cudaMemcpy(scoreOut,scores,n*sizeof(Score),cudaMemcpyDeviceToHost));
    if (hit) check(cudaMemcpy(hit,contributions,n*sizeof(Contribution),cudaMemcpyDeviceToHost));
    float ms;
    check(cudaEventElapsedTime(&ms,begin,end));
    stats=settings;
    stats.kernelMs=ms;
    stats.roundTripMs=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
    stats.inputBytes=n*sizeof(Particle);
    stats.outputBytes=n*(sizeof(Outcome)+sizeof(double)+sizeof(Score)+(hit ? sizeof(Contribution) : 0));
  }
};
Device device;
int initialize(const char* directory,const char* geometry,const char* alignment) {
  try { device.initialize(directory,geometry,alignment); return 0; }
  catch (const std::exception& e) { device.message=e.what(); return 1; }
}
int advance(int n,const Particle* in,Outcome* out,Contribution* hit,
            Score* scores,double* errors,TransferStats* stats) {
  try { device.run(n,in,out,hit,scores,errors,*stats); return 0; }
  catch (const std::exception& e) { device.message=e.what(); return 1; }
}
const char* error() { return device.message.c_str(); }
}
}
extern "C" __attribute__((visibility("default"))) const shower::DeviceAPI* g5_shower_api() {
  static const shower::DeviceAPI api{shower::initialize,shower::advance,shower::error};
  return &api;
}
