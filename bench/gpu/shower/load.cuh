#pragma once
#include "../exact/device_io.cuh"
#include "photon.cu"
#include "placement.hh"
namespace shower {
template<class T> std::vector<T> take(std::istream& f,int count) {
  require(count>0,"empty table");
  std::vector<T> result(count);
  require(bool(f.read(reinterpret_cast<char*>(result.data()),count*sizeof(T))),"truncated table");
  return result;
}

Models importModels(fs::path directory, fs::path geometry, fs::path alignment,Index* index=nullptr) {
  std::ifstream placements(geometry,std::ios::binary);
  auto h=take<Header>(placements,1).front();
  require(h.magic==magic && h.roots>0 && h.roots<=h.nodes,"geometry version");
  auto nodes=take<Node>(placements,h.nodes);
  if (index) *index=paths(nodes);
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
  std::ifstream loss(geometry.string()+".loss",std::ios::binary);
  auto rates=take<LossHeader>(loss,1).front();
  require(rates.magic==lossMagic && rates.placements==h.nodes && rates.materials==g.materials &&
          rates.mass==exact::mass,"charged tables do not match geometry");
  auto lossMaterials=take<LossMaterial>(loss,rates.materials);
  auto lossKnots=take<Knot>(loss,rates.knots);
  auto maxSteps=take<double>(loss,rates.placements);
  return {{upload(nodes),upload(faces),h.roots,h.tolerance/2},
          {upload(mats),upload(atoms),upload(shells),upload(knots),
           g.lowBoundary,g.pairBoundary,g.highBoundary},
          load(directory,{}),upload(mapping),
          {upload(lossMaterials),upload(lossKnots),upload(maxSteps)}};
}

}
