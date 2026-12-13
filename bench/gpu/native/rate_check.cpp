#include "../shower/track.hh"
#include <iostream>
#include <fstream>
#include <vector>
#include <cmath>
using namespace shower;
int main(int argc,char** argv) {
  if (argc!=4) return 2;
  std::ifstream raw(argv[1],std::ios::binary),initial(argv[2],std::ios::binary),file(argv[3],std::ios::binary);
  Header h;
  file.read((char*)&h,sizeof(h));
  std::vector<Node> node(h.nodes);
  file.read((char*)node.data(),node.size()*sizeof(Node));
  std::ifstream loss(std::string(argv[3])+".loss",std::ios::binary);
  LossHeader l;
  loss.read((char*)&l,sizeof(l));
  std::vector<LossMaterial> table(l.materials);
  std::vector<Knot> knots(l.knots);
  loss.read((char*)table.data(),table.size()*sizeof(LossMaterial));
  loss.read((char*)knots.data(),knots.size()*sizeof(Knot));
  exact::Input s{};
  Particle p{},prev{};
  int begin=0;
  std::cout.precision(11);
  while (raw.read((char*)&s,sizeof(s)) && initial.read((char*)&p,sizeof(p))) {
    if (p.id.track!=prev.id.track || p.id.event!=prev.id.event || p.step!=prev.step+1) {
      begin=p.step;
    } else if (!prev.atRest) {
      int mat=node.at(prev.placement).couple;
      for (int k=0;k<2;++k) {
        double ref=s.mfp[k]>0 ? 1./s.mfp[k] : 0;
        auto& curve=table[mat].process[prev.id.pdg<0][k];
        auto b=prev.cache[k];
        double actual=curve.update(knots.data(),mat,prev.kineticMeV,b);
        if (s.left[k]>=0 && std::abs(actual-ref)>1.e-9*std::max(1.,ref))
          std::cout<<s.event<<" "<<s.track<<" "<<s.step<<" start "<<begin<<" k "<<k<<" mat "<<mat
                   <<" pre "<<prev.kineticMeV<<" post "<<s.energy<<" initial "<<prev.cache[k].energy
                   <<" cached "<<prev.cache[k].rate<<" got "<<actual<<" need "<<ref<<" prior "
                   <<prev.depth[k]<<" curve "<<curve.type<<"\n";
      }
    }
    prev=p;
  }
}
