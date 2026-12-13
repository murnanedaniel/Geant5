#include <cstring>
#include "flight.cuh"
#include <iomanip>
namespace odd {
struct Audit {
  double residual,energy;
  int process,material;
};
__global__ void audit(Models model,const Ray* rays,const Stop* stops,const Outcome* out,Audit* report,int n) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if (i>=n) return;
  auto& s=stops[i];
  auto& y=out[i];
  double delta=balance(state(rays[i],s),y).error();
  int code=y.transfer==Transfer::nuclear ? 4121 : y.process;
  if (y.transfer==Transfer::invalid || y.next.id.track!=unsigned(rays[i].track) ||
      y.next.step!=unsigned(rays[i].serial)+s.steps || y.count>2 || !isfinite(s.path+s.time+delta+y.next.kineticMeV) ||
      fabs(delta)>1.e-10*fmax(1.,rays[i].energy)) code=-99;
  report[i]={delta,y.next.kineticMeV,code,s.id<0 ? -1 : model.geometry.nodes[s.id].couple};
}
struct Stats { long n{},steps{},direct{}; double path{},energy{}; };
void run(fs::path root,fs::path dir,int rank) {
  auto db=init(root);
  std::vector<Ray> rays;
  std::vector<Label> labels;
  for (int i=rank;i<16;i+=4) {
    append(rays,dir/(std::to_string(i)+".ray"));
    append(labels,dir/(std::to_string(i)+".ref"));
  }
  int n=rays.size();
  require(n>0 && labels.size()==rays.size(),"data size");
  auto* in=upload(rays);
  Work w{allocate<Stop>(n),allocate<int>((bins+1)*n),allocate<int>(bins+1),n};
  auto* out=allocate<Outcome>(n);
  auto* errors=allocate<int>(2);
  auto* test=allocate<Audit>(n);
  check(cudaMemset(errors,0,2*sizeof(int)));
  check(cudaMemset(w.sizes,0,bins*sizeof(int)));
  propagate<true><<<(n+127)/128,128>>>(db,in,n,w,errors);
  finishAll(db.model,in,w,n,out);
  audit<<<(n+127)/128,128>>>(db.model,in,w.stop,out,test,n);
  check(cudaGetLastError());
  int bad[2],sizes[bins];
  check(cudaMemcpy(bad,errors,sizeof bad,cudaMemcpyDeviceToHost));
  check(cudaMemcpy(sizes,w.sizes,sizeof sizes,cudaMemcpyDeviceToHost));
  std::vector<Audit> response(n);
  std::vector<Stop> stops(n);
  check(cudaMemcpy(response.data(),test,sizeof(Audit)*n,cudaMemcpyDeviceToHost));
  check(cudaMemcpy(stops.data(),w.stop,sizeof(Stop)*n,cudaMemcpyDeviceToHost));
  long covered=0,invalid=0,direct=0,total=0;
  double residual=0;
  std::map<std::tuple<int,int,int>,Stats> stats;
  for (int k=0;k<bins;++k) { covered+=sizes[k]; std::cout<<"bin "<<k<<" count "<<sizes[k]<<"\n"; }
  for (int i=0;i<n;++i) {
    const auto& a=response[i];
    const auto& s=stops[i];
    const auto& b=labels[i];
    invalid+=a.process==-99;
    direct+=s.direct;
    total+=s.steps;
    residual=std::max(residual,fabs(a.residual));
    auto& x=stats[{rays[i].event,0,b.process}];
    auto& y=stats[{rays[i].event,1,a.process}];
    ++x.n; x.steps+=b.steps+b.planes; x.path+=b.length; x.energy+=b.energy;
    ++y.n; y.steps+=s.steps; y.direct+=s.direct; y.path+=s.path; y.energy+=a.energy;
  }
  std::cout<<"rank "<<rank<<" rays "<<n<<" steps "<<total<<" direct "<<direct<<" covered "<<covered
           <<" invalid "<<invalid<<" max_residual "<<residual<<" bad_crossings "<<bad[0]<<" bad_rates "<<bad[1]<<std::endl;
  require(!bad[0] && !bad[1] && !invalid && covered==n,"validation failed");
  std::ofstream rows("rows-"+std::to_string(rank)+".csv");
  rows<<"event,side,process,count,steps,direct,path,energy\n"<<std::setprecision(17);
  for (auto [k,x]:stats) rows<<std::get<0>(k)<<','<<std::get<1>(k)<<','<<std::get<2>(k)<<','<<x.n<<','<<x.steps<<','<<x.direct<<','<<x.path<<','<<x.energy<<'\n';
  rows.close(); require(bool(rows),"rows");
  cudaEvent_t begin,mid,end;
  check(cudaEventCreate(&begin)); check(cudaEventCreate(&mid)); check(cudaEventCreate(&end));
  for (int mode=0;mode<2;++mode) {
    trace(db,in,n,w,mode!=0);
    finishAll(db.model,in,w,n,out);
    std::vector<Stop> current(n);
    check(cudaMemcpy(current.data(),w.stop,n*sizeof(Stop),cudaMemcpyDeviceToHost));
    for (int i=0;i<n;++i) require(!std::memcmp(&current[i],&stops[i],sizeof(Stop)),"changed photon flight");
    int retries;
    check(cudaMemcpy(&retries,w.sizes+bins,sizeof(int),cudaMemcpyDeviceToHost));
    std::cout<<"mode "<<mode<<" retry "<<retries<<std::endl;
    for (int rep=-1;rep<7;++rep) {
      check(cudaEventRecord(begin));
      trace(db,in,n,w,mode!=0);
      check(cudaEventRecord(mid));
      finishAll(db.model,in,w,n,out);
      check(cudaEventRecord(end));
      check(cudaEventSynchronize(end));
      float all,flight;
      check(cudaEventElapsedTime(&all,begin,end)); check(cudaEventElapsedTime(&flight,begin,mid));
      std::cout<<"timing "<<rep<<" rank "<<rank<<" flights_ms "<<flight<<" mode "<<mode<<" total_ms "<<all<<std::endl;
    }
  }
}
}
int main(int argc,char** argv) {
  require(argc==4,"photons ASTRA INPUT RANK");
  odd::run(argv[1],argv[2],std::stoi(argv[3]));
}
