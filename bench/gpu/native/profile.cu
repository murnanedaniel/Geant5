// Place timing markers between stages of a separate diagnostic graph.
// This graph does not supply the headline cost.
#define main original_driver
#include "loop.cu"
#undef main
namespace odd {
constexpr int maxSamples=4096;
struct Stamp { U64 t[9]; int charged,photon,retry,sizes[bins]; };
__global__ void marker(Device d,Stamp* all,int k) {
  int index=d.c->iteration;
  if (index>=maxSamples) return;
  Stamp& r=all[index];
  U64 t;
  asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(t));
  r.t[k]=t;
  if (!k) {
    r.charged=d.c->n[index&1].charged;
    r.photon=d.c->n[index&1].photon;
  }
  if (k==8) {
    for (int i=0;i<bins;++i) r.sizes[i]=d.flights.sizes[i];
    r.retry=d.flights.sizes[bins];
  }
}
inline cudaGraphExec_t timed(Device d,cudaStream_t stream,Stamp* stamps) {
  cudaGraph_t g,body;
  cudaGraphConditionalHandle condition;
  check(cudaGraphCreate(&g,0));
  check(cudaGraphConditionalHandleCreate(&condition,g,1,cudaGraphCondAssignDefault));
  cudaGraphNodeParams p{};
  p.type=cudaGraphNodeTypeConditional;
  p.conditional.handle=condition;
  p.conditional.type=cudaGraphCondTypeWhile;
  p.conditional.size=1;
  cudaGraphNode_t node;
  check(cudaGraphAddNode(&node,g,nullptr,0,&p));
  body=p.conditional.phGraph_out[0];
  check(cudaStreamBeginCaptureToGraph(stream,body,nullptr,nullptr,0,cudaStreamCaptureModeGlobal));
  marker<<<1,1,0,stream>>>(d,stamps,0);
  beginWave<<<1,groups,0,stream>>>(d);
  scatter<<<512,128,0,stream>>>(d);
  marker<<<1,1,0,stream>>>(d,stamps,1);
#ifdef G5_STAGE
  if (d.boundaries) boundaries<<<768,128,0,stream>>>(d);
#endif
  charges<-1><<<768,128,0,stream>>>(d);
  marker<<<1,1,0,stream>>>(d,stamps,2);
  rays<false><<<768,128,0,stream>>>(d);
  marker<<<1,1,0,stream>>>(d,stamps,3);
  rays<true><<<256,128,0,stream>>>(d);
  marker<<<1,1,0,stream>>>(d,stamps,4);
  collide<0><<<32,128,0,stream>>>(d);
  collide<1><<<192,128,0,stream>>>(d);
  marker<<<1,1,0,stream>>>(d,stamps,5);
  collide<2><<<512,128,0,stream>>>(d);
  marker<<<1,1,0,stream>>>(d,stamps,6);
  collide<3><<<512,128,0,stream>>>(d);
  marker<<<1,1,0,stream>>>(d,stamps,7);
  categories<4>(d,stream);
  marker<<<1,1,0,stream>>>(d,stamps,8);
  nextWave<<<1,1,0,stream>>>(d,condition);
  check(cudaStreamEndCapture(stream,&body));
  cudaGraphExec_t exec;
  check(cudaGraphInstantiate(&exec,g,0)); check(cudaGraphDestroy(g));
  return exec;
}
void profile(fs::path root,fs::path input,fs::path active,int rank) {
  auto states=bank(input,rank);
  auto* launch=upload(states);
  auto d=allocateDevice(root,active);
#ifdef G5_EDGE
  d.mode=8;
  d.search=1;
#endif
#ifdef G5_BUFFER
  d.depth=1;
  d.resume=true;
  d.leaf=1;
  d.paused=allocate<Stop>(32768);
  d.partial=allocate<Energy>(tallySize);
#ifdef G5_REUSE
  d.db.optical=rank;
  d.threshold=131072;
#elif defined(G5_STAGE)
#ifdef G5_APPEND
  d.planes=true;
  d.boundaries=allocate<Crossing>(slots);
  d.append=rank>0;
  d.threshold=rank<2 ? 131072 : rank==2 ? 262144 : 524288;
#else
  d.planes=rank&1;
  d.boundaries=rank>=2 ? allocate<Crossing>(slots) : nullptr;
  d.threshold=131072;
#endif
#elif defined(G5_SORT)
  d.order=rank==3 ? 4 : rank;
  d.threshold=0;
#else
  d.threshold=rank%2 ? 32768 : 0;
#endif
  d.tail=4;
#endif
  auto* stamps=allocate<Stamp>(maxSamples);
  std::vector<Stamp> data(maxSamples);
  cudaStream_t stream;
  check(cudaStreamCreateWithFlags(&stream,cudaStreamNonBlocking));
  std::ofstream out("waves-"+std::to_string(rank)+".csv");
  out<<"rank,pass,index,charged,photon,retry,group,step,flight,edge,exit_photo,rayleigh,compton,other,loop";
  for (int i=0;i<bins;++i) out<<",category"<<i;
  out<<"\n";
  auto exec=timed(d,stream,stamps);
  for (int pass=-1;pass<3;++pass) {
    check(cudaMemsetAsync(d.c,0,sizeof(Counters),stream));
#ifdef G5_BUFFER
    check(cudaMemsetAsync(d.partial,0,tallySize*sizeof(Energy),stream));
#endif
    seed<<<(states.size()+127)/128,128,0,stream>>>(d,launch,states.size());
    check(cudaGraphLaunch(exec,stream));
    check(cudaStreamSynchronize(stream));
    Counters c{};
    check(cudaMemcpy(&c,d.c,sizeof c,cudaMemcpyDeviceToHost));
    require(!c.failed && c.iteration<=maxSamples && c.end+c.back-c.vacancies==states.size()+c.children,"profile closure");
    if (pass<0) continue;
    check(cudaMemcpy(data.data(),stamps,c.iteration*sizeof(Stamp),cudaMemcpyDeviceToHost));
    for (int i=0;i<c.iteration;++i) {
      auto& w=data[i];
      out<<rank<<','<<pass<<','<<i<<','<<w.charged<<','<<w.photon<<','<<w.retry;
      for (int k=0;k<8;++k) out<<','<<w.t[k+1]-w.t[k];
      out<<','<<(i+1==c.iteration ? 0 : data[i+1].t[0]-w.t[8]);
      for (int n:w.sizes) out<<','<<n;
      out<<'\n';
    }
    std::cout<<"pass "<<pass<<" waves "<<c.iteration<<" exits "<<c.escaped<<" fallback "<<c.returned<<" hits "<<c.hit<<" time_ns "
             <<data[c.iteration-1].t[8]-data[0].t[0]<<std::endl;
  }
  out.close(); require(bool(out),"records");
}
}
int main(int argc,char** argv) {
  require(argc==5,"profile ASTRA BANK ACTIVE RANK");
#ifdef G5_BUFFER
  odd::run(argv[1],argv[2],argv[3],std::stoi(argv[4]));
  check(cudaDeviceReset());
#endif
  odd::profile(argv[1],argv[2],argv[3],std::stoi(argv[4]));
}
