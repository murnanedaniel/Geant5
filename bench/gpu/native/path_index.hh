#pragma once
#include "../shower/geometry.hh"
#include <vector>

namespace shower {
// Physical IDs determine a candidate depth and child ordinal only.
// Check every ID and copy number against the actual G4 history before
// using the result. Fall back to full path lookup on any ambiguity.
struct LocalPaths {
  struct Record {
    int depth{};
    int ordinal{};
  };
  std::vector<Record> lookup;
  static constexpr int retry=-3;
  void build(const std::vector<Node>& nodes) {
    for (std::size_t i=0;i<nodes.size();++i) {
      const auto& n=nodes[i];
      if (n.physicalId<0 || n.physicalId>=(1<<20)) continue;
      if (n.physicalId>=int(lookup.size())) lookup.resize(n.physicalId+1);
      int depth=1;
      for (int p=n.parent;p>=0;p=nodes.at(p).parent)
        if (++depth>int(nodes.size())) throw std::runtime_error("geometry cycle");
      const int ordinal=n.parent<0 ? int(i) : int(i)-nodes.at(n.parent).firstChild;
      auto& slot=lookup[n.physicalId];
      if (!slot.depth) slot={depth,ordinal};
      else if (slot.depth!=depth || slot.ordinal!=ordinal) slot={-1,-1};
    }
  }
  int locate(const std::vector<Node>& nodes,const G4VTouchable& t) const {
#ifdef G5_RELOCATE
    // Navigation history is indexed from the world. Touchable copy
    // numbers below still use the original index from the leaf.
    const auto* history=t.GetHistory();
    if (!history || history->GetDepth()!=t.GetHistoryDepth()) return retry;
    auto* leaf=history->GetTopVolume();
#else
    auto* leaf=t.GetVolume();
#endif
    if (!leaf) return outside;
    int id=leaf->GetInstanceID();
    if (id<0 || id>=(1<<20)) return retry;
    if (id>=int(lookup.size()) || !lookup[id].depth) return outside;
    int depth=lookup[id].depth;
    if (depth<1 || depth>t.GetHistoryDepth()+1) return retry;
    int parent=outside;
    for (int k=depth-1;k>=0;--k) {
#ifdef G5_RELOCATE
      auto* physical=k ? history->GetVolume(history->GetDepth()-k) : leaf;
#else
      auto* physical=k ? t.GetVolume(k) : leaf;
#endif
      if (!physical) return retry;
      int code=physical->GetInstanceID();
      if (code<0 || code>=int(lookup.size())) return retry;
      const auto desc=lookup[code];
      if (desc.depth!=depth-k || desc.ordinal<0) return retry;
      int next=desc.ordinal;
      if (parent>=0) {
        const auto& base=nodes[parent];
        if (next>=base.children) return retry;
        next+=base.firstChild;
      }
      if (next<0 || next>=int(nodes.size())) return retry;
      const auto& n=nodes[next];
      if (n.parent!=parent || n.physicalId!=code || n.copy!=t.GetCopyNumber(k)) return retry;
      parent=next;
    }
    return parent;
  }
};
}
