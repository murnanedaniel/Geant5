// Check the rare double crossing using the original input on either side.
#include "placement.hh"
#include <filesystem>
#include <fstream>
#include <iostream>
using namespace shower;
namespace fs=std::filesystem;

template<class T> T item(const fs::path& file, long index) {
  std::ifstream f(file,std::ios::binary);
  T value;
  f.seekg(index*sizeof(T));
  if (!f.read(reinterpret_cast<char*>(&value),sizeof(T))) throw std::runtime_error(file.string());
  return value;
}

int main(int argc,char** argv) {
  if (argc!=4) return 2;
  fs::path record=argv[1];
  std::ifstream f(argv[2],std::ios::binary);
  Header h{};
  if (!f.read(reinterpret_cast<char*>(&h),sizeof(h)) || h.magic!=magic) return 2;
  std::vector<Node> nodes(h.nodes);
  std::vector<Face> faces(h.faces);
  if (!f.read(reinterpret_cast<char*>(nodes.data()),sizeof(Node)*nodes.size()) ||
      !f.read(reinterpret_cast<char*>(faces.data()),sizeof(Face)*faces.size())) return 2;
  Geometry geo{nodes.data(),faces.data(),h.roots,h.tolerance/2};
  auto index=paths(nodes);
  int total=0;
  for (auto& file:fs::directory_iterator(argv[3])) {
    if (file.path().extension()!=".exception") continue;
    std::string name=file.path().stem().string();
    struct Probe { exact::Input state; double data[4]; unsigned row; int next; };
    static_assert(sizeof(Probe)==288);
    for (unsigned j=0;j<file.file_size()/sizeof(Probe);++j) {
      auto p=item<Probe>(file.path(),j);
      auto placement=[&](const exact::Input& s){
        return lookup(index,item<exact::Placement>(record/(name+".places"),s.volume));
      };
      auto prior=item<exact::Input>(record/(name+".input"),p.row-1);
      auto next=item<exact::Input>(record/(name+".input"),p.row+1);
      auto after=item<exact::Input>(record/(name+".input"),p.row+2);
      int id=placement(prior);
      const auto& leaf=nodes.at(id);
      auto out=geo.next(id,prior.pos,prior.dir);
      auto now=geo.next(p.state.volume,p.state.pos,p.state.dir);
      bool guard=!leaf.children && leaf.parent>=0 && out.destination>=0 &&
                 out.destination==nodes.at(leaf.parent).parent;
      bool surface=nodes.at(p.state.volume).children && p.state.boundary && now.safety<=geo.tolerance;
      bool adjacent=prior.event==p.state.event && prior.track==p.state.track && prior.step+1==p.state.step &&
                    p.next==id && placement(next)==id && placement(after)==p.state.volume &&
                    next.time==p.state.time && after.time==p.state.time;
      std::cout<<name<<" "<<p.row<<" "<<id<<" "<<p.state.volume<<" "<<out.destination
               <<" side "<<guard<<" mother "<<surface<<" adjacent "<<adjacent<<"\n";
      if (!adjacent || !(guard || surface)) return 1;
      ++total;
    }
  }
  return total==3 ? 0 : 1;
}
