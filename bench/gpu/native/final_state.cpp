#include "../shower/check_host.cpp"
#include <iomanip>
#include <future>
namespace odd {
using namespace shower;
struct Sample {
  int event,track,pdg,step,call,process,status,couple,volume,nsec,draws,planes;
  Vec start; double time; Vec end; double post;
  double energy,after,deposit,length,safety;
  Vec dir,finalDir;
};
struct Daughter {
  int event,parent,step,pdg,process,pad;
  double energy;
  Vec position;
  double time;
  Vec dir;
};
static_assert(sizeof(Sample)==200 && sizeof(Daughter)==88);
constexpr int trials=8;
struct Sums {
  double remaining{},deposit{},photAngle{},childCount{},electron{},positron{},eCount{},eAngle{},pAngle{};
  void emitted(const Sample& s,int pdg,double kinetic,const Vec& direction,double scale) {
    childCount+=scale;
    if (pdg==11) {
      electron+=scale*kinetic;
      if (kinetic>=0.3) {
        eCount+=scale;
        eAngle+=scale*(1.-dot(s.dir,direction));
      }
    } else {
      require(pdg==-11,"unexpected daughter");
      positron+=scale*kinetic;
      pAngle+=scale*(1.-dot(s.dir,direction));
    }
  }
  void photon(const Sample& s,double energy,double local,Vec dir,double scale) {
    remaining+=scale*energy/s.energy;
    deposit+=scale*local;
    if (energy>0) photAngle+=scale*(1.-dot(s.dir,dir));
  }
  void write(std::ostream& f) const {
    f<<','<<remaining<<','<<deposit<<','<<photAngle<<','<<childCount<<','<<electron<<','<<positron
     <<','<<eCount<<','<<eAngle<<','<<pAngle;
  }
};
struct Pair { long n{},missing{}; Sums ref,model; };
using Groups=std::map<std::tuple<int,int,int,int>,Pair>;
Groups run(fs::path root,int file,Models& m,const std::map<int,int>& remap) {
  Groups data;
  std::vector<char> buffer(4<<20),secondary(4<<20);
  std::ifstream input,daughters;
  input.rdbuf()->pubsetbuf(buffer.data(),buffer.size());
  daughters.rdbuf()->pubsetbuf(secondary.data(),secondary.size());
  auto suffix="_116_"+std::to_string(file)+".bin";
  input.open(root/("steps"+suffix),std::ios::binary);
  daughters.open(root/("secs"+suffix),std::ios::binary);
  Sample s{};
  std::vector<Daughter> children;
  while (input.read(reinterpret_cast<char*>(&s),sizeof(s))) {
    require(s.nsec>=0 && s.nsec<100000,"multiplicity");
    children.resize(s.nsec);
    if (s.nsec) require(bool(daughters.read(reinterpret_cast<char*>(children.data()),s.nsec*sizeof(Daughter))),"short daughters");
    for (auto& d:children)
      require(d.event==s.event && d.parent==s.track && d.step==s.step,"daughter identity");
    if (s.pdg!=22 || s.process==1091 || s.process==4121) continue;
    require(s.process>=2011 && s.process<=2014,"gamma process");
    Process process=s.process==2011 ? Process::rayleigh : s.process==2012 ? Process::photoelectric :
                    s.process==2013 ? Process::compton : Process::pair;
    int mc=remap.at(s.couple);
    int band=s.energy<0.15 ? 0 : s.energy<2*exact::mass ? 1 : s.energy<100 ? 2 : 3;
    auto& t=data[{s.event,s.process,band,mc}];
    Particle p{};
    p.id={unsigned(s.event),unsigned(s.track),0,unsigned(s.track),22,0};
    p.position=s.end; p.timeNs=s.post; p.direction=s.dir; p.kineticMeV=s.energy; p.weight=1.;
    p.placement=m.geometry.locate(p.position,p.direction);
    if (p.placement<0 || m.geometry.nodes[p.placement].couple!=mc) {++t.missing;continue;}
    ++t.n;
    t.ref.photon(s,s.after,s.deposit,s.finalDir,1.);
    for (auto& d:children) t.ref.emitted(s,d.pdg,d.energy,d.dir,1.);
    for (int j=0;j<trials;++j) {
      g5c::Rng rng{unsigned(s.event+65536*(j+1)),unsigned(s.track),1,unsigned(s.step),4,{},0};
      G4HepEmRandomEngine engine(&rng);
      Outcome out{};
      out.next=p;
      samplePhoton(m,p,out,process,engine);
      require(out.process==s.process && (out.transfer==Transfer::none || out.transfer==Transfer::vacancy),"unsupported process");
      require(fabs(balance(p,out).error())<1.e-10*std::max(1.,s.energy),"energy");
      // The independent activation check found no fluorescent couple.
      t.model.photon(s,out.next.kineticMeV,out.deposit+out.vacancyEnergy,out.next.direction,1./trials);
      for (int k=0;k<out.count;++k) {
        auto& d=out.children[k];
        t.model.emitted(s,d.pdg,d.energy,d.direction,1./trials);
      }
      if (out.dropped>0.) {
        require(out.dropped<0.3,"drop threshold");
        t.model.emitted(s,11,out.dropped,{},1./trials);
      }
    }
  }
  require(input.eof() && daughters.peek()==EOF && !data.empty(),"file pairing");
  return data;
}
void measure(fs::path a) {
  auto m=importModels(a/"cpu-63085096",a/"geo-63090933/geometry.bin",a/"align-63089643.out");
  std::ifstream in(a/"align-63089643.out");
  std::map<int,int> index;
  std::string line;
  while (std::getline(in,line)) {
    std::istringstream ls(line);
    int job,x,y; long n; std::string name;
    if ((ls>>job>>name>>x>>y>>n) && job==63085096) index[x]=y;
  }
  require(index.size()==8,"record map");
  std::array<std::future<Groups>,16> jobs;
  for (int i=0;i<16;++i)
    jobs[i]=std::async(std::launch::async,run,a/"cpu-63085096/record",i,std::ref(m),std::cref(index));
  std::ofstream f("photon.csv");
  f<<"event,process,band,medium,n,missing,side,remaining,deposit,photon_angle,children,electron,positron,e_count,e_angle,p_angle\n";
  f<<std::setprecision(17);
  for (auto& job:jobs) for (auto& [key,t]:job.get()) {
    auto [event,proc,band,medium]=key;
    for (int side=0;side<2;++side) {
      f<<event<<','<<proc<<','<<band<<','<<medium<<','<<t.n<<','<<t.missing<<','<<side;
      (side ? t.model : t.ref).write(f);
      f<<'\n';
    }
  }
  f.close();
  require(bool(f),"output");
}
}
int main(int argc,char** argv) {
  require(argc==2,"final_state ASTRA");
  odd::measure(argv[1]);
}
