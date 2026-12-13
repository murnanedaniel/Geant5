// Read the StepRecord stream. Collapse only transportation calls along
// one flight. Save outcomes separately, never as arguments to the flight.
#include "input.hh"
#include <algorithm>
#include <array>
#include <fstream>
#include <future>
#include <iostream>
#include <map>
#include <numeric>
#include <stdexcept>
#include <string>
#include <vector>
namespace odd {
struct Track {
  int event,track,parent,pdg,kind,process,couple,volume,steps,status;
  double energy;
  Vec position;
  double time;
  Vec direction;
};
struct Record {
  int event,track,pdg,step,call,process,status,couple,volume,nsec,draws,planes;
  Vec start; double time; Vec end; double post;
  double energy,after,deposit,length,safety;
  Vec dir,finalDir;
};
static_assert(sizeof(Record)==200 && sizeof(Track)==104);
void check(bool ok,const char* msg) { if (!ok) throw std::runtime_error(msg); }
template<class T> void put(std::ofstream& out,const T& x) {
  check(bool(out.write(reinterpret_cast<const char*>(&x),sizeof x)),"write");
}
template<class T> bool get(std::ifstream& in,T& x) {
  if (in.read(reinterpret_cast<char*>(&x),sizeof x)) return true;
  check(in.eof() && !in.gcount(),"read");
  return false;
}
struct Counts {
  long total{},photon{},planes{},flights{},missing{},different{},zero{},walked{};
  std::map<int,long> process;
  std::vector<Bank> roots;
};
Counts read(std::string dir,const Geometry& geo,const std::map<std::string,int>& couples,int file) {
  std::string id="116_"+std::to_string(file);
  std::ifstream records(dir+"/steps_"+id+".bin",std::ios::binary),tracks(dir+"/tracks_"+id+".bin",std::ios::binary);
  std::ifstream names(dir+"/names_"+id+".txt");
  std::vector<int> lookup;
  int i; std::string marker,volume,mat,region;
  while (names>>marker>>i>>volume>>mat>>region) {
    check(i==int(lookup.size()),"volume order");
    lookup.push_back(couples.count(mat) ? couples.at(mat) : outside);
  }
  check(records && tracks && !lookup.empty(),"source files");
  std::ofstream rays(std::to_string(file)+".ray",std::ios::binary),labels(std::to_string(file)+".ref",std::ios::binary);
  Counts result;
  Track t;
  std::vector<Track> starts;
  while (get(tracks,t)) {
    if (t.kind==3) continue;
    if (t.pdg==22) starts.push_back(t);
    if (t.kind!=1 && t.kind!=2) continue;
    if (!(t.energy>0)) ++result.zero;
    result.roots.push_back({t.event,t.track,t.parent,t.pdg,short(t.process<0?-1:t.process/1000),
      short(t.process<0?-1:t.process%1000),t.kind-1,t.position,t.time,t.energy,
      float(t.direction.x),float(t.direction.y),float(t.direction.z),1.f});
  }
  std::size_t at=0;
  Record r{},last{};
  Ray ray{};
  Label ref{};
  bool active=false;
  auto save=[&]() {
    if (!active) return;
    put(rays,ray);
    put(labels,ref);
    ++result.flights;
    ++result.process[ref.process];
    active=false;
  };
  while (get(records,r)) {
    ++result.total;
    if (r.pdg!=22) { save(); last=r; continue; }
    ++result.photon;
    result.planes+=r.planes;
    bool visit=last.pdg!=22 || last.event!=r.event || last.track!=r.track || r.call!=last.call+1;
    if (visit || last.process!=1091) {
      save();
      int material;
      if (visit) {
        check(at<starts.size(),"missing track");
        const auto& start=starts[at++];
        check(start.track==r.track && start.event==r.event && start.energy==r.energy,"misaligned start");
        ray={start.position,start.direction,start.time,start.energy,-1,r.event,r.track,r.step};
        material=lookup.at(start.volume);
      } else {
        ray={last.end,last.finalDir,last.post,last.after,-1,r.event,r.track,r.step};
        material=lookup.at(last.volume);
        check(ray.energy==r.energy,"misaligned continuation");
      }
      check(material>=0,"non-calorimeter input");
      ray.placement=geo.locate(ray.pos,ray.dir);
      if (ray.placement<0) ++result.missing;
      else if (geo.nodes[ray.placement].couple!=material) {
        ray.placement=askHost;
        ++result.different;
      }
      ref={};
      active=true;
    }
    check(active && ray.energy>0 && r.planes>=0,"bad ray");
    ref.process=r.process;
    ref.endMaterial=lookup.at(r.volume);
    ++ref.steps;
    ref.planes+=r.planes;
    if (r.planes) ++result.walked;
    Vec delta=translate(r.end,ray.pos,-1);
    ref.length=std::sqrt(dot(delta,delta));
    ref.energy=r.after;
    ref.deposit+=r.deposit;
    last=r;
  }
  save();
  check(at==starts.size(),"leftover visits");
  rays.close(); labels.close(); check(rays && labels,"flush");
  return result;
}
}
int main(int argc,char** argv) {
  using namespace odd;
  if (argc!=3) return 2;
  std::ifstream file(argv[2],std::ios::binary);
  Header h{};
  check(get(file,h) && h.magic==magic,"geometry");
  std::vector<Node> nodes(h.nodes);
  std::vector<Face> faces(h.faces);
  check(bool(file.read(reinterpret_cast<char*>(nodes.data()),sizeof(Node)*h.nodes)),"nodes");
  check(bool(file.read(reinterpret_cast<char*>(faces.data()),sizeof(Face)*h.faces)),"faces");
  Geometry geo{nodes.data(),faces.data(),h.roots,h.tolerance/2};
  std::map<std::string,int> couples;
  std::ifstream names(std::string(argv[2])+".materials");
  int id; std::string name;
  while (names>>id>>name) check(couples.emplace(name,id).second,"duplicate");
  std::array<std::future<Counts>,16> workers;
  for (int i=0;i<16;++i) workers[i]=std::async(std::launch::async,[&,i](){return read(argv[1],geo,couples,i);});
  std::vector<Bank> all;
  long total=0,photon=0,flights=0,missing=0,different=0,zero=0,planes=0;
  for (int i=0;i<16;++i) {
    auto c=workers[i].get();
    std::cout<<i<<" steps "<<c.total<<" photon "<<c.photon<<" flights "<<c.flights<<" missing "<<c.missing
      <<" mismatched "<<c.different<<" planes "<<c.planes<<" walked "<<c.walked<<std::endl;
    for (auto [k,v]:c.process) std::cout<<"process "<<i<<" "<<k<<" "<<v<<"\n";
    all.insert(all.end(),c.roots.begin(),c.roots.end());
    total+=c.total; photon+=c.photon; missing+=c.missing; different+=c.different;
    zero+=c.zero; flights+=c.flights; planes+=c.planes;
  }
  std::cout<<"total "<<total<<" photon "<<photon<<" planes "<<planes<<" flights "<<flights
           <<" missing "<<missing<<" mismatched "<<different<<" roots "<<all.size()<<" zero "<<zero<<std::endl;
  check(total==47084911 && total-photon==32591458 && all.size()==576530,"Geant4 control totals");
  std::stable_sort(all.begin(),all.end(),[](auto& a,auto& b){return a.event<b.event;});
  std::ofstream bank("roots.bin",std::ios::binary);
  std::int64_t events=16;
  put(bank,events);
  std::int64_t offset=0;
  for (int i=0;i<16;++i) {
    put(bank,offset);
    auto first=offset;
    while (offset<long(all.size()) && all[offset].event==i) ++offset;
    check(offset>first,"empty event");
  }
  put(bank,offset);
  check(offset==long(all.size()),"unassigned event");
  for (auto& b:all) put(bank,b);
  bank.close(); check(bool(bank),"bank flush");
}
