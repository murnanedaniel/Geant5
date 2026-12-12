#include <limits>
#include <iomanip>
#include <cuda_runtime.h>
#include <algorithm>
#include <array>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <stdexcept>
#include <vector>
#include "G4HepEmDataJsonIO.hh"
#include "G4HepEmState.hh"
#include "step.cuh"

namespace fs = std::filesystem;
using namespace exact;
void check(cudaError_t e) {
  if (e != cudaSuccess) throw std::runtime_error(cudaGetErrorString(e));
}
void require(bool ok, const char* reason) {
  if (!ok) throw std::runtime_error(reason);
}
template<class T> T* allocate(size_t n) {
  T* d;
  check(cudaMalloc(&d,n*sizeof(T)));
  return d;
}
template<class T> T* upload(const T* a, size_t n) {
  auto* d = allocate<T>(n);
  check(cudaMemcpy(d,a,n*sizeof(T),cudaMemcpyHostToDevice));
  return d;
}
template<class T> T* upload(const std::vector<T>& v) { return upload(v.data(),v.size()); }
template<class T> void append(std::vector<T>& v,fs::path path) {
  auto bytes = fs::file_size(path);
  require(bytes%sizeof(T)==0,"truncated record");
  auto old = v.size();
  v.resize(old+bytes/sizeof(T));
  std::ifstream in(path,std::ios::binary);
  require(bool(in.read(reinterpret_cast<char*>(v.data()+old),bytes)),"record read");
}

Tables load(fs::path dir, const std::vector<Placement>& places) {
  std::ifstream stream(dir/"hep.json");
  auto* state = G4HepEmStateFromJson(stream);
  auto& d = *state->fData;
  auto& p = *state->fParameters;
  int count = d.fTheMatCutData->fNumG4MatCuts;
  int* mapping = d.fTheMatCutData->fG4MCIndexToHepEmMCIndex;
  for (const auto& v : places) if (v.couple>=0)
    require(v.couple<count && mapping[v.couple]>=0,"missing material");
  for (int i=0;i<p.fNumRegions;++i) {
    auto& region = p.fParametersPerRegion[i];
    region.fIsMultipleStepsInMSCTrans = false;
    require(region.fIsELossFluctuation,"loss fluctuations disabled");
  }
  std::cout << "couples " << count << " regions " << p.fNumRegions
            << " brems_MeV " << p.fElectronBremModelLim << " cut_MeV " << p.fElectronTrackingCut << std::endl;
  CopyG4HepEmParametersToGPU(&p);
  CopyG4HepEmDataToGPU(&d);
  Tables tab{};
  tab.params = p;
  tab.params.fParametersPerRegion = p.fParametersPerRegion_gpu;
  tab.data.fTheMatCutData = d.fTheMatCutData_gpu;
  tab.data.fTheMaterialData = d.fTheMaterialData_gpu;
  tab.data.fTheElectronData = d.fTheElectronData_gpu;
  tab.data.fThePositronData = d.fThePositronData_gpu;
  tab.data.fTheElementData = d.fTheElementData_gpu;
  tab.data.fTheSBTableData = d.fTheSBTableData_gpu;
  tab.data.fTheGammaData = d.fTheGammaData_gpu;
  tab.mapping = upload(mapping,count);
  tab.couples = count;
  std::ifstream file(dir/"wentzel.bin",std::ios::binary);
  std::vector<Row> rows;
  std::vector<Element> el;
  for (int sign : {-1,1}) for (int c=0;c<count;++c) for (int k=0;k<grid;++k) {
    Wentzel w{};
    file.read(reinterpret_cast<char*>(&w),sizeof w);
    require(file && w.index==k && w.couple==c && w.sign==sign && w.elements>0,"invalid Wentzel row");
    rows.push_back({w,nullptr});
    size_t base = el.size();
    el.resize(base+w.elements);
    require(bool(file.read(reinterpret_cast<char*>(el.data()+base),sizeof(Element)*w.elements)),"element table");
  }
  auto* ptr = upload(el);
  for (auto& a : rows) {
    a.atoms = ptr;
    ptr += a.w.elements;
  }
  tab.rows = upload(rows);
  return tab;
}

// Timing control from job 63063778. Keep its acceptance and count exclusions.
struct Sink { __device__ void operator()(const g5c::Track&) {} };
__global__ void partial(g5c::Ctx ctx, const Input* inputs, int n) {
  __shared__ unsigned long long counts[g5c::cCounts];
  if (threadIdx.x<g5c::cCounts) counts[threadIdx.x]=0;
  __syncthreads();
  int i = blockIdx.x*blockDim.x+threadIdx.x;
  if (i<n) {
    auto c = ctx;
    c.counts = counts;
    const auto& s = inputs[i];
    g5c::Track t{};
    t.pdg=s.pdg; t.e=s.energy; t.t=s.time;
    t.x[0]=s.pos.x; t.x[1]=s.pos.y; t.x[2]=s.pos.z;
    t.u[0]=s.dir.x; t.u[1]=s.dir.y; t.u[2]=s.dir.z;
    t.root=i; t.key=0xabc1u; t.fresh=1;
    Sink sink;
    if (t.e>0 && g5c::locate(*c.geo,t)) g5c::stepCharged(c,t,sink);
  }
  __syncthreads();
  if (threadIdx.x<g5c::cCounts) atomicAdd(ctx.counts+threadIdx.x,counts[threadIdx.x]);
}

#include "rest.cuh"
using Count = unsigned long long;
enum { total, bad, stopped, rest, high, hard, sb, rb, moller, bhabha, flight, boundary, dropped,
       children, late, nuclear, checksum, sizeCounts };
__global__ void audit(const Input* s, const Result* y, int n, Count* bins) {
  int i = blockIdx.x*blockDim.x+threadIdx.x;
  if (i>=n) return;
  const auto& a = s[i];
  const auto& b = y[i];
  atomicAdd(bins+total,1ull);
  if (!conservedAtRest(a,b) || b.fail || b.draws<0 || b.n<0 || b.n>2) atomicAdd(bins+bad,1ull);
  if (a.rest) atomicAdd(bins+rest,1ull);
  if (a.energy>=100) atomicAdd(bins+high,1ull);
  if (b.stopped) atomicAdd(bins+stopped,1ull);
  if (b.process==4) atomicAdd(bins+hard,1ull);
  if (b.process==3) atomicAdd(bins+nuclear,1ull);
  if (b.process==1 && b.n) atomicAdd(bins+(a.energy-b.deposit<1000 ? sb : rb),1ull);
  if (b.process==0 && (b.n || b.dropped)) atomicAdd(bins+(a.pdg==11 ? moller : bhabha),1ull);
  if (b.process==2 && !a.rest && b.n) atomicAdd(bins+flight,1ull);
  if (b.process==-3) atomicAdd(bins+boundary,1ull);
  if (b.dropped) atomicAdd(bins+dropped,1ull);
  if (b.late) atomicAdd(bins+late,1ull);
  if (b.n) atomicAdd(bins+children,Count(b.n));
  double sum = b.energy+b.path+b.time+b.deposit+b.pos.x+b.dir.y;
  for (int j=0;j<b.n && j<2;++j) {
    const auto& child = b.child[j];
    if (!(child.energy>0 && isfinite(child.energy+norm(child.dir)))) atomicAdd(bins+bad,1ull);
    sum += child.energy+child.dir.z;
  }
  atomicXor(bins+checksum,Count(__double_as_longlong(sum))*(2*i+1));
}

template<class F> float timeKernel(F launch) {
  cudaEvent_t start,stop;
  check(cudaEventCreate(&start));
  check(cudaEventCreate(&stop));
  launch();
  check(cudaDeviceSynchronize());
  std::array<float,5> times;
  std::cout << " ms";
  for (auto& t : times) {
    check(cudaEventRecord(start));
    launch();
    check(cudaEventRecord(stop));
    check(cudaEventSynchronize(stop));
    check(cudaEventElapsedTime(&t,start,stop));
    std::cout << ' ' << t;
  }
  std::sort(times.begin(),times.end());
  check(cudaEventDestroy(start));
  check(cudaEventDestroy(stop));
  std::cout << " median " << times[2] << std::endl;
  return times[2];
}

#include "gate.cuh"

int main(int argc, char** argv) {
  testAtRest();
  if (argc==4 && std::string(argv[3])=="gate") {
    validate(argv[1],std::stoi(argv[2]));
    return 0;
  }
  require(argc==3,"replay <record job directory> <partition>");
  fs::path dir = argv[1];
  unsigned part = std::stoul(argv[2]);
  std::vector<Input> states;
  std::vector<Placement> places;
  std::set<int> events;
  size_t field=0,other=0,positrons=0,atRest=0;
  for (int j=part;j<16;j+=4) {
    auto prefix = (dir/"record"/std::to_string(j)).string();
    size_t start = states.size(), base = places.size();
    append(states,prefix+".input");
    require(fs::file_size(prefix+".ref")==sizeof(Reference)*(states.size()-start),"reference count");
    append(places,prefix+".places");
    for (size_t k=start;k<states.size();++k) {
      auto& s = states[k];
      events.insert(s.event);
      require(s.volume>=0 && s.volume<int(places.size()-base) && s.neighbor<int(places.size()-base),"placement index");
      s.volume += base;
      if (s.neighbor>=0) s.neighbor += base;
      auto& p = places[s.volume];
      require(p.couple>=0 && (!p.plate || p.shape),"plate shape or couple");
      require(s.rest ? s.pdg==-11 : s.energy>0,"kinematics");
      field += s.bz!=0;
      other += !p.shape;
      positrons += s.pdg<0;
      atRest += s.rest;
    }
  }
  require(states.size()<100000000,"partition size");
  int n = states.size();
  require(n>0 && atRest>0,"empty partition");
  require(field==0,"inputs inside field");
  cudaDeviceProp prop;
  check(cudaGetDeviceProperties(&prop,0));
  std::cout << "device " << prop.name << " partition " << part << " inputs " << n << " field " << field
            << " other " << other << " positrons " << positrons << " at_rest " << atRest << " events";
  for (int e: events) std::cout << ' ' << e;
  std::cout << std::endl;
  auto tab = load(dir,places);
  auto* input = upload(states);
  auto* volumes = upload(places);
  auto* result = allocate<Result>(n);
  auto* bins = allocate<Count>(sizeCounts);
  check(cudaMemset(bins,0,sizeof(Count)*sizeCounts));
  constexpr int threads = 128;
  int blocks = (n+threads-1)/threads;
  cudaFuncAttributes attr;
  int resident;
  check(cudaFuncGetAttributes(&attr,charged));
  check(cudaOccupancyMaxActiveBlocksPerMultiprocessor(&resident,charged,threads,0));
  std::cout << "registers " << attr.numRegs << " local_bytes " << attr.localSizeBytes << " occupancy "
            << double(resident*threads)/prop.maxThreadsPerMultiProcessor << " input_bytes " << sizeof(Input)
            << " output_capacity_bytes " << sizeof(Result) << std::endl;
  g5c::Tables tb{};
  g5c::Geo geo{};
  g5c::buildTables(tb);
  g5c::buildGeo(geo);
  g5c::Ctx control{};
  control.tb=upload(&tb,1);
  control.geo=upload(&geo,1);
  control.cells=allocate<double>(1<<24);
  control.cellMask=(1<<24)-1;
  control.nTruth=allocate<Count>(1);
  control.counts=allocate<Count>(g5c::cCounts);
  check(cudaMemset(control.cells,0,(1<<24)*sizeof(double)));
  check(cudaMemset(control.nTruth,0,sizeof(Count)));
  check(cudaMemset(control.counts,0,g5c::cCounts*sizeof(Count)));
  std::cout << "control";
  float prior = timeKernel([&]{ partial<<<blocks,threads>>>(control,input,n); });
  Count accepted;
  check(cudaMemcpy(&accepted,control.counts+g5c::cStepsE,sizeof(Count),cudaMemcpyDeviceToHost));
  std::cout << "accepted " << accepted/6 << " ns_per_input " << prior*1.e6/n << std::endl;
  std::cout << "charged";
  float elapsed = timeKernel([&]{ charged<<<blocks,threads>>>(tab,volumes,input,n,part,result); });
  audit<<<blocks,threads>>>(input,result,n,bins);
  Count counts[sizeCounts];
  check(cudaMemcpy(counts,bins,sizeof counts,cudaMemcpyDeviceToHost));
  std::cout << "counts";
  for (auto v:counts) std::cout << ' ' << v;
  std::cout << std::endl;
  require(counts[total]==states.size() && !counts[bad] && counts[rest]==atRest,"coverage or invalid output");
  std::cout << "valid " << n << " ns_per_step " << elapsed*1.e6/n << " per_second " << n*1.e3/elapsed << std::endl;
}
