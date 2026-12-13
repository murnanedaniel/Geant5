// Host regression of the same packet writer. Interrupt an otherwise
// unambiguous photon after known crossings in the exported geometry.
#define G5_INDEX
#define G5_AUDIT
#include "record.cuh"
#include <cassert>
#include <fstream>
#include <iostream>
#include <vector>
namespace odd {
struct Device { Trace* trace; int* c; };
constexpr int maxEnds=8;
int reserve(int* n) { return (*n)++; }
void fail(int*,int) { std::abort(); }
int atomicAdd(int*,int) { std::abort(); }
std::uint64_t childKey(const Particle&,int) { std::abort(); }
#define __device__
#include "capture.inc"
#undef __device__
void test(const char* path) {
  std::ifstream file(path,std::ios::binary);
  Header h;
  file.read(reinterpret_cast<char*>(&h),sizeof(h));
  assert(file && h.magic==magic && h.nodes>0 && h.faces>0);
  std::vector<Node> nodes(h.nodes);
  std::vector<Face> faces(h.faces);
  file.read(reinterpret_cast<char*>(nodes.data()),h.nodes*sizeof(Node));
  file.read(reinterpret_cast<char*>(faces.data()),h.faces*sizeof(Face));
  assert(file);
  Geometry g{nodes.data(),faces.data(),h.roots,h.tolerance/2};
  int count[4]={};
  for (int i=0;i<h.nodes;++i) {
    auto& layer=nodes[i];
    if (layer.children<4 || layer.children>8) continue;
    int first=layer.firstChild;
    auto& n=nodes.at(first);
    Vec center=n.local.world({});
    Vec local=layer.region%2 ? Vec{0,1,0} : Vec{0,0,1};
    Vec dir=translate(n.local.world(local),center,-1);
    assert(g.locate(center,dir)==first);
    Particle p{};
    p.id.track=i+1; p.id.pdg=22; p.placement=first; p.step=7;
    p.position=center; p.direction=dir; p.link=-1;
    p.kineticMeV=2.; p.timeNs=10.;
    Outcome o{};
    o.next=p; o.process=1091; o.transfer=Transfer::ambiguous;
    int before=-1;
    Vec pre{};
    double last=0.;
    for (int k=0;k<4;++k) {
      Packet packet{};
      Trace trace{};
      int head=-1;
      trace.heads=&head; trace.roots=1; trace.step=&packet;
      Device d{&trace,nullptr};
      capture(d,p,o,before,pre,last,true);
      assert(trace.steps==1 && head==0 && packet.next==-1 && packet.key==p.id.track);
      assert(packet.transfer==Transfer::ambiguous && packet.step==p.step+k);
      if (k) {
        assert(packet.boundary && packet.process==1091 && !packet.deposit && !packet.count);
        assert(packet.before==first+k-1 && packet.after==first+k);
        assert(g.locate(packet.end,dir)==packet.after);
        assert(packet.time==p.timeNs+o.path/299.792458 && packet.path==o.path && packet.last==last);
        Vec dx=translate(translate(packet.pre,dir,packet.last),packet.end,-1);
        assert(dot(dx,dx)<1.e-20);
      } else assert(!packet.path && !packet.last && !packet.boundary);
      ++count[k];
      if (k==3) continue;
      auto& to=o.next;
      pre=to.position; before=to.placement;
      auto c=g.next(before,pre,dir);
      assert(c.destination==first+k+1);
      last=c.distance;
      o.path+=last;
      to.position=translate(pre,dir,last);
      to.timeNs=p.timeNs+o.path/299.792458;
      to.placement=c.destination;
      to.boundary=true;
      ++to.step;
    }
  }
  for (int k=0;k<4;++k) {
    assert(count[k]>0);
    std::cout<<"crossings "<<k<<" packets "<<count[k]<<std::endl;
  }
}
}
int main(int argc,char** argv) {
  assert(argc==2);
  odd::test(argv[1]);
}
