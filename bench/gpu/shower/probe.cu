// Untimed interventions on the step A validation set. Reference fields
// are used only for diagnosis. No path is fed back to a shower.
#include "load.cuh"
#include <iomanip>
namespace shower {
struct Probe {
  Input state;
  double ion, brem, reference, saved;
  unsigned index;
  int next;
};
static_assert(sizeof(Probe)==288);
struct Diagnostic {
  double path[8], mfp[2], geometric;
  int target;
  bool bad;
};

__device__ double tungsten(Tables& tables, const Probe& probe, unsigned file, int mode, double* mfp) {
  const auto& s = probe.state;
  unsigned key=0x80000000u | (file<<16) | (probe.index>>20);
  g5c::Rng stream{0x5a17u,key,0,probe.index&0xfffffu,4,{},0};
  G4HepEmRandomEngine rng(&stream);
  G4HepEmElectronTrack e;
  auto* t=e.GetTrack();
  int mc=tables.mapping[15];
  t->SetMCIndex(mc);
  t->SetEKin(s.energy,log(s.energy));
  t->SetCharge(-1.);
  t->SetSafety(mode==4 ? s.safety : s.isotropic);
  t->SetOnBoundary(false);
  auto* history=e.GetMSCTrackData();
  history->fInitialRange=s.initial;
  history->fTlimitMin=s.minimum;
  history->fDynamicRangeFactor=s.factor;
  history->fIsFirstStep=s.first;
  for (int j=0;j<4;++j) t->SetNumIALeft(j<2 ? remaining(s,j,rng) : 1.e20,j);
  EM::HowFarToDiscreteInteraction(&tables.data,&tables.params,&e);
  mfp[0]=t->GetMFP(0);
  mfp[1]=t->GetMFP(1);
  if (mode>=6) {
    bool reused=s.mfp[1]<1.e20 && s.mfp[1]==probe.brem;
    mode=(reused==(mode==6)) ? 2 : 0;
  }
  if (mode>0 && mode<4 && probe.next>=0) {
    const auto& region=tables.params.fParametersPerRegion[tables.data.fTheMatCutData->fMatCutData[mc].fG4RegionIndex];
    double range=e.GetRange();
    double f=region.fDRoverRange;
    double end=region.fFinalRange;
    double limit=range>end ? f*range+(1-f)*end*(2-end/range) : range;
    for (int j=0;j<2;++j) {
      double actual=j==0 ? probe.ion : probe.brem;
      double length=((mode>>j)&1) && actual>0 ? actual : mfp[j];
      if (length<1.e20) limit=fmin(limit,length*t->GetNumIALeft(j));
    }
    e.SetPStepLength(limit);
    t->SetGStepLength(limit);
  }
  if (mode==5) history->fIsFirstStep=true;
  EM::HowFarToMSC(&tables.data,&tables.params,&e,&rng);
  t->SetGStepLength(fmin(s.distance,t->GetGStepLength()));
  EM::UpdatePStepLength(&e);
  return e.GetPStepLength();
}

__global__ void measure(Models models,const Probe* cases,int n,unsigned file,Diagnostic* out) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if (i>=n) return;
  const auto& p=cases[i];
  const auto& s=p.state;
  Diagnostic d{};
  if (!s.boundary) {
    for (int k=0;k<8;++k) d.path[k]=tungsten(models.charged,p,file,k,d.mfp);
  } else {
    // The physical path, not a fresh locate in the outgoing direction,
    // identifies the mother at the start of a boundary step.
    auto crossing=models.geometry.next(s.volume,s.pos,s.dir);
    d.geometric=crossing.distance;
    d.target=crossing.destination;
    d.bad=crossing.destination==askHost;
  }
  out[i]=d;
}
struct Totals {
  long n{}, next{}, same[2]{}, mismatched{}, wrong{}, ambiguous{}, missing{};
  double cpu{}, saved{}, path[8]{}, error{}, largest{};
};
void run(Models& models, const Index& index, fs::path root, fs::path selected, int file) {
  std::vector<Placement> places;
  std::string stem=std::to_string(file);
  append(places,root/"record"/(stem+".places"));
  std::vector<int> ids;
  for (auto& p:places) ids.push_back(lookup(index,p));
  std::vector<Probe> cases;
  append(cases,selected/(stem+".probe"));
  for (auto& p:cases) {
    auto& s=p.state;
    if (!s.boundary) {
      require(places.at(s.volume).couple==15 && s.pdg==11,"wrong tungsten state");
      continue;
    }
    s.volume=ids.at(s.volume);
    require(s.volume>=0,"unresolved initial placement");
    if (p.next>=0) p.next=ids.at(p.next);
  }
  int n=int(cases.size());
  Probe* input=upload(cases);
  Diagnostic* target=allocate<Diagnostic>(n);
  measure<<<(n+127)/128,128>>>(models,input,n,file,target);
  check(cudaGetLastError());
  std::vector<Diagnostic> answer(n);
  check(cudaMemcpy(answer.data(),target,n*sizeof(Diagnostic),cudaMemcpyDeviceToHost));
  check(cudaFree(input));
  check(cudaFree(target));
  std::ofstream exceptions(stem+".exception",std::ios::binary);
  std::map<std::pair<int,int>,Totals> rows;
  for (int i=0;i<n;++i) {
    auto& p=cases[i];
    auto& d=answer[i];
    int category=p.state.boundary ? (p.reference<1.e-9 ? 1 : 2) : 0;
    auto& t=rows[{p.state.event,category}];
    ++t.n;
    if (p.next>=0) ++t.next;
    t.cpu+=p.reference;
    t.saved+=p.saved;
    if (category) {
      if (d.bad || (category==1 && (d.geometric>=1.e-9 || (p.next>=0 && p.next!=d.target))) ||
          (category==2 && d.geometric<1.e-9)) {
        exceptions.write(reinterpret_cast<const char*>(&p),sizeof(p));
      }
      t.ambiguous+=d.bad;
      if (category==1) {
        t.missing+=(d.bad || d.geometric>=1.e-9);
        t.wrong+=p.next>=0 && p.next!=d.target;
      } else t.wrong+=(!d.bad && d.geometric<1.e-9);
    } else {
      double delta=std::abs(d.path[0]-p.saved);
      t.mismatched+=delta>1.e-10;
      t.error+=delta;
      t.largest=std::max(t.largest,delta);
      for (int k=0;k<8;++k) {
        require(std::isfinite(d.path[k]) && d.path[k]>=0,"invalid path");
        t.path[k]+=d.path[k];
      }
      for (int k=0;k<2;++k)
        if (p.next>=0 && p.state.mfp[k]<1.e20 && p.state.mfp[k]==(k ? p.brem : p.ion))
          ++t.same[k];
    }
  }
  exceptions.close();
  require(bool(exceptions),"exceptions write");
  std::ofstream out(stem+".txt");
  out<<std::setprecision(17);
  for (auto& [key,t]:rows) {
    out<<key.first<<' '<<key.second<<' '<<t.n<<' '<<t.next<<' '<<t.same[0]<<' '<<t.same[1]<<' '
       <<t.mismatched<<' '<<t.wrong<<' '<<t.ambiguous<<' '<<t.missing<<' '<<t.cpu<<' '<<t.saved;
    for (double v:t.path) out<<' '<<v;
    out<<' '<<t.error<<' '<<t.largest<<'\n';
  }
  out.close();
  require(bool(out),"diagnostic write");
  std::cout<<"file "<<file<<" cases "<<n<<std::endl;
}
}
int main(int argc,char** argv) {
  require(argc==4,"probe ASTRA SELECT_DIR DEVICE");
  fs::path a=argv[1],root=a/"cpu-63087865";
  shower::Index paths;
  auto models=shower::importModels(root,a/"geo-63090933/geometry.bin",a/"align-63089643.out",&paths);
  for (int j=std::stoi(argv[3]);j<16;j+=4) shower::run(models,paths,root,argv[2],j);
}
