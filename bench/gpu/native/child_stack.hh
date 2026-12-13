#pragma once
#include "child_table.hh"
#include <cstdio>
#include <stdexcept>

namespace shower {
// One directory per tracking worker. The payload is owned by the graph
// response. The stack owns the Geant4 tracks. Never retain an Entry*
// across an insertion, erasure, or callback that can grow this directory.
template<class Start>
class ChildStack {
 public:
  struct Entry {
    G4Track* first;
    Start second;
    unsigned previous;
    unsigned bucket;
  };

  bool empty() const { return live==0; }
  Entry* end() const { return nullptr; }

  Entry* find(G4Track* track) {
    Entry* result=nullptr;
    if (live && track) {
      if (ordered.back().first==track) {
        result=&ordered.back();
        ++top;
      } else {
        result=scan(track,hash(track));
        if (result) ++other;
      }
    }
#ifdef G5_STACK_INDEX_SHADOW
    auto* old=reference.find(track);
    if (bool(old)!=bool(result) || (old && !same(old->second,result->second)))
      fail("child lookup changed");
#endif
    return result;
  }

  std::pair<Entry*,bool> emplace(G4Track* track, Start start) {
    if (!track) return {nullptr,false};
    if (ordered.size()==ordered.capacity()) compact();
    const unsigned bucket=hash(track);
    auto* old=scan(track,bucket);
#ifdef G5_STACK_INDEX_SHADOW
    auto check=reference.emplace(track,start);
    if (bool(old)==check.second || !same(check.first->second,old ? old->second : start))
      fail("child insertion changed");
#endif
    if (old) return {old,false};
    ordered.push_back({track,start,heads[bucket],bucket});
    heads[bucket]=unsigned(ordered.size());
    ++live;
    ++inserted;
    return {&ordered.back(),true};
  }

  void erase(Entry* entry) {
    if (!entry || !entry->first || !live) fail("invalid child erasure");
#ifdef G5_STACK_INDEX_SHADOW
    auto* expected=reference.find(entry->first);
    if (!expected || !same(expected->second,entry->second)) fail("child erasure changed");
    reference.erase(expected);
#endif
    auto* link=&heads[entry->bucket];
    // The head of this bucket is also the top of the global stack for
    // the normal pop path. Only a non-LIFO erasure visits the chain.
    const auto target=unsigned(entry-ordered.data())+1;
    while (*link!=target) {
      if (!*link) fail("missing child link");
      link=&ordered[*link-1].previous;
    }
    *link=entry->previous;
    entry->first=nullptr;
    if (target==ordered.size()) {
      do ordered.pop_back(); while (!ordered.empty() && !ordered.back().first);
      ++popped;
    } else ++unlinked;
    --live;
#ifdef G5_STACK_INDEX_SHADOW
    if (reference.empty()!=empty()) fail("child completion changed");
    ++checked;
#endif
  }

  void finish(unsigned key) {
    if (!empty() || !ordered.empty() || inserted!=popped+unlinked)
      fail("lost child");
#ifdef G5_STACK_INDEX_SHADOW
    if (!reference.empty() || checked!=inserted) fail("incomplete child shadow");
#endif
    std::printf("G5_CHILD_INDEX key=%u inserted=%lu popped=%lu unlinked=%lu top=%lu other=%lu checked=%lu\n",
                key,inserted,popped,unlinked,top,other,checked);
    inserted=popped=unlinked=top=other=checked=0;
  }

 private:
  std::vector<Entry> ordered;
  std::vector<unsigned> heads;
  std::size_t live=0;
  unsigned long inserted=0,popped=0,unlinked=0,top=0,other=0,checked=0;
#ifdef G5_STACK_INDEX_SHADOW
  ChildTable<Start> reference;
  static bool same(const Start& a,const Start& b) {
    return a.key==b.key && a.born==b.born && a.head==b.head;
  }
#endif
  [[noreturn]] static void fail(const char* msg) { throw std::runtime_error(msg); }
  unsigned hash(G4Track* track) const {
    auto x=std::uint64_t(reinterpret_cast<std::uintptr_t>(track))*0x9e3779b97f4a7c15ULL;
    return unsigned(x>>32)&unsigned(heads.size()-1);
  }
  Entry* scan(G4Track* track,unsigned bucket) {
    for (unsigned p=heads[bucket];p;p=ordered[p-1].previous)
      if (ordered[p-1].first==track) return &ordered[p-1];
    return nullptr;
  }
  void compact() {
    // Keep insertion order, never guess that stack order was preserved.
    std::size_t target=ordered.capacity();
    if (!target) target=1024;
    else if (live>target/2) target*=2;
    if (target>0x40000000u) fail("child index capacity");
    ordered.reserve(target);
    heads.assign(target,0);
    std::size_t dest=0;
    for (auto& e:ordered) if (e.first) {
      const auto bucket=hash(e.first);
      ordered[dest++]={e.first,e.second,heads[bucket],bucket};
      heads[bucket]=unsigned(dest);
    }
    ordered.resize(dest);
    if (dest!=live) fail("child index compaction");
  }
};
}
