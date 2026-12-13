// Exercise the live library on the complete sample of moving zero steps.
// No follow-up volume or path is supplied to the transport implementation.
#include "service.hh"
#include "placement.hh"
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iostream>

using namespace shower;
namespace fs=std::filesystem;
struct Probe {
  exact::Input s;
  double ion,brem,path,saved;
  unsigned row;
  int next;
};
static_assert(sizeof(Probe)==288);

template<class T> std::vector<T> take(std::istream& source,std::size_t size) {
  std::vector<T> v(size);
  if (!source.read(reinterpret_cast<char*>(v.data()),size*sizeof(T))) throw std::runtime_error("short read");
  return v;
}

int main(int argc,char** argv) {
  if (argc!=4) return 2;
  fs::path root=argv[1];
  auto geo=root/"geo-63090933/geometry.bin";
  std::ifstream f(geo,std::ios::binary);
  auto h=take<Header>(f,1).front();
  if (h.magic!=magic) return 2;
  auto index=paths(take<Node>(f,h.nodes));
  auto* api=g5_shower_api();
  if (api->open((root/"cpu-63085096").c_str(),geo.c_str(),(root/"align-63089643.out").c_str()))
    throw std::runtime_error(api->error());
  int rank=std::stoi(argv[2]);
  long total=0,diverted=0,stepped=0,bad=0,checked=0,wrong=0;
  for (int file=rank;file<16;file+=4) {
    auto name=std::to_string(file);
    auto placement=root/"cpu-63087865/record"/(name+".places");
    std::ifstream original(placement,std::ios::binary);
    auto nodes=take<exact::Placement>(original,fs::file_size(placement)/sizeof(exact::Placement));
    std::vector<int> ids;
    for (const auto& p:nodes) ids.push_back(lookup(index,p));
    auto path=fs::path(argv[3])/(name+".probe");
    std::ifstream probes(path,std::ios::binary);
    if (fs::file_size(path)%sizeof(Probe)) return 2;
    std::vector<Particle> input;
    std::vector<int> next;
    for (auto n=fs::file_size(path)/sizeof(Probe);n;) {
      auto rows=take<Probe>(probes,std::min<std::size_t>(n,32768));
      n-=rows.size();
      for (const auto& p:rows) {
        const auto& s=p.s;
        if (!s.boundary || p.path>=1.e-9) continue;
        Particle t{};
        t.id={unsigned(s.event),unsigned(s.track),0,unsigned(s.track),s.pdg,0};
        t.position=s.pos;
        t.direction=s.dir;
        t.timeNs=s.time;
        t.kineticMeV=s.energy;
        t.boundary=true;
        t.placement=ids.at(s.volume);
        t.firstScatter=s.first;
        t.rangeAtEntry=s.initial;
        t.rangeFactor=s.factor;
        t.minimum=s.minimum;
        t.step=s.step;
        for (auto& c:t.cache) c={farAway,0.,-1};
        for (auto& depth:t.depth) depth=-1;
        input.push_back(t);
        next.push_back(p.next<0 ? askHost : ids.at(p.next));
      }
    }
    for (std::size_t begin=0;begin<input.size();begin+=capacity) {
      int size=std::min<std::size_t>(capacity,input.size()-begin);
      std::vector<Outcome> out(size);
      std::vector<Score> scores(size);
      std::vector<double> errors(size);
      TransferStats timing{};
      if (api->run(size,input.data()+begin,out.data(),nullptr,scores.data(),errors.data(),&timing))
        throw std::runtime_error(api->error());
      for (int j=0;j<size;++j) {
        ++total;
        const Particle& before=input[begin+j];
        const auto& r=out[j];
        if (r.transfer==Transfer::ambiguous) { ++diverted; continue; }
        ++stepped;
        auto x=r.next.position,y=before.position;
        if (r.transfer==Transfer::invalid || r.process!=-3 || r.geometric!=0 ||
            r.path!=0 || r.next.timeNs!=before.timeNs || x.x!=y.x || x.y!=y.y || x.z!=y.z ||
            r.next.step!=before.step+1 || r.next.kineticMeV!=before.kineticMeV || r.deposit!=0) ++bad;
        int expected=next[begin+j];
        if (expected!=askHost) { ++checked; wrong+=expected!=r.next.placement; }
      }
    }
  }
  std::cout<<"rank "<<rank<<" total "<<total<<" host "<<diverted<<" device "<<stepped
           <<" changed "<<bad<<" compared "<<checked<<" wrong "<<wrong<<"\n";
  return bad || wrong || total!=diverted+stepped;
}
