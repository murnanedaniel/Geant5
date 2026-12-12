#pragma once
#ifndef G5_CHECK_HOST
#include <cuda_runtime.h>
#endif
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
#ifndef G5_CHECK_HOST
void check(cudaError_t e) {
  if (e != cudaSuccess) throw std::runtime_error(cudaGetErrorString(e));
}
#endif
void require(bool ok, const char* reason) {
  if (!ok) throw std::runtime_error(reason);
}
#ifdef G5_CHECK_HOST
template<class T> T* upload(const T* a,size_t n) {
  auto* result=new T[n];
  std::copy_n(a,n,result);
  return result;
}
#else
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
#endif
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
#ifdef G5_CHECK_HOST
  Tables tab{d,p,nullptr,nullptr,0};
#else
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
#endif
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
