#include "geometry.hh"
#include <vector>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <map>
#include <stdexcept>
#include <tuple>
using namespace shower;
struct Probe {
  exact::Input state;
  double ion,brem,reference,saved;
  unsigned index;
  int next;
};
static_assert(sizeof(Probe)==288);

template<class T> std::vector<T> read(std::istream& in,int n) {
  std::vector<T> v(n);
  if (!in.read(reinterpret_cast<char*>(v.data()),n*sizeof(T))) throw std::runtime_error("input");
  return v;
}
int main(int argc,char** argv) {
  if (argc!=3) throw std::runtime_error("edges geometry.bin diagnostic");
  std::ifstream geom(argv[1],std::ios::binary);
  auto h=read<Header>(geom,1).front();
  auto nodes=read<Node>(geom,h.nodes);
  auto faces=read<Face>(geom,h.faces);
  const Geometry g{nodes.data(),faces.data(),h.roots,h.tolerance/2};
  std::map<std::tuple<int,int,int,int,int>,int> stats;
  int printed[6]{};
  for (int f=0;f<16;++f) {
    std::ifstream in(std::string(argv[2])+"/"+std::to_string(f)+".exception",std::ios::binary);
    if (!in) throw std::runtime_error("no exceptions file");
    Probe p;
    while (in.read(reinterpret_cast<char*>(&p),sizeof(p))) {
      const auto& s=p.state;
      const auto& node=nodes[s.volume];
      auto bounds=g.intersect(s.volume,s.pos,s.dir);
      auto result=g.next(s.volume,s.pos,s.dir);
      int start=g.locate(s.pos,s.dir);
      bool zero=p.reference<1.e-9;
      int type=node.solid.inner ? 2 : node.children ? 1 : 0;
      int reason=result.destination==askHost ? 0 : result.distance>=1.e-9 ? 1 : 2;
      int location=start<0 ? start : start==s.volume ? 1 : start==p.next ? 2 : 3;
      ++stats[{type,zero,reason,location,result.destination==p.next}];
      if (printed[reason+3*zero]++<5) {
        auto x=node.local.point(s.pos);
        auto d=node.local.direction(s.dir);
        std::cout<<std::setprecision(12)<<"zero "<<zero<<" reason "<<reason<<" type "<<type
                 <<" current "<<s.volume<<" locate "<<start<<" next "<<p.next
                 <<" got "<<result.destination<<" distance "<<result.distance
                 <<" clearance "<<bounds.clearance<<" far "<<bounds.far
                 <<" pos "<<x.x<<' '<<x.y<<' '<<x.z<<" dir "<<d.x<<' '<<d.y<<' '<<d.z<<'\n';
      }
    }
  }
  for (auto& [key,count]:stats) {
    auto [type,zero,reason,location,correct]=key;
    std::cout<<"type "<<type<<" zero "<<zero<<" reason "<<reason<<" location "<<location<<" correct "<<correct<<" n "<<count<<'\n';
  }
}
