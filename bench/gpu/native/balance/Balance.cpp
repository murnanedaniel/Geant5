// Restore the original reader ordinal before the existing DDG4 seed action.
// Neither this action nor the receipt actions generate random numbers.
#include <DDG4/Factories.h>
#include <DDG4/Geant4EventAction.h>
#include <DDG4/Geant4GeneratorAction.h>
#include <G4Event.hh>
#include <G4PrimaryParticle.hh>
#include <G4PrimaryVertex.hh>
#include <G4Run.hh>
#include <G4RunManager.hh>
#include <Randomize.hh>
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <mutex>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
using Word=std::uint64_t;
using Words=std::vector<Word>;
struct Entry {
  int phase=0;
  Words seed,vertices;
};
std::vector<int> order;
std::vector<Entry> receipts;
std::mutex guard;

void require(bool ok) {
  if (!ok) throw std::runtime_error("invalid G5Balance generator sequence");
}
Entry& advanceBalanceReceipt(int id,int phase) {
  auto& item=receipts.at(id);
  require(item.phase==phase);
  ++item.phase;
  return item;
}
void appendBalanceWord(Words& dest,double value) {
  Word bits;
  static_assert(sizeof(bits)==sizeof(value));
  std::memcpy(&bits,&value,sizeof bits);
  dest.push_back(bits);
}
}

extern "C" __attribute__((visibility("default")))
int g5_balance_configure(const int* map,int count) {
  try {
    require(map && count>0 && count<65536 && order.empty());
    order.assign(map,map+count);
    auto keys=order;
    std::sort(keys.begin(),keys.end());
    for (int i=0;i<count;++i) require(keys[i]==i);
    receipts.resize(count);
    return 0;
  } catch (...) { return 1; }
}

namespace dd4hep::sim {
class G5RestoreOrdinal final : public Geant4GeneratorAction {
public:
  G5RestoreOrdinal(Geant4Context* c,const std::string& n):Geant4GeneratorAction(c,n) {}
  void operator()(G4Event* event) override {
    const int slot=event->GetEventID();
    const int id=order.at(slot);
    {
      std::lock_guard<std::mutex> lock(guard);
      advanceBalanceReceipt(id,0);
    }
    event->SetEventID(id);
  }
};

class G5AfterSeed final : public Geant4GeneratorAction {
public:
  G5AfterSeed(Geant4Context* c,const std::string& n):Geant4GeneratorAction(c,n) {}
  void operator()(G4Event* event) override {
    const auto* run=G4RunManager::GetRunManager()->GetCurrentRun();
    auto* engine=G4Random::getTheEngine();
    require(run && engine);
    const auto state=engine->put();
    require(!state.empty());
    Words copy{Word(run->GetRunID()),Word(engine->getSeed())};
    copy.insert(copy.end(),state.begin(),state.end());
    std::lock_guard<std::mutex> lock(guard);
    advanceBalanceReceipt(event->GetEventID(),1).seed.swap(copy);
  }
};

class G5BalanceVertex final : public Geant4EventAction {
public:
  G5BalanceVertex(Geant4Context* c,const std::string& n):Geant4EventAction(c,n) {}
  void begin(const G4Event* event) override {
    const auto now=std::chrono::steady_clock::now().time_since_epoch();
    const auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(now).count();
    const int id=event->GetEventID();
    const int n=event->GetNumberOfPrimaryVertex();
    require(n>0);
    Words copy{Word(n)};
    for (int i=0;i<n;++i) {
      const auto* vertex=event->GetPrimaryVertex(i);
      appendBalanceWord(copy,vertex->GetX0());
      appendBalanceWord(copy,vertex->GetY0());
      appendBalanceWord(copy,vertex->GetZ0());
      appendBalanceWord(copy,vertex->GetT0());
      copy.push_back(Word(vertex->GetNumberOfParticle()));
      for (int k=0;k<vertex->GetNumberOfParticle();++k) {
        const auto* part=vertex->GetPrimary(k);
        copy.push_back(Word(part->GetPDGcode()));
        appendBalanceWord(copy,part->GetPx());
        appendBalanceWord(copy,part->GetPy());
        appendBalanceWord(copy,part->GetPz());
      }
    }
    std::lock_guard<std::mutex> lock(guard);
    advanceBalanceReceipt(id,2).vertices.swap(copy);
    std::printf("G5_BALANCE id=%d start_ns=%lld\n",id,static_cast<long long>(ns));
  }
  void end(const G4Event* event) override {
    std::lock_guard<std::mutex> lock(guard);
    advanceBalanceReceipt(event->GetEventID(),3);
  }
};
}
using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5RestoreOrdinal)
DECLARE_GEANT4ACTION(G5AfterSeed)
DECLARE_GEANT4ACTION(G5BalanceVertex)

extern "C" __attribute__((visibility("default")))
int g5_balance_finish(const char* path) {
  try {
    std::lock_guard<std::mutex> lock(guard);
    require(!order.empty() && receipts.size()==order.size());
    std::ofstream out(path,std::ios::binary);
    for (std::size_t i=0;i<receipts.size();++i) {
      const auto& r=receipts[i];
      require(r.phase==4 && !r.seed.empty() && !r.vertices.empty());
      Word header[]={Word(i),Word(r.seed.size()),Word(r.vertices.size())};
      out.write(reinterpret_cast<const char*>(header),sizeof header);
      for (const auto* row:{&r.seed,&r.vertices})
        out.write(reinterpret_cast<const char*>(row->data()),row->size()*sizeof(Word));
    }
    out.close();
    require(bool(out));
    return 0;
  } catch (...) { return 1; }
}
