#pragma once
#include "geometry.hh"
#include <map>
#include <stdexcept>
#include <vector>

namespace shower {
// A logical volume ID is insufficient for a repeated stave. Preserve the
// sequence of physical placements and copy numbers from leaf to envelope.
using Key = std::vector<int>;
using Index = std::map<Key,int>;

inline Index paths(const std::vector<Node>& nodes) {
  Index result;
  for (int id=0;id<int(nodes.size());++id) {
    Key key;
    for (int p=id;p>=0;p=nodes.at(p).parent) {
      if (key.size()>=2*nodes.size()) throw std::runtime_error("cyclic hierarchy");
      key.push_back(nodes[p].physicalId);
      key.push_back(nodes[p].copy);
    }
    if (!result.emplace(key,id).second) throw std::runtime_error("duplicate physical path");
  }
  return result;
}

template<class Source> int findPath(const Index& idx,int depth,Source append) {
  Key key;
  for (int i=0;i<depth;++i) {
    append(key,i);
    if (auto it=idx.find(key);it!=idx.end()) return it->second;
  }
  return outside;
}
inline int lookup(const Index& idx,const exact::Placement& p) {
  return findPath(idx,p.depth,[&](Key& key,int i) {
    key.push_back(p.id[i]);
    key.push_back(p.copy[i]);
  });
}
}
