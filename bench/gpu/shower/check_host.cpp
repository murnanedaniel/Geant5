// CPU smoke test of the same conditional physics and DDG4 callbacks.
// Only used to diagnose integration before allocating a GPU.
#include <algorithm>
#include <cmath>
#include <sstream>
#define G5_CHECK_HOST
#define __device__
using std::min;
using std::isfinite;
inline double rsqrt(double x) { return 1./std::sqrt(x); }
inline double cospi(double x) { return std::cos(x*M_PI); }
inline void sincospi(double x,double* s,double* c) {
  *s=std::sin(x*M_PI);
  *c=std::cos(x*M_PI);
}
#include "load.cuh"
#include "service.hh"

namespace shower {
namespace {
Models local;
std::string message;
int initialize(const char* root,const char* geo,const char* index) {
  try {
    local=importModels(root,geo,index);
    std::cout<<"G5_HOST_CHECK ready"<<std::endl;
    return 0;
  } catch(const std::exception& e) { message=e.what(); return 1; }
}
int run(int n,const Particle* in,Outcome* out,Contribution* hits,Score* status,double* error,TransferStats* stats) {
  *stats={};
  for (int i=0;i<n;++i) transportOne(local,in,i,out,hits,status,error);
  return 0;
}
const char* reason() { return message.c_str(); }
}
}
extern "C" __attribute__((visibility("default"))) const shower::DeviceAPI* g5_shower_api() {
  static const shower::DeviceAPI api{shower::initialize,shower::run,shower::reason};
  return &api;
}
