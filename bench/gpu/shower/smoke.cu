// One device step on unmodified EM roots from the independent CPU sample.
// Count all exits, unresolved locations, vacancy requests and energy failures.
#include "../exact/device_io.cuh"
#include "photon.cu"
#include "event.hh"

namespace shower {
struct Root {
  int event,track,parent,pdg,kind,process,couple,volume,steps,status;
  double energy;
  Vec position;
  double time;
  Vec direction;
};
static_assert(sizeof(Root)==104);

template<class T> std::vector<T> take(std::istream& f,int count) {
  require(count>0,"empty table");
  std::vector<T> result(count);
  require(bool(f.read(reinterpret_cast<char*>(result.data()),count*sizeof(T))),"truncated table");
  return result;
}

Models importModels(fs::path directory, fs::path geometry, fs::path alignment) {
  std::ifstream placements(geometry,std::ios::binary);
  auto h=take<Header>(placements,1).front();
  require(h.magic==magic && h.roots>0 && h.roots<=h.nodes,"geometry version");
  auto nodes=take<Node>(placements,h.nodes);
  auto faces=take<Face>(placements,h.faces);
  std::ifstream gamma(geometry.string()+".gamma",std::ios::binary);
  auto g=take<GammaHeader>(gamma,1).front();
  require(g.magic==gammaMagic,"gamma version");
  static_assert(exact::electronMassMeV==kElectronMassC2);
  require(g.pairBoundary==2*exact::electronMassMeV,"Geant4 electron mass differs from device");
  auto mats=take<GammaMaterial>(gamma,g.materials);
  auto atoms=take<Atom>(gamma,g.atoms);
  auto shells=take<Shell>(gamma,g.shells);
  auto knots=take<Knot>(gamma,g.knots);
  std::ifstream log(alignment);
  std::string line,name;
  std::map<std::string,int> byName;
  while (std::getline(log,line)) {
    std::istringstream fields(line);
    int job,source,target;
    long count;
    if (fields>>job>>name>>source>>target>>count) {
      if (byName.count(name)) require(byName.at(name)==target,"inconsistent material");
      byName[name]=target;
    }
  }
  std::vector<int> mapping(g.materials,-1);
  std::ifstream names(geometry.string()+".materials");
  int couple;
  while (names>>couple>>name) mapping.at(couple)=byName.at(name);
  for (const auto& n:nodes) if (n.region>=0) {
    require(mapping.at(n.couple)>=0 && mats.at(n.couple).atoms>0,"unmapped region");
    require(n.solid.first+n.solid.inner+n.solid.outer<=h.faces,"invalid face span");
  }
  return {{upload(nodes),upload(faces),h.roots,h.tolerance/2},
          {upload(mats),upload(atoms),upload(shells),upload(knots),
           g.lowBoundary,g.pairBoundary,g.highBoundary},
          load(directory,{}),upload(mapping)};
}

__global__ void place(Geometry geo, Particle* tracks,int n) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if (i<n) tracks[i].placement=geo.locate(tracks[i].position,tracks[i].direction);
}

void run(const Models& models,const std::vector<Particle>& tracks) {
  int n=int(tracks.size());
  require(n>0,"no roots");
  auto* states=upload(tracks);
  auto* result=allocate<Outcome>(n);
  auto* hits=allocate<Contribution>(n);
  auto* status=allocate<Score>(n);
  auto* errors=allocate<double>(n);
  place<<<(n+127)/128,128>>>(models.geometry,states,n);
  check(cudaGetLastError());
  transportStep<<<(n+127)/128,128>>>(models,states,n,result,hits,status,errors);
  check(cudaGetLastError());
  std::vector<Outcome> outcomes(n);
  std::vector<Score> scores(n);
  std::vector<double> balanceError(n);
  check(cudaMemcpy(outcomes.data(),result,n*sizeof(Outcome),cudaMemcpyDeviceToHost));
  check(cudaMemcpy(scores.data(),status,n*sizeof(Score),cudaMemcpyDeviceToHost));
  check(cudaMemcpy(balanceError.data(),errors,n*sizeof(double),cudaMemcpyDeviceToHost));
  std::map<std::pair<int,int>,long> routes;
  int invalid=0, recorded=0, dropped=0, advanced=0;
  double worst=0;
  for (int i=0;i<n;++i) {
    auto& r=outcomes[i];
    ++routes[{tracks[i].id.pdg,int(r.transfer)}];
    if (r.next.step>tracks[i].step) ++advanced;
    if (r.transfer==Transfer::invalid || r.count>2 ||
        !std::isfinite(r.next.kineticMeV+dot(r.next.direction,r.next.direction)+dot(r.next.position,r.next.position))) ++invalid;
    if (r.dropped>0) ++dropped;
    if (scores[i]==Score::recorded) ++recorded;
    worst=std::max(worst,std::abs(balanceError[i]));
  }
  for (auto& [key,value]:routes)
    std::cout << "pdg " << key.first << " transfer " << key.second << " count " << value << '\n';
  std::cout << "inputs " << n << " advanced " << advanced << " contributions " << recorded
            << " dropped " << dropped << " invalid " << invalid << " max_error_MeV " << worst << std::endl;
  require(invalid==0 && advanced>0,"unusable output");
}
}

int main(int argc,char** argv) {
  require(argc==5,"smoke CPU_DIR GEOMETRY ALIGNMENT PARTITION");
  fs::path source=argv[1];
  auto models=shower::importModels(source,argv[2],argv[3]);
  unsigned part=std::stoul(argv[4]);
  std::vector<shower::Particle> tracks;
  std::set<std::pair<int,int>> keys;
  for (const auto& item : fs::directory_iterator(source/"record")) {
    std::string filename=item.path().filename().string();
    if (filename.rfind("tracks_",0)!=0 || item.path().extension()!=".bin") continue;
    int file=std::stoi(item.path().stem().string().substr(filename.rfind('_')+1));
    if (file%4!=part) continue;
    std::vector<shower::Root> roots;
    append(roots,item.path());
    for (auto& a:roots) {
      if (a.kind!=1 && a.kind!=2) continue;
      require(keys.emplace(a.event,a.track).second,"duplicate root");
      shower::Particle p{};
      p.id={std::uint64_t(a.event),std::uint64_t(a.track),std::uint64_t(a.parent),
            std::uint64_t(a.track),a.pdg,a.process};
      p.position=a.position;
      p.direction=a.direction;
      p.timeNs=a.time;
      p.kineticMeV=a.energy;
      p.weight=1;
      p.firstScatter=true;
      p.atRest=a.pdg==-11 && a.energy==0;
      p.boundary=a.kind==2;
      p.rangeFactor=0.04;
      for (double& d:p.depth) d=-1;
      tracks.push_back(p);
    }
  }
  shower::run(models,tracks);
}
