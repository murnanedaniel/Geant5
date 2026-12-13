#include "input.hh"
#include "../shower/gamma.hh"
#include <array>
#include <map>
#include <vector>
#include <tuple>
#include <fstream>
#include <future>
#include <iomanip>
#include <filesystem>
#include <stdexcept>
namespace odd {
namespace fs=std::filesystem;
void check(bool ok) { if (!ok) throw std::runtime_error("photon conditional selection"); }
template<class T> std::vector<T> take(std::ifstream& f,int n) {
  std::vector<T> v(n);
  check(bool(f.read(reinterpret_cast<char*>(v.data()),n*sizeof(T))));
  return v;
}
struct Selection {
  long n{},observed{},impossible{};
  double expected{},variance{},incident{},weighted{};
};
using ByProcess=std::map<std::tuple<int,int,int,int>,Selection>;
ByProcess evaluate(fs::path dir,int file,GammaTables g,int nmat) {
  auto id=std::to_string(file);
  std::ifstream input(dir/(id+".ray"),std::ios::binary),labels(dir/(id+".ref"),std::ios::binary);
  Ray r;
  Label l;
  ByProcess table;
  const int codes[]={1091,2012,2011,2013,2014,4121,2015};
  while (input.read(reinterpret_cast<char*>(&r),sizeof r)) {
    check(bool(labels.read(reinterpret_cast<char*>(&l),sizeof l)));
    if (l.process==1091) continue;
    check(r.event>=0 && r.event<16 && r.energy>0 && l.endMaterial>=0 && l.endMaterial<nmat);
    auto f=g.flight(l.endMaterial,r.energy,1.);
    check(f.opacity>0 && std::isfinite(f.opacity));
    int band=r.energy<g.lowBoundary ? 0 : r.energy<g.pairBoundary ? 1 : r.energy<g.highBoundary ? 2 : 3;
    double p[7]{};
    double previous=0.;
    for (int j=0;j<5;++j) {
      double edge=j<4 ? f.cumulative[j] : 1.;
      check(std::isfinite(edge));
      double upper=std::max(previous,std::min(edge,1.));
      if (upper>previous) {
        int process=int(f.choice[j]);
        check(process>0 && process<=6);
        p[process]+=upper-previous;
      }
      previous=upper;
    }
    double total=0.;
    int found=0;
    for (int j=1;j<=6;++j) {
      total+=p[j];
      bool yes=codes[j]==l.process;
      found+=yes;
      auto& t=table[{r.event,band,l.endMaterial,codes[j]}];
      ++t.n; t.observed+=yes;
      t.impossible+=yes && p[j]==0.;
      t.expected+=p[j];
      t.variance+=p[j]*(1-p[j]);
      t.incident+=yes ? r.energy : 0.;
      t.weighted+=p[j]*r.energy;
    }
    check(found==1 && fabs(total-1.)<1.e-13);
  }
  check(input.eof() && labels.peek()==EOF);
  return table;
}
}
int main(int argc,char** argv) {
  using namespace odd;
  check(argc==2);
  fs::path root=argv[1];
  std::ifstream file(root/"geo-63090933/geometry.bin.gamma",std::ios::binary);
  auto h=take<GammaHeader>(file,1)[0];
  check(h.magic==gammaMagic && h.pairBoundary==2*exact::electronMassMeV);
  auto m=take<GammaMaterial>(file,h.materials);
  auto a=take<Atom>(file,h.atoms);
  auto s=take<Shell>(file,h.shells);
  auto v=take<Knot>(file,h.knots);
  GammaTables g{m.data(),a.data(),s.data(),v.data(),h.lowBoundary,h.pairBoundary,h.highBoundary};
  std::array<std::future<ByProcess>,16> jobs;
  for (int i=0;i<16;++i) jobs[i]=std::async(std::launch::async,evaluate,root/"p3-input-63103922",i,g,h.materials);
  std::ofstream out("choices.csv");
  out<<std::setprecision(17)<<"event,band,couple,process,interactions,observed,impossible,expected,variance,energy,weighted\n";
  for (auto& job:jobs) for (auto& [key,t]:job.get()) {
    auto [event,band,medium,process]=key;
    out<<event<<','<<band<<','<<medium<<','<<process<<','<<t.n<<','<<t.observed<<','<<t.impossible<<','
       <<t.expected<<','<<t.variance<<','<<t.incident<<','<<t.weighted<<'\n';
  }
  out.close(); check(bool(out));
}
