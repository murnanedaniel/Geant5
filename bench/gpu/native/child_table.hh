#pragma once
#include <cstddef>
#include <cstdint>
#include <utility>
#include <vector>

class G4Track;

namespace shower {
// A worker owns all outstanding histories for one device batch. Keep the
// full pointer key even for empty histories. Callers never retain a slot
// over another insertion or erasure. The table does not own the tracks.
template<class Start>
class ChildTable {
 public:
  struct Entry {
    G4Track* first{};
    Start second{};
  };

  bool empty() const { return used==0; }
  Entry* end() const { return nullptr; }

  Entry* find(G4Track* track) {
    if (empty() || !track) return end();
    auto& entry=probe(track);
    return entry.first ? &entry : end();
  }

  std::pair<Entry*,bool> emplace(G4Track* track,Start start) {
    if (!track) return {end(),false};
    if (used==slots.size()/2) grow();
    auto& entry=probe(track);
    if (entry.first) return {&entry,false};
    entry={track,start};
    ++used;
    return {&entry,true};
  }

  void erase(Entry* entry) {
    const auto mask=slots.size()-1;
    std::size_t hole=entry-slots.data();
    for (auto j=(hole+1)&mask;slots[j].first;j=(j+1)&mask) {
      // Close the hole only if this key would have probed through it.
      // Both distances wrap at the end of the power-of-two array.
      const auto home=index(slots[j].first);
      if (((hole-home)&mask)<((j-home)&mask)) {
        slots[hole]=slots[j];
        hole=j;
      }
    }
    slots[hole].first=nullptr;
    --used;
  }

 private:
  std::vector<Entry> slots;
  std::size_t used{};

  std::size_t index(G4Track* track) const {
    // Mix aligned addresses before masking off the bucket number.
    const std::uint64_t hash=reinterpret_cast<std::uintptr_t>(track)*0x9e3779b97f4a7c15ULL;
    return (hash>>32)&(slots.size()-1);
  }

  Entry& probe(G4Track* track) {
    auto i=index(track);
    while (slots[i].first && slots[i].first!=track) i=(i+1)&(slots.size()-1);
    return slots[i];
  }

  void grow() {
    std::vector<Entry> old(slots.empty() ? 1024 : slots.size()*2);
    slots.swap(old);
    for (const auto& entry:old)
      if (entry.first) probe(entry.first)=entry;
  }
};
}
