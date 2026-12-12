// Compare real rays with the independent Geant4 navigator query of step A.
// The same device-compatible navigation functions also run on the host.
#include "geometry.hh"
#include <algorithm>
#include <array>
#include <cstdio>
#include <fstream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

using namespace shower;

template<class T> std::vector<T> read(std::istream& f,std::size_t n) {
  std::vector<T> v(n);
  if (!f.read(reinterpret_cast<char*>(v.data()),sizeof(T)*n)) throw std::runtime_error("short file");
  return v;
}

using Key = std::vector<int>;
using Index = std::map<Key,int>;

Index paths(const std::vector<Node>& nodes) {
  Index result;
  for (int id=0;id<int(nodes.size());++id) {
    Key key;
    for (int p=id;p>=0;p=nodes[p].parent) {
      key.push_back(nodes[p].physicalId);
      key.push_back(nodes[p].copy);
    }
    if (!result.emplace(key,id).second) throw std::runtime_error("duplicate physical path");
  }
  return result;
}
int lookup(const Index& idx,const exact::Placement& p) {
  Key key;
  for (int i=0;i<p.depth;++i) {
    key.push_back(p.id[i]);
    key.push_back(p.copy[i]);
    if (auto it=idx.find(key);it!=idx.end()) return it->second;
  }
  return outside;
}

struct Counts {
  long rays{}, rest{}, badCouple{}, fallback{}, distance{}, destination{}, zero{}, start{};
  double maxDiff{};
};
int main(int argc,char** argv) {
  if (argc!=4) throw std::runtime_error("geometry_smoke geometry.bin cpu-record-directory alignment-log");
  std::ifstream file(argv[1],std::ios::binary);
  Header h=read<Header>(file,1).front();
  if (h.magic!=magic || h.nodes<=0 || h.roots<=0 || h.faces<=0) throw std::runtime_error("bad geometry");
  auto nodes=read<Node>(file,h.nodes);
  auto faces=read<Face>(file,h.faces);
  const Geometry geometry{nodes.data(),faces.data(),h.roots,h.tolerance/2};
  const Index index=paths(nodes);
  std::array<Counts,6> counts{};
  int unresolved=0;
  std::map<int,std::string> localMaterial,recordedMaterial;
  std::ifstream names(std::string(argv[1])+".materials");
  std::string material;
  int localIndex;
  while (names>>localIndex>>material) localMaterial[localIndex]=material;
  std::ifstream remap(argv[3]);
  std::string line;
  while (std::getline(remap,line)) {
    std::istringstream row(line);
    int source,oldIndex,newIndex;
    long count;
    if (row>>source>>material>>oldIndex>>newIndex>>count && source==63085096)
      recordedMaterial[oldIndex]=material;
  }
  long changedInitial=0, zeroOfficial=0, zeroFromNode=0, wrongAfterRelocation=0;
  for (int j=0;j<16;++j) {
    auto prefix=std::string(argv[2])+"/"+std::to_string(j);
    std::ifstream places(prefix+".places",std::ios::binary|std::ios::ate);
    if (!places) throw std::runtime_error(prefix);
    auto size=std::size_t(places.tellg());
    places.seekg(0);
    auto original=read<exact::Placement>(places,size/sizeof(exact::Placement));
    std::vector<int> mapping;
    for (const auto& p:original) mapping.push_back(lookup(index,p));
    std::ifstream states(prefix+".input",std::ios::binary);
    // A short smoke test on each thread, independent of energy and material.
    auto sample=read<exact::Input>(states,10000);
    std::ifstream pathsFile(prefix+".ref",std::ios::binary);
    auto physical=read<exact::Reference>(pathsFile,sample.size());
    for (std::size_t k=0;k<sample.size();++k) {
      const auto& s=sample[k];
      int id=mapping.at(s.volume);
      if (id<0 || nodes[id].region<0) { ++unresolved; continue; }
      auto& c=counts.at(nodes[id].region);
      if (s.rest) { ++c.rest; continue; }
      ++c.rays;
      if (localMaterial.at(nodes[id].couple)!=recordedMaterial.at(original[s.volume].couple)) ++c.badCouple;
      if (s.distance==0) ++c.zero;
      int initial=geometry.locate(s.pos,s.dir);
      if (initial!=id) ++c.start;
      auto step=geometry.next(id,s.pos,s.dir);
      if (initial!=id && initial>=0) {
        ++changedInitial;
        if (physical[k].geometric<1.e-9) ++zeroOfficial;
        if (step.distance<1.e-9) ++zeroFromNode;
        auto redirected=geometry.next(initial,s.pos,s.dir);
        if (std::abs(redirected.distance-s.distance)>0.001) ++wrongAfterRelocation;
      }
      if (step.destination==askHost) { ++c.fallback; continue; }
      double delta=std::abs(step.distance-s.distance);
      int target=s.neighbor<0 ? outside : mapping.at(s.neighbor);
      c.maxDiff=std::max(c.maxDiff,delta);
      if (delta>0.001) ++c.distance;
      if (target!=step.destination) ++c.destination;
    }
  }
  std::printf("unmapped=%d\n",unresolved);
  for (int i=0;i<6;++i) {
    const auto& c=counts[i];
    std::printf("region=%d rays=%ld rest=%ld wrong_couple=%ld zero=%ld initial_disagreement=%ld "
                "fallback=%ld distance_over_um=%ld wrong_destination=%ld max_mm=%.9g\n",
                i,c.rays,c.rest,c.badCouple,c.zero,c.start,c.fallback,c.distance,c.destination,c.maxDiff);
  }
  std::printf("different_initial=%ld official_zero=%ld from_current_zero=%ld redirected_mismatch=%ld\n",
              changedInitial,zeroOfficial,zeroFromNode,wrongAfterRelocation);
  if (unresolved) return 2;
  for (auto& c:counts) if (c.badCouple || !c.rays) return 3;
}
