// Reconstruct the persistent state from past steps only. Check the cached
// rate against the next recorded Geant4 mean free path before using it.
#include "../shower/placement.hh"
#include "../shower/track.hh"
#include <iostream>
#include <fstream>
#include <future>
#include <filesystem>
#include <array>
#include <algorithm>
using namespace shower;
namespace fs=std::filesystem;
void require(bool b,const char* msg) { if (!b) throw std::runtime_error(msg); }
template<class T> std::vector<T> read(std::istream& f,std::size_t n) {
  std::vector<T> v(n);
  require(bool(f.read(reinterpret_cast<char*>(v.data()),n*sizeof(T))),"truncated");
  return v;
}
struct Totals {
  long n{},rest{},rateChecks{},wrong{},reuse{},resets{};
  double maxError{};
};
int main(int argc,char** argv) {
  if (argc!=2) return 2;
  fs::path root=argv[1];
  std::ifstream f(root/"geo-63090933/geometry.bin",std::ios::binary);
  auto h=read<Header>(f,1)[0];
  require(h.magic==magic,"geometry");
  auto nodes=read<Node>(f,h.nodes);
  auto index=paths(nodes);
  std::ifstream loss(root/"geo-63090933/geometry.bin.loss",std::ios::binary);
  auto lh=read<LossHeader>(loss,1)[0];
  require(lh.magic==lossMagic && lh.placements==h.nodes && lh.mass==exact::electronMassMeV,"loss");
  auto mat=read<LossMaterial>(loss,lh.materials);
  auto grid=read<Knot>(loss,lh.knots);
  std::map<int,int> remap;
  std::ifstream align(root/"align-63089643.out");
  std::string line;
  while (std::getline(align,line)) {
    std::istringstream s(line);
    int job,a,b; std::string name; long n;
    if ((s>>job>>name>>a>>b>>n) && job==63085096) remap.emplace(a,b);
  }
  require(remap.size()==8,"couples");
  auto pack=[&](int file) {
    std::string name=std::to_string(file);
    auto prefix=(root/"cpu-63085096/record"/name).string();
    std::ifstream places(prefix+".places",std::ios::binary);
    auto old=read<exact::Placement>(places,fs::file_size(prefix+".places")/sizeof(exact::Placement));
    std::vector<int> mapping;
    for (auto& p:old) mapping.push_back(lookup(index,p));
    std::ifstream input(prefix+".input",std::ios::binary);
    std::ofstream output(name+".particles",std::ios::binary);
    exact::Input s{},last{};
    Bound b[2]{};
    double expected[2]{};
    bool known[2]{};
    Totals totals;
    while (input.read(reinterpret_cast<char*>(&s),sizeof s)) {
      int id=mapping.at(s.volume);
      int mc=nodes.at(id).couple;
      require(remap.at(old[s.volume].couple)==mc && s.bz==0,"wrong material or field");
      bool continues=totals.n && s.event==last.event && s.track==last.track && s.step==last.step+1;
      Particle t{};
      t.id={unsigned(s.event),unsigned(s.track),0,unsigned(s.track),s.pdg,0};
      t.position=s.pos; t.direction=s.dir; t.timeNs=s.time; t.kineticMeV=s.energy; t.weight=1.;
      t.placement=id; t.step=s.step-1;
      t.firstScatter=s.first; t.rangeAtEntry=s.initial; t.rangeFactor=s.factor; t.minimum=s.minimum;
      t.atRest=s.rest; t.boundary=s.boundary;
      for (int k=0;k<5;++k) t.depth[k]=s.left[k]<0 ? -1 :
        std::max(0.,s.left[k]-(s.mfp[k]>0 ? s.previous/s.mfp[k] : 0));
      for (int k=0;k<2;++k) {
        if (continues && known[k] && !last.rest && s.left[k]>=0 && s.mfp[k]>0) {
          double ref=1./s.mfp[k];
          double err=std::abs(ref-expected[k])/std::max(1.,ref);
          ++totals.rateChecks;
          totals.maxError=std::max(err,totals.maxError);
          if (err>1.e-9) ++totals.wrong;
        }
        if (!continues || s.left[k]<0) {
          b[k]={farAway,0.,-1};
          known[k]=s.left[k]<0 || s.step<=1;
          ++totals.resets;
        }
        if (b[k].couple!=mc) known[k]=true;
        t.cache[k]=b[k];
        if (!s.rest) {
          expected[k]=mat.at(mc).process[s.pdg<0][k].update(grid.data(),mc,s.energy,b[k]);
          if (b[k].couple==t.cache[k].couple && b[k].energy==t.cache[k].energy && b[k].rate>0) ++totals.reuse;
        }
      }
      output.write(reinterpret_cast<const char*>(&t),sizeof t);
      ++totals.n; totals.rest+=s.rest;
      last=s;
    }
    output.close();
    require(output && input.eof() && totals.n*sizeof(s)==fs::file_size(prefix+".input"),"I/O");
    return totals;
  };
  std::array<std::future<Totals>,16> results;
  for (int i=0;i<16;++i) results[i]=std::async(std::launch::async,pack,i);
  long total=0,wrong=0;
  for (int i=0;i<16;++i) {
    auto t=results[i].get();
    std::cout<<i<<" count "<<t.n<<" rest "<<t.rest<<" checks "<<t.rateChecks<<" reuse "<<t.reuse
             <<" wrong "<<t.wrong<<" max "<<t.maxError<<std::endl;
    total+=t.n; wrong+=t.wrong;
  }
  require(total==32591458,"record count");
  std::cout<<"total "<<total<<" wrong "<<wrong<<std::endl;
}
