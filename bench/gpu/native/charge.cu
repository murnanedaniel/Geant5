#include "lepton.cuh"
#include "../shower/cost.hh"
#include <cub/device/device_radix_sort.cuh>
#include <numeric>
#include <iomanip>
namespace odd {
__global__ void classify(Geometry geo,const Particle* particles,int count,int* keys,int* index) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if (i>=count) return;
  keys[i]=bucket(particles[i],geo);
  index[i]=i;
}
template<int Band>
__global__ void step(Tables db,const Particle* p,const int* index,const int* keys,int count,Outcome* result) {
  int j=blockIdx.x*blockDim.x+threadIdx.x;
  if (j>=count) return;
  if constexpr (Band>=0) if ((keys[j]>>13)!=Band) return;
  int i=index ? index[j] : j;
  result[i]=transportCharge<Band>(db,p[i]);
}
__global__ void reference(Tables db,const Particle* tracks,int n,Outcome* out) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if (i>=n) return;
  auto& p=tracks[i];
  g5c::Rng stream{unsigned(p.id.event),unsigned(p.id.track),unsigned(p.nextRandomBlock),unsigned(p.step),4,{},0};
  G4HepEmRandomEngine engine(&stream);
  auto r=electronStep(db.model,p,engine);
  r.draws=stream.draws;
  r.next.nextRandomBlock=stream.c0;
  out[i]=r;
}
using Count=unsigned long long;
__global__ void checkStep(const Particle* p,const exact::Reference* ref,const Outcome* standard,
                          const Outcome* test,int n,Count* errors) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if (i>=n) return;
  auto& a=test[i];
  const auto& s=p[i];
  if (ref[i].event!=s.id.event || ref[i].track!=s.id.track || ref[i].step!=s.step+1)
    atomicAdd(errors+0,1ull);
  if (!cost::same(a,standard[i])) atomicAdd(errors+1,1ull);
  auto b=balance(s,a);
  if (a.transfer==Transfer::invalid || a.transfer==Transfer::locate ||
      !isfinite(b.error()) || fabs(b.error())>1.e-10*fmax(1.,b.incident))
    atomicAdd(errors+2,1ull);
  bool host=a.transfer==Transfer::ambiguous;
  if (host) atomicAdd(errors+3,1ull);
  if (ref[i].geometric<1.e-9 && !s.atRest && s.boundary) {
    atomicAdd(errors+4,1ull);
    if (!host && a.geometric>=1.e-9) atomicAdd(errors+5,1ull);
  }
  if (s.atRest) atomicAdd(errors+6,1ull);
  if (a.process==-3) atomicAdd(errors+7,1ull);
}
struct Path {
  double reference,actual;
  int event,medium,pdg,band,process,secondaries;
};
__global__ void project(Geometry g,const Particle* p,const exact::Reference* ref,const Outcome* out,int n,Path* rows) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if (i>=n) return;
  auto& a=out[i]; auto& t=p[i];
  int band=t.kineticMeV<1 ? 0 : t.kineticMeV<10 ? 1 : t.kineticMeV<100 ? 2 : 3;
  rows[i]={ref[i].physical,a.path,int(t.id.event),g.nodes[t.placement].couple,t.id.pdg,band,
           a.transfer==Transfer::ambiguous ? -99 : a.process,a.count};
}
struct Total { long count{},children{}; double cpu{},gpu{}; };
void run(fs::path root,fs::path input,int rank) {
  auto db=init(root);
  const int batch=1<<20, block=128;
  auto* p=allocate<Particle>(batch);
  auto* ref=allocate<exact::Reference>(batch);
  auto* a=allocate<Outcome>(batch);
  auto* b=allocate<Outcome>(batch);
  auto* keys=allocate<int>(2*batch);
  auto* indices=allocate<int>(2*batch);
  auto* err=allocate<Count>(8);
  auto* rows=allocate<Path>(batch);
  std::vector<Particle> host(batch);
  std::vector<exact::Reference> labels(batch);
  std::vector<Path> measure(batch);
  std::map<std::tuple<int,int,int,int,int>,Total> hist;
  std::size_t bytes=0;
  auto sort=[&](void* temp,int n) {
    check(cub::DeviceRadixSort::SortPairs(temp,bytes,keys,keys+batch,indices,indices+batch,n,0,14));
  };
  sort(nullptr,batch);
  auto* storage=allocate<unsigned char>(bytes);
  auto launch=[&](int mode,int n) {
    int grid=(n+block-1)/block;
    if (mode==0) reference<<<grid,block>>>(db,p,n,a);
    if (mode==1) step<-1><<<grid,block>>>(db,p,nullptr,nullptr,n,b);
    if (mode>=2) {
      classify<<<grid,block>>>(db.nav.geo,p,n,keys,indices);
      sort(storage,n);
      if (mode==2) step<-1><<<grid,block>>>(db,p,indices+batch,keys+batch,n,b);
      else {
        step<0><<<grid,block>>>(db,p,indices+batch,keys+batch,n,b);
        step<1><<<grid,block>>>(db,p,indices+batch,keys+batch,n,b);
      }
    }
  };
  double ms[4]{};
  long count=0;
  cudaEvent_t start,stop;
  check(cudaEventCreate(&start)); check(cudaEventCreate(&stop));
  for (int file=rank;file<16;file+=4) {
    auto stem=std::to_string(file);
    auto source=input/(stem+".particles");
    std::ifstream data(source,std::ios::binary);
    std::ifstream truth(root/"cpu-63085096/record"/(stem+".ref"),std::ios::binary);
    auto remaining=fs::file_size(source)/sizeof(Particle);
    for (;remaining;) {
      int n=std::min<std::size_t>(batch,remaining);
      count+=n; remaining-=n;
      require(bool(data.read(reinterpret_cast<char*>(host.data()),sizeof(Particle)*n)),"charged inputs");
      require(bool(truth.read(reinterpret_cast<char*>(labels.data()),sizeof(exact::Reference)*n)),"charged labels");
      check(cudaMemcpy(p,host.data(),n*sizeof(Particle),cudaMemcpyHostToDevice));
      check(cudaMemcpy(ref,labels.data(),n*sizeof(exact::Reference),cudaMemcpyHostToDevice));
      launch(0,n);
      for (int mode=1;mode<=3;++mode) {
        check(cudaMemset(err,0,8*sizeof(Count)));
        launch(mode,n);
        checkStep<<<(n+127)/128,128>>>(p,ref,a,b,n,err);
        Count e[8];
        check(cudaMemcpy(e,err,sizeof e,cudaMemcpyDeviceToHost));
        std::cout<<"audit "<<mode<<" file "<<file<<" n "<<n<<" key "<<e[0]<<" changed "<<e[1]<<" invalid "<<e[2]
                 <<" handback "<<e[3]<<" zeros "<<e[4]<<" lost "<<e[5]<<" rest "<<e[6]<<" exits "<<e[7]<<std::endl;
        require(!e[0] && !e[2] && !e[5],"charged validation");
        if (e[1]) ms[mode]=-1;
      }
      for (int mode=0;mode<4;++mode) {
        if (ms[mode]<0) continue;
        launch(mode,n);
        std::array<float,7> times;
        for (auto& t:times) {
          check(cudaEventRecord(start)); launch(mode,n);
          check(cudaEventRecord(stop)); check(cudaEventSynchronize(stop));
          check(cudaEventElapsedTime(&t,start,stop));
        }
        std::sort(times.begin(),times.end()); ms[mode]+=times[3];
      }
      project<<<(n+127)/128,128>>>(db.nav.geo,p,ref,a,n,rows);
      check(cudaMemcpy(measure.data(),rows,n*sizeof(Path),cudaMemcpyDeviceToHost));
      for (int j=0;j<n;++j) {
        auto& r=measure[j];
        auto& h=hist[{r.event,r.medium,r.pdg,r.band,r.process}];
        ++h.count; h.children+=r.secondaries; h.cpu+=r.reference; h.gpu+=r.actual;
      }
    }
  }
  std::ofstream csv("charged-"+std::to_string(rank)+".csv");
  csv<<"event,medium,pdg,band,process,count,children,cpu_path,device_path\n"<<std::setprecision(15);
  for (auto& [key,h]:hist) {
    auto [i,m,pdg,band,process]=key;
    csv<<i<<','<<m<<','<<pdg<<','<<band<<','<<process<<','<<h.count<<','<<h.children<<','<<h.cpu<<','<<h.gpu<<'\n';
  }
  csv.close(); require(bool(csv),"histogram");
  for (int mode=0;mode<4;++mode)
    std::cout<<"cost "<<mode<<" inputs "<<count<<" ms "<<ms[mode]<<" ns "<<ms[mode]*1.e6/count<<std::endl;
}
}
int main(int argc,char** argv) {
  require(argc==4,"charge ASTRA PACK RANK");
  odd::run(argv[1],argv[2],std::stoi(argv[3]));
}
