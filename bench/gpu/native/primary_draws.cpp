// Development instrument only. A receiver sees one fixed size array of
// doubles per event, with no transport metadata, record counts or tags.
#include <DDG4/Factories.h>
#include <DDG4/Geant4EventAction.h>
#include <DDG4/Geant4TrackingAction.h>
#include <CLHEP/Random/JamesRandom.h>
#include <G4Event.hh>
#include <G4Track.hh>
#ifdef G5_DRAW_PROBE
#include <DDG4/Geant4SteppingAction.h>
#include <G4Step.hh>
#include <G4VProcess.hh>
#include <dlfcn.h>
#include <iomanip>
#endif
#ifdef G5_BIRTH_SLOTS
#include "birth_slots.hh"
#endif
#include <G4PrimaryVertex.hh>
#include <G4PrimaryParticle.hh>
#include <cstring>
#include <cstdint>
#include <Randomize.hh>
#ifdef G5_HOST_TURNS
#include "common_turns.hh"
#ifdef G5_TURN_COUNT
#include <dlfcn.h>
#endif
#if defined(G5_BIRTH_SLOTS) || defined(G5_DRAW_PROBE)
#error "incompatible common turn pilots"
#endif
#endif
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
#ifdef G5_BIRTH_SLOTS
  birthslots::Blocks blocks;
  static_assert(birthslots::Blocks::size*birthslots::Blocks::span==childSpan);
#endif
#ifdef G5_HOST_TURNS
  static_assert(primarySpan==commonturns::Plan::unit);
  commonturns::Plan plan;
  bool primary{};
  long primaryDraws{};
  std::vector<int> reservations;
#ifdef G5_TURN_COUNT
  using Underlying=unsigned long(*)();
  Underlying actual=reinterpret_cast<Underlying>(dlsym(RTLD_DEFAULT,"g5_engine_draws"));
  unsigned long atStart{},atTurn{};
  long atMapped{},outside{},bypass{};
#endif
#endif
  long childDraws=0;
  CLHEP::HepRandomEngine* prior{};
  int event=-1,track=0,pos=0,selected=0;
  long mapped=0,overflow=0;
  std::array<bool,rows> taken{};
  std::vector<double> table;
  std::string path;
#ifdef G5_DRAW_PROBE
  using Count=unsigned long(*)();
  Count count=reinterpret_cast<Count>(dlsym(RTLD_DEFAULT,"g5_engine_draws"));
  unsigned long initial{};
  long marked{};
  std::ofstream receipts;
  void probe(const G4Step* step) {
    if (!prior || onChild) return;
    auto* t=step->GetTrack();
    const int number=t->GetCurrentStepNumber();
    check(t->GetTrackID()==track);
    if (number>32 && (number>256 || number%8)) return;
    const auto& a=*step->GetPreStepPoint();
    const auto& b=*step->GetPostStepPoint();
    auto* by=b.GetProcessDefinedStep();
    receipts<<track<<' '<<number<<' '<<t->GetDefinition()->GetPDGEncoding()<<' '
            <<count()-initial<<' '<<mapped+overflow-marked<<' '
            <<(by ? int(by->GetProcessType())*1000+by->GetProcessSubType() : -1)<<' '
            <<step->GetTotalEnergyDeposit();
    for (auto* p:{&a,&b}) {
      auto x=p->GetPosition(),u=p->GetMomentumDirection();
      receipts<<' '<<x.x()<<' '<<x.y()<<' '<<x.z()<<' '<<u.x()<<' '<<u.y()<<' '<<u.z()
              <<' '<<p->GetKineticEnergy()<<' '<<p->GetGlobalTime();
    }
    receipts<<'\n';
  }
#endif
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
#ifdef G5_DRAW_PROBE
    check(count);
    receipts.open("primary-"+std::to_string(number)+".txt");
    check(bool(receipts));
    receipts<<std::hexfloat;
#endif
    const std::string mode=std::getenv("G5_PRIMARY_PILOT");
    independent=mode=="independent";
    check(mode=="record" || mode=="consume" || mode=="parents" || independent);
    children=mode=="record" || mode=="consume";
    next.fill(0);
#ifdef G5_BIRTH_SLOTS
    blocks.reset();
#endif
    childTurns=0;
    childDraws=0;
    write=mode=="record";
    if (!write) G4Random::getTheEngine()->setSeed(10717331L+number,0);
    if (independent) return;
    path=std::string(std::getenv("G5_DRAW_FOLDER"))+"/"+std::to_string(event)+".bin";
#ifdef G5_DRAW_PROBE
    if (!write) {
#endif
#ifdef G5_HOST_TURNS
    plan.reset();
    primaryDraws=0;
    table.resize(children ? commonturns::Plan::words : primarySpan);
    if (write) commonturns::Plan::pad(table,event);
    else {
      std::ifstream in(path,std::ios::binary);
      in.read(reinterpret_cast<char*>(table.data()),table.size()*sizeof(double));
      check(bool(in));
      in.seekg(0,std::ios::end);
      check(in.tellg()==std::streampos(std::streamoff(commonturns::Plan::words)*std::streamoff(sizeof(double))));
    }
#ifdef G5_TURN_COUNT
    check(actual);
    outside=bypass=0;
    atStart=actual();
#endif
#else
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
#ifdef G5_DRAW_PROBE
    }
#endif
#endif
    taken.fill(false);
    mapped=overflow=selected=0;
  }
  void finish(int number) {
    check(!prior && number==event);
    if (independent) { event=-1; return; }
    check(selected>0 && mapped>0);
#ifdef G5_DRAW_PROBE
    receipts.close();
    check(bool(receipts));
#else
    if (write) {
      std::ofstream out(path,std::ios::binary);
      out.write(reinterpret_cast<const char*>(table.data()),table.size()*sizeof(double));
      out.close();
      check(bool(out));
    }
#endif
#ifdef G5_BIRTH_SLOTS
#ifdef G5_BIRTH_RETRY
    std::printf("G5_RETRY event=%d redirected=%ld\n",event,blocks.redirected);
#endif
    std::printf("G5_BLOCKS event=%d claimed=%ld collided=%ld\n",event,blocks.taken,blocks.collided);
#endif
#ifdef G5_HOST_TURNS
    plan.report(event);
    std::printf("G5_DIRECT event=%d draws=%ld\n",event,primaryDraws);
#ifdef G5_TURN_COUNT
    outside+=long(actual()-atStart);
    std::printf("G5_COVERAGE event=%d outside=%ld bypass=%ld\n",event,outside,bypass);
#endif
#endif
    std::printf("G5_CHILDREN event=%d turns=%d shared=%ld\n",event,childTurns,childDraws);
    std::printf("G5_PRIMARY event=%d rows=%d mapped=%ld overflow=%ld\n",event,selected,mapped,overflow);
    event=-1;
  }
  void enter(const G4Track* t) {
    check(event>=0 && !prior);
#ifdef G5_HOST_TURNS
    if (independent) return;
    primary=!t->GetParentID() && !t->GetCurrentStepNumber();
    if (!primary && !children) return;
    if (!plan.begin(*t,primary)) return;
#else
    if (independent || t->GetCurrentStepNumber()) return;
#endif
    const int parent=t->GetParentID();
    onChild=parent!=0;
#ifdef G5_HOST_TURNS
    if (primary) {
#else
    if (!onChild) {
#endif
      track=t->GetTrackID();
      check(track>0 && track<=rows && !taken.at(track-1));
      taken[track-1]=true;
      ++selected;
      offset=(track-1)*width;
      limit=width;
    } else {
#ifdef G5_HOST_TURNS
      track=t->GetTrackID();
      // The pool owns all reservations on non-initial turns.
      offset=limit=0;
#elif defined(G5_BIRTH_SLOTS)
      if (!children || !blocks.start(*t)) return;
      track=t->GetTrackID();
      offset=primarySpan;
      limit=childSpan;
#else
      // Primary IDs are unique for this event. Only direct children
      // of a recorded primary get an address. No child ID from the
      // reference is supplied to the trial. Each slot is used once.
      if (!children || parent<1 || parent>rows || !taken[parent-1]) return;
      int& ordinal=next[parent-1];
      if (ordinal==siblings) return;
      track=t->GetTrackID();
      offset=primarySpan+((parent-1)*siblings+ordinal++)*childWidth;
      limit=childWidth;
#endif
      ++childTurns;
    }
#ifdef G5_DRAW_PROBE
    initial=count();
    marked=mapped+overflow;
    check(offset>=0 && (write || offset+limit<=int(table.size())));
#else
    check(offset>=0 && offset+limit<=int(table.size()));
#endif
    pos=0;
    prior=G4Random::getTheEngine();
    check(prior && prior!=this);
#ifdef G5_TURN_COUNT
    atTurn=actual();
    outside+=long(atTurn-atStart);
    atMapped=mapped+overflow;
#endif
    G4Random::setTheEngine(this);
  }
  void leave(const G4Track* t) {
    if (!prior) return;
    check(G4Random::getTheEngine()==this && t->GetTrackID()==track && onChild==bool(t->GetParentID()));
#ifdef G5_DRAW_PROBE
    if (!onChild) receipts<<track<<" 0 "<<t->GetDefinition()->GetPDGEncoding()<<' '
                          <<count()-initial<<' '<<mapped+overflow-marked<<'\n';
#endif
#ifdef G5_TURN_COUNT
    atStart=actual();
    const auto gap=long(atStart-atTurn)-(mapped+overflow-atMapped);
    check(gap>=0);
    bypass+=gap;
#endif
    G4Random::setTheEngine(prior);
    prior=nullptr;
  }
#ifdef G5_HOST_TURNS
  // Choose the slot even before drawing the underlying value. Vector
  // calls reserve the full range first and forward the original call.
  int reserve() {
    check(prior);
    if (primary && pos<width) {
      ++primaryDraws;
      return offset+pos++;
    }
    return children ? plan.reserve(primary) : -1;
  }
  double use(int address,double value) {
    if (address<0) { ++overflow; return value; }
    ++mapped;
    if (!primary) ++childDraws;
    auto& slot=table.at(address);
    if (write) slot=value;
    check(slot>0. && slot<=1.);
    return slot;
  }
  double flat() override {
    const auto i=reserve();
    return use(i,prior->flat());
  }
  void flatArray(int n,double* v) override {
    check(n>=0);
    reservations.resize(n);
    for (int i=0;i<n;++i) reservations[i]=reserve();
    prior->flatArray(n,v);
    for (int i=0;i<n;++i) v[i]=use(reservations[i],v[i]);
  }
#else
  double assign(double z) {
    check(prior);
    if (pos>=limit) { ++overflow; return z; }
#ifdef G5_DRAW_PROBE
    if (write) { ++mapped; ++pos; if (onChild) ++childDraws; return z; }
#endif
    int index;
#ifdef G5_BIRTH_SLOTS
    if (onChild) {
      const int k=pos++;
      if (k%blocks.span==0) offset=blocks.claim(k/blocks.span);
      if (offset<0) { ++overflow; return z; }
      index=primarySpan+offset+k%blocks.span;
    } else
#endif
    index=offset+pos++;
    auto& slot=table.at(index);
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
#endif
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

#ifdef G5_DRAW_PROBE
namespace dd4hep::sim {
class G5DrawStep final : public Geant4SteppingAction {
public:
  G5DrawStep(Geant4Context* c,const std::string& n):Geant4SteppingAction(c,n) {}
  void operator()(const G4Step* step,G4SteppingManager*) override { channel().probe(step); }
};
}
DECLARE_GEANT4ACTION(G5DrawStep)
#endif
