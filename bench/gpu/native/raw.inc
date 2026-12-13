// The input event number still selects the Philox stream after grouping.
__global__ void unpack(const Bank* raw,Particle* out,int n,const Particle* control,int* invalid) {
  int i=blockIdx.x*blockDim.x+threadIdx.x;
  if (i>=n) return;
  const auto& x=raw[i];
  Particle p{};
  p.id={unsigned(x.event),unsigned(x.track),unsigned(x.parent),unsigned(x.track),x.pdg,x.type*1000+x.subtype};
  p.timeNs=x.time;
  p.weight=x.weight;
  p.position=x.pos;
  p.kineticMeV=x.energy;
  p.boundary=(x.flag&3)==1;
  p.placement=askHost;
  p.firstScatter=true;
  p.rangeFactor=0.04;
  for (auto& y:p.cache) y={farAway,0.,-1};
  for (auto& y:p.depth) y=-1.;
  const double xx=double(x.x)*x.x,yy=double(x.y)*x.y,zz=double(x.z)*x.z;
  double norm=__dsqrt_rn(__dadd_rn(__dadd_rn(xx,yy),zz));
  p.direction={__ddiv_rn(x.x,norm),__ddiv_rn(x.y,norm),__ddiv_rn(x.z,norm)};
  if (control) {
    Outcome a{},b{};
    a.next=control[i]; b.next=p;
    if (!cost::same(a,b)) atomicAdd(invalid,1);
  }
  out[i]=p;
}
using RawSets=std::array<std::vector<Bank>,8>;
RawSets sourceRecords(fs::path path) {
  std::ifstream file(path,std::ios::binary);
  auto head=take<std::int64_t>(file,130);
  require(head[0]==128 && head[1]==0 && head[129]==5181324 && std::is_sorted(head.begin()+1,head.end()),"header");
  auto raw=take<Bank>(file,head.back());
  require(file.peek()==EOF,"input remainder");
  auto start=Clock::now();
  std::array<double,128> energy{};
  std::array<int,128> order{},tag{};
  for (int e=0;e<128;++e) {
    order[e]=e;
    for (int i=head[e+1];i<head[e+2];++i) {
      auto& x=raw[i];
      require(x.event==e && x.energy>0,"malformed event");
      energy[e]+=x.energy+rest(x.pdg);
    }
  }
  std::stable_sort(order.begin(),order.end(),[&](int a,int b){return energy[a]>energy[b];});
  int size[8]{},total[8]{};
  double work[8]{};
  for (int e:order) {
    int target=-1;
    for (int j=0;j<8;++j) if (size[j]<16 && (target<0 || work[j]<work[target])) target=j;
    require(target>=0,"slot");
    tag[e]=target;
    ++size[target]; work[target]+=energy[e]; total[target]+=head[e+2]-head[e+1];
  }
  auto tagMs=ms(start);
  RawSets result;
  std::future<void> jobs[8];
  for (int j=0;j<8;++j) jobs[j]=std::async(std::launch::async,[&,j]{
    result[j].reserve(total[j]);
    for (int e=0;e<128;++e) if (tag[e]==j)
      result[j].insert(result[j].end(),raw.begin()+head[e+1],raw.begin()+head[e+2]);
    require(size[j]==16 && result[j].size()==total[j],"group length");
  });
  for (auto& job:jobs) job.get();
  std::cout<<"raw_grouping_ms "<<tagMs<<" raw_preparation_ms "<<ms(start)
           <<" input_bytes "<<raw.size()*sizeof(Bank)<<std::endl;
  return result;
}
