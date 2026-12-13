// Compare the charged step's conditional mean with the same recorded
// Geant4 response. Only the Philox stream changes across replications.
#include "../shower/check_host.cpp"
#include "../shower/charged.cuh"
#include <iomanip>
#include <omp.h>
using namespace shower;
struct Pair { Particle p; exact::Reference ref; };
struct PathTotals {
  long count=0, fallback=0;
  double cpu=0, replay=0;
};
int main(int argc,char** argv) {
  require(argc==2,"tungsten ASTRA");
  fs::path a=argv[1];
  Models models=importModels(a/"cpu-63085096",a/"geo-63090933/geometry.bin",a/"align-63089643.out");
  constexpr int events=16,repeats=65;
  std::vector<Pair> selected[events];
  int ids[events];
  PathTotals measures[events][repeats][4]{};
#pragma omp parallel for schedule(dynamic)
  for (int e=0;e<events;++e) {
    auto name=std::to_string(e);
    std::ifstream raw(a/"p3-charge-63102215"/(name+".particles"),std::ios::binary);
    std::ifstream label(a/"cpu-63085096/record"/(name+".ref"),std::ios::binary);
    require(raw && label,"input file");
    Pair x{};
    ids[e]=-1;
    while (raw.read(reinterpret_cast<char*>(&x.p),sizeof(Particle))) {
      require(bool(label.read(reinterpret_cast<char*>(&x.ref),sizeof(x.ref))),"truncated labels");
      const auto& p=x.p;
      if (ids[e]<0) ids[e]=x.ref.event;
      require(x.ref.event>=0 && x.ref.event<events && x.ref.event==ids[e] &&
              p.id.event==x.ref.event && p.id.track==x.ref.track && p.step+1==x.ref.step,"identity");
      if (p.id.pdg==11 && p.kineticMeV>=1 && p.kineticMeV<10 && models.geometry.nodes[p.placement].couple==15)
        selected[e].push_back(x);
    }
    require(raw.eof() && !selected[e].empty() && label.peek()==EOF,"input length");
  }
  require(std::set<int>(ids,ids+events).size()==events,"nonunique events");
#pragma omp parallel for schedule(dynamic)
  for (int task=0;task<events*repeats;++task) {
    int e=task%events,r=task/events;
    for (const Pair& x:selected[e]) {
      const auto& p=x.p;
      g5c::Rng stream{unsigned(p.id.event+events*r),unsigned(p.id.track),unsigned(p.nextRandomBlock),unsigned(p.step),4,{},0};
      G4HepEmRandomEngine engine(&stream);
      auto o=electronStep(models,p,engine);
      require(o.transfer!=Transfer::invalid && o.transfer!=Transfer::locate,"invalid step");
      int category=p.boundary ? 1 : p.step==0 ? 2 : 3;
      for (int group:{0,category}) {
        auto& t=measures[e][r][group];
        if (o.transfer==Transfer::ambiguous) { ++t.fallback; continue; }
        ++t.count;
        t.cpu+=x.ref.physical;
        t.replay+=o.path;
      }
    }
  }
  std::ofstream out("paths.csv");
  out<<"event,stream,group,count,fallback,reference_mm,replay_mm\n"<<std::setprecision(17);
  for (int e=0;e<events;++e) for (int r=0;r<repeats;++r) for (int k=0;k<4;++k) {
    const auto& t=measures[e][r][k];
    require(t.cpu==measures[e][0][k].cpu && t.count==measures[e][0][k].count,"selection changed");
    out<<ids[e]<<','<<r<<','<<k<<','<<t.count<<','<<t.fallback<<','<<t.cpu<<','<<t.replay<<'\n';
  }
  out.close(); require(bool(out),"result file");
}
