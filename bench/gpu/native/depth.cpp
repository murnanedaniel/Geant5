// Count interactions and optical exposure along independent recorded
// Geant4 paths. The expected integrated exposure equals the interaction
// count for an exponential process with predictable censoring.
#include "adjacent.hh"
#include "../shower/gamma.hh"
#include <fstream>
#include <future>
#include <map>
#include <tuple>
#include <iostream>
#include <iomanip>
#include <filesystem>
#include <array>

namespace odd {
namespace fs=std::filesystem;
template<class T> std::vector<T> take(std::ifstream& f,long n) {
  std::vector<T> v(n);
  if (!f.read((char*)v.data(),n*sizeof(T))) throw std::runtime_error("short input");
  return v;
}
struct Row {
  long n{},interactions{},wrong{},shorter{},skips{};
  double depth{},path{},expected{},diff{};
};
using Table=std::map<std::tuple<int,int,int,int>,Row>;
Table process(fs::path root,int file,Navigator nav,GammaTables gamma) {
#ifdef RESTORED
  auto input=fs::current_path();
#else
  auto input=root/"p3-input-63101747";
#endif
  auto name=std::to_string(file);
  std::ifstream rays(input/(name+".ray"),std::ios::binary),labels(input/(name+".ref"),std::ios::binary);
  std::ifstream tracks(root/"cpu-63085096/record"/("tracks_116_"+name+".bin"),std::ios::binary);
  Track t{};
  auto next=[&](){
    while (tracks.read((char*)&t,sizeof t)) if (t.kind!=3 && t.pdg==22) return true;
    return false;
  };
  bool available=next();
  Table table;
  Ray ray;
  Label label;
  while (rays.read((char*)&ray,sizeof ray)) {
    if (!labels.read((char*)&label,sizeof label)) throw std::runtime_error("label");
    int kind=5;
    if (available && t.event==ray.event && t.track==ray.track && (
        ((t.kind==2 || t.kind==4) && ray.serial==t.steps) || (ray.time==t.time &&
        t.position.x==ray.pos.x && t.position.y==ray.pos.y && t.position.z==ray.pos.z))) {
      kind=t.kind;
      available=next();
    }
    int medium=nav.geo.nodes[ray.placement].couple;
    int band=ray.energy<0.01?0:ray.energy<0.15?1:ray.energy<gamma.pairBoundary?2:ray.energy<10?3:ray.energy<100?4:5;
    auto& a=table[{ray.event,kind,medium,band}];
    ++a.n;
    bool censored=label.process==1091;
    a.interactions+=!censored;
    a.path+=label.length;
    double past=0,depth=0,survival=1,expected=0;
    int where=ray.placement;
    bool end=false,valid=true;
    for (int step=0;;++step) {
      if (step>10000) throw std::runtime_error("unclosed ray");
      Crossing c;
      if (!nav.interior(where,ray.pos,ray.dir,c)) c=nav.geo.next(where,ray.pos,ray.dir);
      if (c.destination==askHost || c.distance>=farAway) {valid=false; break;}
      auto mc=nav.geo.nodes[where].couple;
      double mu=gamma.flight(mc,ray.energy,1.).opacity;
      double length=c.distance;
      if (!end) {
        depth+=std::max(0.,std::min(length,label.length-past))*mu;
        if (past+length+1.e-8>=label.length) {
          end=true;
          if (mc!=label.endMaterial) ++a.wrong;
        }
      }
      expected+=survival*(mu>0 ? -std::expm1(-mu*length)/mu : length);
      survival*=std::exp(-mu*length);
      past+=length;
      where=c.destination;
      ray.pos=translate(ray.pos,ray.dir,length);
      if (where<0 || ray.time+past/299.792458-std::sqrt(dot(ray.pos,ray.pos))/299.792458>25.5) break;
      if (end && survival<1.e-15) break;
    }
    if (!valid) { ++a.skips; continue; }
    if (!end) ++a.shorter;
    a.depth+=depth; a.expected+=expected; a.diff+=expected-label.length;
  }
  if (available) throw std::runtime_error("unmatched visit");
  return table;
}
}
int main(int argc,char** argv) {
  using namespace odd;
  if (argc!=2) return 2;
  fs::path root=argv[1],geo=root/"geo-63090933/geometry.bin";
  std::ifstream f(geo,std::ios::binary),g(geo.string()+".gamma",std::ios::binary);
  auto header=take<Header>(f,1)[0];
  auto nodes=take<Node>(f,header.nodes);
  auto faces=take<Face>(f,header.faces);
  auto links=neighbors(nodes,faces,header.tolerance/2);
  Navigator nav{{nodes.data(),faces.data(),header.roots,header.tolerance/2},links.data()};
  auto b=take<GammaHeader>(g,1)[0];
  auto mat=take<GammaMaterial>(g,b.materials);
  auto atoms=take<Atom>(g,b.atoms);
  auto shells=take<Shell>(g,b.shells);
  auto knots=take<Knot>(g,b.knots);
  GammaTables gamma{mat.data(),atoms.data(),shells.data(),knots.data(),b.lowBoundary,b.pairBoundary,b.highBoundary};
  std::array<std::future<Table>,16> tasks;
  for (int j=0;j<16;++j) tasks[j]=std::async(std::launch::async,process,root,j,nav,gamma);
  std::ofstream out("depth.csv");
  out<<std::setprecision(16)<<"event,kind,material,band,n,interactions,depth,wrong,shorter,skips,path,expected,diff\n";
  for (auto& task:tasks)
    for (const auto& [key,a]:task.get()) {
      auto [event,kind,id,band]=key;
      out<<event<<','<<kind<<','<<id<<','<<band<<','<<a.n<<','<<a.interactions<<','<<a.depth<<','
         <<a.wrong<<','<<a.shorter<<','<<a.skips<<','<<a.path<<','<<a.expected<<','<<a.diff<<'\n';
    }
  out.close();
  return !out;
}
