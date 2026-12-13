// Exercise the non-owning index separately from the Geant4 ABI.
#include "child_table.hh"
#ifdef G5_STACK_INDEX
#include "child_stack.hh"
#endif
#include <cassert>
#include <random>
#include <unordered_map>
class G4Track { long payload[17]; };
int main() {
  using Value=std::pair<unsigned,int>;
  std::vector<G4Track> arena(100003);
  std::mt19937 rng(765431);
  std::unordered_map<G4Track*,Value> ref;
#ifdef G5_STACK_INDEX
  shower::ChildStack<Value> table;
#else
  shower::ChildTable<Value> table;
#endif
  for (int i=0;i<3000000;++i) {
    auto* key=&arena[rng()%arena.size()];
    auto* got=table.find(key);
    auto old=ref.find(key);
    assert(bool(got)==(old!=ref.end()));
    if (got) assert(got->first==key && got->second==old->second);
    if ((rng()&3)==0) {
      if (got) { table.erase(got); ref.erase(old); }
    } else {
      Value v={unsigned(i),int(rng()%7)-2};
      auto a=ref.emplace(key,v);
      auto b=table.emplace(key,v);
      assert(a.second==b.second && a.first->second==b.first->second);
    }
  }
  for (auto& item:ref) {
    auto* entry=table.find(item.first);
    assert(entry && entry->second==item.second);
    table.erase(entry);
  }
  assert(table.empty());
}
