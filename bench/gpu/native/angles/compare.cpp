#include "../../shower/check_host.cpp"
#include "../input.hh"
#include <iomanip>
void official(double,double,const double*,double*,double (*)(void*),void*);
void version(double);
namespace odd {
double draw(void* p) {return static_cast<g5c::Rng*>(p)->u();}
struct Sums { long n{},emitted{},above{},disagree{},candidate{},counted{}; double max{},ref{},model{},fresh{}; };
struct Row {
  int event,track,pdg,step,call,process,status,couple,volume,nsec,draws,planes;
  Vec start; double time; Vec end; double post;
  double energy,after,deposit,length,safety;
  Vec dir,finalDir;
};
struct Daughter {
  int event,parent,step,pdg,process,pad;
  double energy; Vec position; double time; Vec dir;
};
static_assert(sizeof(Row)==200 && sizeof(Daughter)==88);
void run(fs::path root) {
  version(exact::mass);
  auto m=importModels(root/"cpu-63085096",root/"geo-63090933/geometry.bin",root/"align-63089643.out");
  std::array<Sums,16> data{};
  std::map<int,int> mapping;
  std::ifstream names(root/"align-63089643.out");
  std::string line;
  while (std::getline(names,line)) {
    std::istringstream is(line);
    int job,a,b;std::string name;long n;
    if ((is>>job>>name>>a>>b>>n) && job==63085096) mapping[a]=b;
  }
  for (int file=0;file<16;++file) {
    std::string suffix="_116_"+std::to_string(file)+".bin";
    auto source=root/"cpu-63085096/record";
    std::vector<char> raw(4<<20),sec(4<<20);
    std::ifstream steps,children;
    steps.rdbuf()->pubsetbuf(raw.data(),raw.size());
    children.rdbuf()->pubsetbuf(sec.data(),sec.size());
    steps.open(source/("steps"+suffix),std::ios::binary);
    children.open(source/("secs"+suffix),std::ios::binary);
    Row s;
    std::vector<Daughter> daughters;
    while (steps.read(reinterpret_cast<char*>(&s),sizeof s)) {
      daughters.resize(s.nsec);
      if (s.nsec) require(bool(children.read(reinterpret_cast<char*>(daughters.data()),s.nsec*sizeof(Daughter))),"daughter");
      if (s.pdg!=22 || s.process!=2012) continue;
      auto& t=data.at(s.event);
      ++t.n;
      Particle p{};
      p.id.pdg=22; p.position=s.end; p.direction=s.dir; p.kineticMeV=s.energy;
      p.placement=m.geometry.locate(s.end,s.dir);
      require(p.placement>=0 && m.geometry.nodes[p.placement].couple==mapping.at(s.couple),"material");
      const double d[]={s.dir.x,s.dir.y,s.dir.z};
      double u[3];
      g5c::Rng r{unsigned(s.event+65536),unsigned(s.track),1,unsigned(s.step),4,{},0};
      auto reference=r;
      G4HepEmRandomEngine engine(&r);
      Outcome o{}; o.next=p;
      samplePhoton(m,p,o,Process::photoelectric,engine);
      require(o.process==2012 && o.count<=1 && o.transfer!=Transfer::invalid,"photoelectric");
      if (o.count==1) {
        ++t.emitted;
        const auto& a=o.children[0];
        // The first two draws select the atom and shell.
        reference.u(); reference.u();
        official(s.energy,a.energy,d,u,draw,&reference);
        t.disagree+=reference.draws!=r.draws;
        double err=std::max({fabs(u[0]-a.direction.x),fabs(u[1]-a.direction.y),fabs(u[2]-a.direction.z)});
        require(std::isfinite(err),"finite");
        t.max=std::max(t.max,err);
        if (a.energy>=0.3) {++t.candidate; t.model+=1-dot(s.dir,a.direction);}
      }
      for (const auto& a:daughters) {
        require(a.event==s.event && a.parent==s.track && a.step==s.step && a.pdg==11,"link");
        if (a.energy<0.3) continue;
        ++t.above;
        t.ref+=1-dot(s.dir,a.dir);
        for (int rep=0;rep<32;++rep) {
          g5c::Rng random{unsigned(s.event+(rep+128)*65536),unsigned(s.track),0,unsigned(s.step),4,{},0};
          official(s.energy,a.energy,d,u,draw,&random);
          t.fresh+=(1-dot(s.dir,{u[0],u[1],u[2]}))/32;
          ++t.counted;
        }
      }
    }
    require(steps.eof() && children.peek()==EOF,"input");
    std::cout<<"finished "<<file<<std::endl;
  }
  std::ofstream out("angle.csv");
  out<<"event,photo,emitted,above,disagree,candidate,trials,max,ref,model,fresh\n"<<std::setprecision(17);
  for (int i=0;i<16;++i) {
    const auto& r=data[i];
    out<<i<<','<<r.n<<','<<r.emitted<<','<<r.above<<','<<r.disagree<<','<<r.candidate<<','<<r.counted<<','
       <<r.max<<','<<r.ref<<','<<r.model<<','<<r.fresh<<'\n';
  }
  out.close();require(bool(out),"output");
}
}
int main(int argc,char** argv) {
  require(argc==2,"compare ASTRA");
  odd::run(argv[1]);
}
