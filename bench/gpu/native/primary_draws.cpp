// Development instrument only. A receiver sees one fixed size array of
// doubles per event, with no transport metadata, record counts or tags.
#include <DDG4/Factories.h>
#include <DDG4/Geant4EventAction.h>
#include <DDG4/Geant4TrackingAction.h>
#include <CLHEP/Random/JamesRandom.h>
#include <G4Event.hh>
#include <G4Track.hh>
#include <G4PrimaryVertex.hh>
#include <G4PrimaryParticle.hh>
#include <cstring>
#include <cstdint>
#include <Randomize.hh>
#include <array>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
constexpr int rows=1024, width=16384;
constexpr int siblings=32, childWidth=512;
constexpr int primarySpan=rows*width, childSpan=rows*siblings*childWidth;
void check(bool ok) {
  if (!ok) throw std::runtime_error("invalid primary uniform stream");
}
struct Shared : CLHEP::HepJamesRandom {
  Shared() : CLHEP::HepJamesRandom(71421) {}
  bool write{},independent{},children{},onChild{};
  std::array<int,rows> next{};
  int offset=0,limit=0,childTurns=0;
  long childDraws=0;
  CLHEP::HepRandomEngine* prior{};
  int event=-1,track=0,pos=0,selected=0;
  long mapped=0,overflow=0;
  std::array<bool,rows> taken{};
  std::vector<double> table;
  std::string path;
  void start(const G4Event& e) {
    const int number=e.GetEventID();
    // For comparison after transport only. No generated state is supplied
    // by the reference job to either test process.
    std::uint64_t signature=14695981039346656037ULL;
    auto hash=[&](double value) {
      std::uint64_t bits;
      std::memcpy(&bits,&value,sizeof bits);
      signature=(signature^bits)*1099511628211ULL;
    };
    int total=0;
    for (int i=0;i<e.GetNumberOfPrimaryVertex();++i) {
      const auto* v=e.GetPrimaryVertex(i);
      hash(v->GetX0()); hash(v->GetY0()); hash(v->GetZ0()); hash(v->GetT0());
      hash(v->GetNumberOfParticle());
      for (int k=0;k<v->GetNumberOfParticle();++k) {
        const auto* p=v->GetPrimary(k);
        hash(p->GetPDGcode()); hash(p->GetPx()); hash(p->GetPy()); hash(p->GetPz());
        ++total;
      }
    }
    check(total>0);
    std::printf("G5_VERTEX event=%d primaries=%d hash=%llu\n",number,total,
                static_cast<unsigned long long>(signature));
    check(!prior && event<0 && number>=0);
    event=number;
    const std::string mode=std::getenv("G5_PRIMARY_PILOT");
    independent=mode=="independent";
    check(mode=="record" || mode=="consume" || mode=="parents" || independent);
    children=mode=="record" || mode=="consume";
    next.fill(0);
    childTurns=0;
    childDraws=0;
    write=mode=="record";
    if (!write) G4Random::getTheEngine()->setSeed(10717331L+number,0);
    if (independent) return;
    path=std::string(std::getenv("G5_DRAW_FOLDER"))+"/"+std::to_string(event)+".bin";
    table.resize(primarySpan+childSpan);
    if (write) {
      // A disjoint padding source for this one development run. Use
      // open-interval dyadic values and overwrite assigned addresses.
      std::mt19937_64 pad(0xb597635aac398923ULL+static_cast<unsigned>(event));
      for (auto& d:table) d=(double(pad()>>12)+0.5)*0x1p-52;
    } else {
      std::ifstream in(path,std::ios::binary);
      in.read(reinterpret_cast<char*>(table.data()),table.size()*sizeof(double));
      check(bool(in) && in.peek()==EOF);
    }
    taken.fill(false);
    mapped=overflow=selected=0;
  }
  void finish(int number) {
    check(!prior && number==event);
    if (independent) { event=-1; return; }
    check(selected>0 && mapped>0);
    if (write) {
      std::ofstream out(path,std::ios::binary);
      out.write(reinterpret_cast<const char*>(table.data()),table.size()*sizeof(double));
      out.close();
      check(bool(out));
    }
    std::printf("G5_CHILDREN event=%d turns=%d shared=%ld\n",event,childTurns,childDraws);
    std::printf("G5_PRIMARY event=%d rows=%d mapped=%ld overflow=%ld\n",event,selected,mapped,overflow);
    event=-1;
  }
  void enter(const G4Track* t) {
    check(event>=0 && !prior);
    if (independent || t->GetCurrentStepNumber()) return;
    const int parent=t->GetParentID();
    onChild=parent!=0;
    if (!onChild) {
      track=t->GetTrackID();
      check(track>0 && track<=rows && !taken.at(track-1));
      taken[track-1]=true;
      ++selected;
      offset=(track-1)*width;
      limit=width;
    } else {
      // Primary IDs are unique for this event. Only direct children
      // of a recorded primary get an address. No child ID from the
      // reference is supplied to the trial. Each slot is used once.
      if (!children || parent<1 || parent>rows || !taken[parent-1]) return;
      int& ordinal=next[parent-1];
      if (ordinal==siblings) return;
      track=t->GetTrackID();
      offset=primarySpan+((parent-1)*siblings+ordinal++)*childWidth;
      limit=childWidth;
      ++childTurns;
    }
    check(offset>=0 && offset+limit<=int(table.size()));
    pos=0;
    prior=G4Random::getTheEngine();
    check(prior && prior!=this);
    G4Random::setTheEngine(this);
  }
  void leave(const G4Track* t) {
    if (!prior) return;
    check(G4Random::getTheEngine()==this && t->GetTrackID()==track && onChild==bool(t->GetParentID()));
    G4Random::setTheEngine(prior);
    prior=nullptr;
  }
  double assign(double z) {
    check(prior);
    if (pos>=limit) { ++overflow; return z; }
    auto& slot=table[offset+pos++];
    if (onChild) ++childDraws;
    ++mapped;
    if (write) slot=z;
    check(slot>0. && slot<=1.);
    return slot;
  }
  double flat() override { return assign(prior->flat()); }
  void flatArray(int n,double* v) override {
    prior->flatArray(n,v);
    for (int i=0;i<n;++i) v[i]=assign(v[i]);
  }
};
Shared& channel() {
  static thread_local Shared value;
  return value;
}
}
namespace dd4hep::sim {
class G5PrimaryEvent : public Geant4EventAction {
public:
  G5PrimaryEvent(Geant4Context* c,const std::string& n):Geant4EventAction(c,n) {}
  void begin(const G4Event* e) override { channel().start(*e); }
  void end(const G4Event* e) override { channel().finish(e->GetEventID()); }
};
class G5PrimaryTrack : public Geant4TrackingAction {
public:
  G5PrimaryTrack(Geant4Context* c,const std::string& n):Geant4TrackingAction(c,n) {}
  void begin(const G4Track* t) override { channel().enter(t); }
  void end(const G4Track* t) override { channel().leave(t); }
};
}
using namespace dd4hep::sim;
DECLARE_GEANT4ACTION(G5PrimaryEvent)
DECLARE_GEANT4ACTION(G5PrimaryTrack)
