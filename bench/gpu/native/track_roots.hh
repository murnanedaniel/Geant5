#pragma once
#include <cstddef>
#include <unordered_map>
#include <vector>

namespace shower {
// Primary IDs from the bank and IDs assigned by the Geant4 stack
// are each dense in a different range. Both representations retain
// the original ID. The bounds only decide how to index the cache.
class TrackRoots {
  static constexpr int bank=1000000000;
  std::vector<int> low,high;
  std::unordered_map<int,int> other;
  std::vector<int>* page(int id,int& offset) {
    if (id>0 && id<(1<<23)) { offset=id; return &low; }
    if (id>=bank && id<bank+(1<<20)) { offset=id-bank; return &high; }
    return nullptr;
  }
  int get(int id) {
    int k;
    if (auto* a=page(id,k)) return std::size_t(k)<a->size() ? (*a)[k] : 0;
    auto it=other.find(id);
    return it==other.end() ? 0 : it->second;
  }
public:
  void clear() { low.clear(); high.clear(); other.clear(); }
  int root(int id,int parent) {
    int up=get(parent);
    int value=up ? up : id;
    int k;
    if (auto* a=page(id,k)) {
      if (std::size_t(k)>=a->size()) a->resize(k+1);
      int& slot=(*a)[k];
      return slot ? slot : (slot=value);
    }
    return other.emplace(id,value).first->second;
  }
};
}
