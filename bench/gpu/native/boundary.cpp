// Host build of the charged implementation. Decisions in replay() do
// not receive the reference result or the following step.
#include "../shower/check_host.cpp"
#include "../shower/charged.cuh"
#include <future>
#include <iomanip>
#include <array>
using std::max;
int __double2int_rd(double x) {return int(std::floor(x));}
int atomicOr(int* p,int b) {int old=*p; *p|=b; return old;}
#define G5_REGROUP
#define G5_STAGE
#include "edge.cuh"

namespace odd {
constexpr int trials=4;
struct Totals {
  long input{},tungsten{},wHost{},zero{},zHost{},compared{},wrong{},changed{},reused{};
  double truth{},normal[trials]{},cleared[trials]{};
};
Outcome replay(Models& m,ChargedNavigator nav,const Particle& p,unsigned replica) {
  g5c::Rng stream{unsigned(p.id.event)+replica*65536,unsigned(p.id.track),0,unsigned(p.step),4,{},0};
  G4HepEmRandomEngine rng(&stream);
  auto result=stepWith<-1>(m,p,rng,nav);
  require(result.transfer!=Transfer::invalid && result.transfer!=Transfer::locate,"invalid replay");
  return result;
}
std::map<int,Totals> runFile(fs::path source,int file,Models& m,const Index& index,Navigator nav) {
  std::map<int,Totals> rows;
  auto stem=(source/std::to_string(file)).string();
  std::ifstream places(stem+".places",std::ios::binary);
  auto map=take<exact::Placement>(places,fs::file_size(stem+".places")/sizeof(exact::Placement));
  std::vector<int> ids;
  for (const auto& p:map) {
    int v=lookup(index,p);
    // The recorder stores next-volume probes outside the calorimeters
    // in the same file as physical pre-step volumes.
    if (v>=0) require(m.geometry.nodes[v].couple==p.couple,"material");
    ids.push_back(v);
  }
  std::vector<char> a(4<<20),b(4<<20);
  std::ifstream raw,labels;
  raw.rdbuf()->pubsetbuf(a.data(),a.size());
  labels.rdbuf()->pubsetbuf(b.data(),b.size());
  raw.open(stem+".input",std::ios::binary);
  labels.open(stem+".ref",std::ios::binary);
  int error=0,expected=askHost;
  ChargedNavigator charged{nav,2,&error,true,nullptr};
  Bound cache[2]{};
  exact::Input s{},prior{};
  exact::Reference label{};
  while (raw.read(reinterpret_cast<char*>(&s),sizeof(s))) {
    require(bool(labels.read(reinterpret_cast<char*>(&label),sizeof(label))),"label");
    require(s.event==label.event && s.track==label.track && s.step==label.step,"step alignment");
    auto& row=rows[s.event];
    ++row.input;
    int v=ids.at(s.volume);
    require(v>=0 && map.at(s.volume).couple==m.geometry.nodes[v].couple,"pre-step placement");
    bool next=s.event==prior.event && s.track==prior.track && s.step==prior.step+1;
    if (next && expected>=0) {++row.compared; row.wrong+=expected!=v;}
    expected=askHost;
    int mc=m.geometry.nodes[v].couple;
    bool tungsten=mc==15 && s.pdg==11 && s.energy>=1. && s.energy<10. &&
                  !s.boundary && s.safety>=0.001 && s.safety<0.1;
    bool zero=s.boundary && !s.rest && label.geometric<1.e-9;
    for (int k=0;k<2;++k) if (!next || s.left[k]<0 || mc!=15 || s.pdg!=11)
      cache[k]={farAway,0.,-1};
    if (zero || tungsten) {
      Particle p{};
      p.id={unsigned(s.event),unsigned(s.track),0,unsigned(s.track),s.pdg,0};
      p.placement=v;
      p.position=s.pos; p.direction=s.dir;
      p.timeNs=s.time; p.kineticMeV=s.energy;
      p.weight=1.; p.step=s.step-1; p.firstScatter=s.first; p.rangeAtEntry=s.initial;
      p.rangeFactor=s.factor; p.minimum=s.minimum; p.boundary=s.boundary; p.atRest=s.rest;
      for (int k=0;k<5;++k)
        p.depth[k]=s.left[k]<0 ? -1 : std::max(0.,s.left[k]-(s.mfp[k]>0 ? s.previous/s.mfp[k] : 0.));
      for (int k=0;k<2;++k) p.cache[k]=cache[k];
      if (zero) {
        ++row.zero;
        auto r=replay(m,charged,p,0);
        if (r.transfer==Transfer::ambiguous) ++row.zHost;
        else {
          auto& t=r.next;
          if (r.process!=-3 || r.path!=0. || r.geometric!=0. || r.deposit!=0. ||
              t.position.x!=s.pos.x || t.position.y!=s.pos.y || t.position.z!=s.pos.z ||
              t.kineticMeV!=s.energy || t.timeNs!=s.time || t.step!=p.step+1) ++row.changed;
          expected=t.placement;
        }
      } else {
        ++row.tungsten;
        auto reset=p;
        reset.cache[1]={farAway,0.,-1};
        for (int j=0;j<trials;++j) {
          auto r=replay(m,charged,p,j);
          if (r.transfer==Transfer::ambiguous) {++row.wHost; break;}
          auto no=replay(m,charged,reset,j);
          require(no.transfer!=Transfer::ambiguous,"changed selection");
          if (!j) {
            row.truth+=label.physical;
            row.reused+=r.next.cache[1].energy==cache[1].energy && cache[1].rate>0;
          }
          row.normal[j]+=r.path;
          row.cleared[j]+=no.path;
        }
      }
    }
    if (mc==15 && s.pdg==11 && !s.rest)
      for (int k=0;k<2;++k)
        m.loss.materials[mc].process[0][k].update(m.loss.knots,mc,s.energy,cache[k]);
    prior=s;
  }
  require(!error && raw.eof() && labels.peek()==EOF,"navigation or file mismatch");
  return rows;
}
void checkBoundary(fs::path root) {
  auto geo=root/"geo-63090933/geometry.bin";
  auto m=importModels(root/"cpu-63085096",geo,root/"align-63089643.out");
  std::ifstream f(geo,std::ios::binary);
  auto h=take<Header>(f,1).at(0);
  auto nodes=take<Node>(f,h.nodes);
  auto faces=take<Face>(f,h.faces);
  verifyStacks(nodes,faces);
  auto links=neighbors(nodes,faces,h.tolerance/2);
  auto index=paths(nodes);
  Navigator nav{m.geometry,links.data()};
  std::array<std::future<std::map<int,Totals>>,16> tasks;
  for (int i=0;i<16;++i)
    tasks[i]=std::async(std::launch::async,runFile,root/"cpu-63087865/record",i,std::ref(m),std::cref(index),nav);
  std::ofstream out("boundary.csv");
  out<<"event,input,tungsten,w_host,zero,z_host,compared,wrong,changed,reused,truth";
  for (int j=0;j<trials;++j) out<<",live"<<j<<",reset"<<j;
  out<<'\n'<<std::setprecision(17);
  for (auto& t:tasks) for (auto& [i,r]:t.get()) {
    out<<i<<','<<r.input<<','<<r.tungsten<<','<<r.wHost<<','<<r.zero<<','<<r.zHost<<','<<r.compared
       <<','<<r.wrong<<','<<r.changed<<','<<r.reused<<','<<r.truth;
    for (int j=0;j<trials;++j) out<<','<<r.normal[j]<<','<<r.cleared[j];
    out<<'\n';
  }
  out.close(); require(bool(out),"result");
}
}
int main(int argc,char** argv) {
  require(argc==2,"boundary ASTRA");
  odd::checkBoundary(argv[1]);
}
