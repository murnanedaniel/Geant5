// One DDG4 worker owns a device and defers calorimeter EM tracks until
// Geant4 flushes its tracking managers. Geant4 assigns all secondary IDs.
#include "bridge.hh"
#ifdef G5_HIT_ROUTE
#include "../native/hit_route.hh"
#endif
#ifdef G5_SHARED_SETUP
#include "shared_setup.hh"
#endif
#include "entry.hh"
#include "handback.hh"
#include "service.hh"
#include "cost.hh"
#include <G4Event.hh>
#include <G4PhysicalConstants.hh>
#include <G4EventManager.hh>
#include <G4GammaGeneralProcess.hh>
#ifdef G5_BIRTH_TRACE
#include <G4GeometryTolerance.hh>
#endif
#include <G4HadronicProcess.hh>
#include <G4CrossSectionDataStore.hh>
#include <G4IonTable.hh>
#include <G4LogicalVolume.hh>
#include <G4Material.hh>
#include <cstring>
#include <G4NavigationHistory.hh>
#include <G4Navigator.hh>
#include <G4ProcessManager.hh>
#include <G4Region.hh>
#include <G4StackManager.hh>
#include <G4Step.hh>
#include <G4SteppingManager.hh>
#include <G4TouchableHistory.hh>
#include <G4TrackingManager.hh>
#include <G4TransportationManager.hh>
#include <G4UserSteppingAction.hh>
#include <G4UserTrackingAction.hh>
#include <G4VParticleChange.hh>
#include <G4VSensitiveDetector.hh>
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <dlfcn.h>
#include <deque>
#include <csignal>
#include <execinfo.h>
#include <fstream>
#include <filesystem>
#include <iterator>
#include <limits>
#include <memory>
#include <set>
#include <string>
#include <unordered_map>
#ifdef G5_TEAM
#include <mutex>
#endif

#if defined(G5_STREAM_PLAY) && (!defined(G5_FAST_HOST) || !defined(G5_GRAPH) || !defined(G5_INDEX))
#error G5_STREAM_PLAY requires G5_FAST_HOST, G5_GRAPH and G5_INDEX
#endif
#if defined(G5_RELOCATE) && (!defined(G5_GRAPH) || !defined(G5_INDEX) || !defined(G5_PATHS))
#error G5_RELOCATE requires G5_GRAPH, G5_INDEX and G5_PATHS
#endif
#ifdef G5_FAST_LEAVES
#if !defined(G5_FAST_HOST) || !defined(G5_GRAPH) || !defined(G5_INDEX) || !defined(G5_EMPTY)
#error G5_FAST_LEAVES requires G5_FAST_HOST, G5_GRAPH, G5_INDEX and G5_EMPTY
#endif
#include "../native/child_table.hh"
#ifdef G5_STACK_INDEX
#include "../native/child_stack.hh"
#endif
#endif
#ifdef G5_PATHS
#include "../native/path_index.hh"
#endif
#ifdef G5_DENSE_IDS
#include "../native/track_roots.hh"
#endif
#ifdef G5_GRAPH
#include "../native/history.hh"
#include "../native/packet.hh"
#endif
#ifdef G5_RECOVER
#ifndef G5_STAGEOUT
#define G5_STAGEOUT
#endif
#include "../native/recover.hh"
#elif defined(G5_STAGEOUT)
#include "../native/stageout.hh"
#endif
namespace shower {
#ifdef G5_PHOTON_LINK
int linkPhoton(const G4Track&,int,Particle&,bool&);
#endif
namespace {
using Clock=std::chrono::steady_clock;
double elapsed(Clock::time_point begin) {
  return std::chrono::duration<double,std::milli>(Clock::now()-begin).count();
}
[[noreturn]] void fail(const std::string& reason) {
  throw std::runtime_error("calorimeter transport: "+reason);
}
const char* setting(const char* key) {
  auto* value=std::getenv(key);
  if (!value || !*value) fail(key);
  return value;
}
G4ThreeVector g4(Vec v) { return {v.x,v.y,v.z}; }
bool em(const G4Track& t) {
  int id=t.GetDefinition()->GetPDGEncoding();
  return id==22 || std::abs(id)==11;
}
G4EventManager* manager() { return G4EventManager::GetEventManager(); }

#ifdef G5_RELOCATE
// The registered placements are G4TouchableHistory objects. Use their
// current top volume. A missing history is invalid for a replay step.
auto topVolume(const G4VTouchable* touch) {
  auto* history=touch ? touch->GetHistory() : nullptr;
  auto* physical=history ? history->GetTopVolume() : nullptr;
  if (!physical) fail("missing replay volume");
  return physical;
}
#endif

#ifdef G5_STREAM_PLAY
// Compact indices only for the common keys. Keep the ordered maps for
// everything else and for the complete per-event output.
constexpr int emCodes[]={22,11,-11};
int speciesSlot(int pdg) {
  return pdg==22 ? 0 : pdg==11 ? 1 : pdg==-11 ? 2 : -1;
}
constexpr int processCodes[]={1091,2001,2002,2003,2004,2005,2006,2007,2008,2009,
                              2010,2011,2012,2013,2014,4121,7401};
int processSlot(int id) {
  if (id==1091) return 0;
  if (id>=2001 && id<=2014) return id-2000;
  return id==4121 ? 15 : id==7401 ? 16 : -1;
}
#endif
#ifdef G5_RAW_RECEIPTS
// Hash the entire sorted auxiliary stream before releasing it. This
// stream is independent of all DD4hep callbacks and EDM4hep output.
void rawReceipt(std::uint32_t key,const std::vector<Contribution>& data) {
  using Digest=unsigned char*(*)(const unsigned char*,std::size_t,unsigned char*);
  static auto digest=[] {
    void* lib=dlopen("libcrypto.so.3",RTLD_NOW|RTLD_LOCAL);
    if (!lib) lib=dlopen("libcrypto.so.1.1",RTLD_NOW|RTLD_LOCAL);
    if (!lib) fail("no SHA256 library");
    auto fn=reinterpret_cast<Digest>(dlsym(lib,"SHA256"));
    if (!fn) fail("no SHA256");
    unsigned char check[32];
    const unsigned char abc[]={'a','b','c'};
    if (fn(abc,3,check)!=check || check[0]!=0xba || check[31]!=0xad)
      fail("SHA256 test");
    return fn;
  }();
  unsigned char hash[32];
  auto bytes=data.size()*sizeof(Contribution);
  if (digest(reinterpret_cast<const unsigned char*>(data.data()),bytes,hash)!=hash)
    fail("SHA256 receipt");
  static constexpr char digits[]="0123456789abcdef";
  char encoded[65]{};
  for (int i=0;i<32;++i) {
    encoded[2*i]=digits[hash[i]>>4];
    encoded[2*i+1]=digits[hash[i]&15];
  }
  std::printf("G5_RAW key=%u bytes=%zu sha256=%s\n",key,bytes,encoded);
}
#endif
struct Summary {
#ifdef G5_STAGEOUT
  bool staged=false;
#endif
#ifdef G5_RELOCATE
  long entries{},sharedVolume{},located{};
#endif
#ifdef G5_INTERIOR
  long interior{};
#endif
#ifdef G5_PHOTON_LINK
  int firstSlot=-1;
  long proposals{},applied{},sentDepth{};
#endif
  int event=-1;
  double dispatchMs{},captureMs{},smallKernel{};
#ifdef G5_READBACK
  long matchedHits{};
#endif
  std::uint32_t key{};
  long resumed{},returned{},cells{},nonzeroRest{},protectedLate{},interrupted{},outsideAtBirth{};
  double cellEnergy{},borrowed{},restToMatter{};
  long roots{}, returnVisits{}, exits{}, ends{}, late{}, fallback{}, nuclear{}, vacancies{};
  long calls{}, peak{}, charged{}, photons{}, planes{}, secondary{}, dropped{}, scored{}, recorded{};
#ifdef G5_EMPTY
  long omitted{};
#ifdef G5_CLOSED
  long closed{},closedPackets{},closedBirths{},closedChecked{};
  std::uint64_t branchOrder{};
#endif
#ifdef G5_PACKET_SCORE
  long differentMidpoints{};
#endif
#ifdef G5_SCORE_ONCE
  long reusedScores{};
#ifdef G5_HIT_ROUTE
  long routed{},compared{},delegated{},routeInput{};
  std::uint64_t routeOrder{};
  int routeMode{};
#endif
#endif
#ifdef G5_STACK_RECEIPT
  long retired{};
#endif
#ifdef G5_PASSIVE
  long passivePairs{};
#endif
#endif
  double kernel{}, exchange{}, drainMs{}, tail{}, maxResidual{}, sumResidual{}, deposit{}, dropEnergy{}, lateEnergy{};
  std::uint64_t sent{},received{},peakBytes{};
  std::map<int,long> processes;
  std::map<std::pair<int,int>,long> draws;
  std::vector<int> occupancy;
  std::vector<Contribution> contributions;

#ifdef G5_STREAM_PLAY
  static constexpr int drawBins=64;
  long processBins[std::size(processCodes)]{};
  long drawCounts[std::size(emCodes)][drawBins]{};
  void countStep(int pdg,int id,int n) {
    int k=processSlot(id);
    if (k>=0) ++processBins[k];
    else ++processes[id];
    int i=speciesSlot(pdg);
    if (i>=0 && n>=0 && n<drawBins) ++drawCounts[i][n];
    else ++draws[{pdg,n}];
  }
  void collectCounts() {
    for (std::size_t k=0;k<std::size(processCodes);++k)
      if (processBins[k]) processes[processCodes[k]]+=processBins[k];
    for (std::size_t i=0;i<std::size(emCodes);++i)
      for (int n=0;n<drawBins;++n)
        if (drawCounts[i][n]) draws[{emCodes[i],n}]+=drawCounts[i][n];
  }
#endif
  void save() {
    if (event<0) return;
#ifdef G5_TEAM
    static std::mutex log;
    std::lock_guard<std::mutex> guard(log);
#endif
#ifdef G5_AUDIT
#ifdef G5_READBACK
    std::printf("G5_MATCHED event=%d hits=%ld\n",event,matchedHits);
#endif
    std::printf("G5_SURFACE event=%d outward=%ld\n",event,outsideAtBirth);
    std::printf("G5_PARTIAL event=%d flights=%ld\n",event,interrupted);
#endif
#ifdef G5_EMPTY
#ifdef G5_STACK_RECEIPT
    std::printf("G5_RECEIPT event=%d retired=%ld\n",event,retired);
    if (retired!=omitted) fail("missed a device completion at stacking");
#endif
#ifdef G5_SCORE_ONCE
#ifdef G5_HIT_ROUTE
    if (routed+delegated!=scored || routed>routeInput || compared>routed)
      fail("incomplete sensitive callback receipts");
    std::printf("G5_HIT_ROUTE key=%u mode=%d prepared=%ld used=%ld checked=%ld ordinary=%ld order=%llu\n",
                key,routeMode,routeInput,routed,compared,delegated,
                static_cast<unsigned long long>(routeOrder));
#endif
    std::printf("G5_SCORES event=%d reused=%ld\n",event,reusedScores);
#endif
#ifdef G5_PACKET_SCORE
    std::printf("G5_MIDPOINT event=%d photons=%ld\n",event,differentMidpoints);
#endif
#ifdef G5_CLOSED
#ifdef G5_CLOSED_SHADOW
    constexpr int checking=1;
#else
    constexpr int checking=0;
#endif
    if (closedChecked!=closed*checking) fail("unverified closed branch");
    std::printf("G5_CLOSED key=%u tracks=%ld packets=%ld births=%ld checked=%ld shadow=%d order=%llu\n",
                key,closed,closedPackets,closedBirths,closedChecked,checking,static_cast<unsigned long long>(branchOrder));
#endif
    std::printf("G5_EMPTY event=%d histories=%ld\n",event,omitted);
#ifdef G5_PASSIVE
    std::printf("G5_PASSIVE event=%d pairs=%ld bytes_saved=%zu\n",
                event,passivePairs,passivePairs*sizeof(odd::Packet));
#endif
#endif
#ifdef G5_PHOTON_LINK
    if (applied!=sentDepth || applied>proposals) fail("unsettled photon depths");
    std::printf("G5_LINK event=%d proposals=%ld applied=%ld sent=%ld first=%d\n",
                event,proposals,applied,sentDepth,firstSlot);
#endif
    if (roots+returnVisits!=ends+exits+resumed+returned) fail("unbalanced track dispatch");
    auto finalize=Clock::now();
    if (!contributions.empty()) {
      std::sort(contributions.begin(),contributions.end(),ContributionOrder{});
      for (std::size_t i=0,j;i<contributions.size();i=j) {
        j=i+1;
        while (j<contributions.size() && contributions[i].cell==contributions[j].cell &&
               contributions[i].collection==contributions[j].collection) ++j;
        auto cell=sumCell(contributions.data(),i,j);
        if (!(cell.energyGeV>0) || cell.event!=key) fail("invalid cell sum");
        cellEnergy+=cell.energyGeV;
        ++cells;
      }
    }
#ifdef G5_INTERIOR
    std::printf("G5_INTERIOR event=%d known=%ld\n",event,interior);
#endif
#ifdef G5_RELOCATE
    std::printf("G5_RELOCATE event=%d entries=%ld shared=%ld located=%ld\n",
                event,entries,sharedVolume,located);
#endif
    std::printf("G5_LIVE event=%d roots=%ld reentries=%ld exits=%ld ends=%ld late=%ld fallback=%ld "
                "nuclear=%ld vacancies=%ld launches=%ld peak=%ld charged=%ld photons=%ld planes=%ld "
                "secondary=%ld dropped=%ld sensitive=%ld contributions=%ld kernel_ms=%.9g exchange_ms=%.9g "
                "drain_ms=%.9g tail_ms=%.9g max_residual=%.12g sum_residual=%.12g deposit=%.12g "
                "drop_energy=%.12g late_energy=%.12g input_bytes=%lu output_bytes=%lu peak_bytes=%lu "
                "key=%u resumed=%ld returned=%ld cells=%ld cell_gev=%.12g sum_ms=%.9g "
                "borrowed=%.12g rest_returned=%.12g rest_steps=%ld protected_late=%ld\n",
                event,roots,returnVisits,exits,ends,late,fallback,nuclear,vacancies,calls,peak,
                charged,photons,planes,secondary,dropped,scored,recorded,kernel,exchange,drainMs,
                tail,maxResidual,sumResidual,deposit,dropEnergy,lateEnergy,
                static_cast<unsigned long>(sent),static_cast<unsigned long>(received),
                static_cast<unsigned long>(peakBytes),key,resumed,returned,cells,cellEnergy,
                elapsed(finalize),borrowed,restToMatter,nonzeroRest,protectedLate);
#ifdef G5_STREAM_PLAY
    collectCounts();
#endif
    for (auto [code,n]:processes) std::printf("G5_PROCESS %d %d %ld\n",event,code,n);
    for (auto [pair,n]:draws) std::printf("G5_DRAW %d %d %d %ld\n",event,pair.first,pair.second,n);
    std::printf("G5_QUEUE %d",event);
    for (int live:occupancy) std::printf(" %d",live);
    std::printf("\n");
    auto writeStart=Clock::now();
    if (!contributions.empty()) {
#ifdef G5_RAW_RECEIPTS
      rawReceipt(key,contributions);
      if (std::getenv("G5_KEEP_AUXILIARY"))
#endif
      {
        std::ofstream out("contributions-"+std::to_string(event)+".bin",std::ios::binary);
        out.write(reinterpret_cast<const char*>(contributions.data()),contributions.size()*sizeof(Contribution));
        out.close();
        if (!out) fail("contribution file");
      }
    }
    if (std::getenv("G5_SHOWER_COST"))
      std::printf("G5_HOST event=%d dispatch_ms=%.12g capture_ms=%.12g small_kernel_ms=%.12g file_ms=%.12g\n",
                  event,dispatchMs,captureMs,smallKernel,elapsed(writeStart));
    std::fflush(stdout);
  }
};
#ifdef G5_SHARED_SETUP
#include "summary_output.inc"
#endif
#ifdef G5_HIT_ROUTE
#include "../native/hit_route.inc"
#endif
struct Pending {
  G4Track* track;
  Particle start;
};
#ifdef G5_RECOVER
// A root can be played directly from its contiguous upload. The overload
// for Pending also covers stack children and the non-graph tape reader.
struct ReplayInput {
  G4Track* track;
  const Particle& start;
  ReplayInput(G4Track* t,const Particle& p):track(t),start(p) {}
  ReplayInput(const Pending& source):ReplayInput(source.track,source.start) {}
};
#else
using ReplayInput=Pending;
#endif
#ifdef G5_SHARED_SETUP
// Only immutable, pointer-free geometry data are shared. Never publish
// touchables, a Geant4 process, the navigator or a worker allocator.
struct SetupTables {
  std::once_flag once;
  std::vector<Node> nodes;
  std::vector<Face> faces;
  std::vector<int> deviceCouple;
  std::map<int,std::string> materials;
  std::string file;
  LocalPaths localPaths;
  Index index;
};
std::shared_ptr<SetupTables> workerTables() {
  if (setup::mode()==setup::Mode::ordinary) return std::make_shared<SetupTables>();
  static auto shared=std::make_shared<SetupTables>();
  return shared;
}
#endif
struct Worker {
  const DeviceAPI* api{};
#ifdef G5_GRAPH
  const odd::Native* native{};
#ifdef G5_STAGEOUT
  stageout::State stage;
#else
  odd::Response batch{};
#endif
#ifdef G5_INDEX
  struct HistoryStart {
    std::uint64_t key;
    int head;
#ifdef G5_RECOVER
    // Preserve the original child table footprint. Check the signed
    // placement range including the negative root sentinel.
    signed int born:31;
    unsigned slot:1;
    HistoryStart()=default;
    HistoryStart(std::uint64_t k,int h,int place,unsigned part=0)
        :key(k),head(h),born(place),slot(part) {
      if (born!=place || slot!=part) fail("recover history range");
    }
#else
    int born=-1;
#ifdef G5_STAGEOUT
    stageout::Part* owner=nullptr;
#endif
#endif
  };
#ifdef G5_RECOVER
  static_assert(sizeof(HistoryStart)==16);
  stageout::Part& records(const HistoryStart& start) { return stage.parts[start.slot]; }
#elif defined(G5_STAGEOUT)
  stageout::Part& records(HistoryStart start) {
    if (!start.owner) fail("missing stageout owner");
    return *start.owner;
  }
#else
  Worker& records(const HistoryStart&) { return *this; }
#endif
#ifdef G5_FAST_LEAVES
#ifdef G5_STACK_INDEX
  ChildStack<HistoryStart> child;
#else
  ChildTable<HistoryStart> child;
#endif
#else
  std::unordered_map<G4Track*,HistoryStart> child;
#endif
#ifndef G5_STAGEOUT
  int remaining=0;
#ifdef G5_HIT_ROUTE
  int routePending=0;
#endif
#ifdef G5_CLOSED
  std::vector<unsigned char> tree;
  int outstandingTrees=0;
#ifdef G5_CLOSED_SHADOW
  const G4Track* shadowTrack=nullptr;
  double shadowWeight{};
#else
  G4TrackVector branchChildren;
#endif
#endif
#endif
#ifdef G5_INTERIOR
  bool verifyBirth=std::getenv("G5_VERIFY_BIRTH")!=nullptr;
  struct BirthCheck {
    G4Track* track{};
    int id=-1;
    G4ThreeVector pos,dir;
    double energy{};
  } birth;
#endif
#ifdef G5_READBACK
  std::vector<unsigned char> read;
  int unread=0;
#endif
#ifdef G5_EMPTY
#ifndef G5_STAGEOUT
  int empty=0;
#endif
#ifdef G5_STACK_RECEIPT
  // These non-owning pointers live for exactly one StackTracks call.
  std::vector<const G4Track*> completed;
  std::size_t consumed{};
#endif
#endif
#else
  std::unordered_map<std::uint64_t,int> head;
  std::unordered_map<G4Track*,std::uint64_t> child;
  std::vector<int> nextRecord;
#endif
#ifdef G5_SHARED_SETUP
  std::shared_ptr<SetupTables> tables=workerTables();
  const std::vector<int>& deviceCouple=tables->deviceCouple;
#else
  std::vector<int> deviceCouple;
#endif
  bool ready() const { return native; }
  void complete() {
#ifdef G5_INDEX
#if defined(G5_EMPTY) && !defined(G5_STAGEOUT)
    if (empty) fail("unconsumed empty histories");
#endif
#ifdef G5_READBACK
    if (unread) fail("unmatched GPU contributions");
#endif
#ifdef G5_INTERIOR
    if (birth.track) fail("unverified Geant4 birth");
#endif
#ifdef G5_STAGEOUT
    if (!child.empty()) fail("unsettled stageout children");
    stage.retire();
#else
#ifdef G5_CLOSED
    if (outstandingTrees) fail("lost closed branch");
#endif
#ifdef G5_HIT_ROUTE
    if (routePending) fail("lost device cell");
#endif
    if (remaining || !child.empty()) fail("unsettled device records");
#endif
#if defined(G5_STACK_TRACE) && defined(G5_AUDIT)
    if (!restPhotons.empty()) fail("missing late annihilation stack decision");
#endif
#else
    if (!head.empty() || !child.empty()) fail("unsettled device records");
#endif
  }
#else
  bool ready() const { return api; }
  void complete() const {}
#endif
  bool score=true;
#ifdef G5_HIT_ROUTE
  HitRoute route;
#endif
  // Copying a null G4TouchableHandle dereferences its count. Paths arrive
  // out of order, so grow without relocating the not-yet-filled slots.
  std::deque<G4TouchableHandle> touch;
#ifdef G5_SHARED_SETUP
  const std::vector<Node>& nodes=tables->nodes;
  const std::vector<Face>& faces=tables->faces;
  const Index& index=tables->index;
  const LocalPaths& localPaths=tables->localPaths;
#else
  std::vector<Node> nodes;
  std::vector<Face> faces;
  Index index;
#endif
#ifdef G5_PATHS
#ifndef G5_SHARED_SETUP
  LocalPaths localPaths;
#endif
#ifdef G5_RELOCATE
  bool verifyRelocate=std::getenv("G5_VERIFY_RELOCATE")!=nullptr;
#endif
  bool verifyPaths=
#ifdef G5_RELOCATE
      verifyRelocate ||
#endif
#ifdef G5_SHARED_SETUP
      setup::mode()==setup::Mode::shadow ||
#endif
      std::getenv("G5_VERIFY_PATHS")!=nullptr;
#endif
#ifdef G5_RECOVER
  recover::Queue<Pending> pending;
#else
  std::vector<Pending> pending;
#endif
#if defined(G5_STAGEOUT) && !defined(G5_RECOVER)
  std::vector<Particle> snapshot(std::size_t begin,std::size_t end) const {
    if (begin>=end || end>pending.size() || end-begin>(1u<<19)) fail("stageout input range");
    std::vector<Particle> input;
    input.reserve(end-begin);
    for (std::size_t i=begin;i<end;++i) {
      if (pending[i].start.id.event!=stats.key) fail("stageout event mismatch");
      input.push_back(pending[i].start);
    }
    return input;
  }
  std::unique_ptr<stageout::Request> submit(std::size_t begin,std::size_t end) const {
    return std::make_unique<stageout::Request>(native,setting("G5_NATIVE_ROOT"),setting("G5_ATOMIC"),
                                               snapshot(begin,end));
  }
#endif
  std::unordered_map<int,Particle> entering;
  std::unordered_map<int,std::uint64_t> randomBlock;
  std::set<int> hostOnly;
  std::map<std::pair<int,int>,G4VProcess*> processes;
#ifdef G5_FAST_HOST
  G4ParticleDefinition* speciesCache[3]{};
#ifdef G5_STREAM_PLAY
  G4VProcess* processCache[std::size(emCodes)][std::size(processCodes)]{};
#endif
#endif
#ifdef G5_REUSE_STEP
  // The ordinary G4 stepping manager reinitializes a step per track.
  // Keep separate storage for this reader until the worker is destroyed.
  G4Step playback;
  G4TrackVector* playbackChildren=playback.NewSecondaryVector();
#endif
  Summary stats;
#ifdef G5_SHARED_SETUP
  std::future<void> saved;
#endif
  std::unique_ptr<cost::Replay> replay;
  int seed{};
#if defined(G5_STACK_TRACE) && defined(G5_AUDIT)
  std::map<int,int> restPhotons;
#endif
#ifdef G5_DENSE_IDS
  TrackRoots roots;
#endif
  std::unordered_map<int,int> ancestry;
  G4Navigator locator;

  void event() {
    int current=manager()->GetConstCurrentEvent()->GetEventID();
    if (current==stats.event) return;
    complete();
#ifdef G5_STACK_INDEX
    if (stats.event>=0) child.finish(stats.key);
#endif
    if (!pending.empty() || !entering.empty()) fail("event changed with "+
        std::to_string(pending.size())+" pending and "+std::to_string(entering.size())+" suspended");
#ifdef G5_SHARED_SETUP
    saveSummary(stats,saved,false);
#else
    stats.save();
#endif
    stats=Summary{};
    if (current<0 || current>=65536) fail("event key overflow");
    stats.event=current;
#ifdef G5_HIT_ROUTE
    stats.routeMode=route.mode;
#endif
    stats.key=(std::uint32_t(seed)<<16)|std::uint32_t(current);
#ifdef G5_DENSE_IDS
    roots.clear();
#endif
    ancestry.clear();
    hostOnly.clear();
    randomBlock.clear();
  }

  int placement(const G4VTouchable* v) const {
#ifdef G5_RELOCATE
    if (!v) return outside;
#else
    if (!v || !v->GetVolume()) return outside;
#endif
#ifdef G5_PATHS
    const int quick=localPaths.locate(nodes,*v);
    if (!verifyPaths && quick!=LocalPaths::retry) return quick;
#ifdef G5_RELOCATE
    if (!v->GetVolume()) {
      if (quick!=outside && quick!=LocalPaths::retry) fail("null physical path mismatch");
      return outside;
    }
#endif
#endif
    int full=findPath(index,v->GetHistoryDepth()+1,[&](Key& k,int j) {
      k.push_back(v->GetVolume(j)->GetInstanceID());
      k.push_back(v->GetCopyNumber(j));
    });
#ifdef G5_PATHS
    if (quick!=LocalPaths::retry && quick!=full) fail("physical path mismatch");
#endif
    return full;
  }

  G4VProcess* process(G4ParticleDefinition* particle,int code) {
#ifdef G5_STREAM_PLAY
    int i=speciesSlot(particle->GetPDGEncoding()),k=processSlot(code);
    if (i>=0 && k>=0) {
      auto& cached=processCache[i][k];
      if (!cached) cached=resolveProcess(particle,code);
      return cached;
    }
#endif
    return resolveProcess(particle,code);
  }

  G4VProcess* resolveProcess(G4ParticleDefinition* particle,int code) {
    auto key=std::make_pair(particle->GetPDGEncoding(),code);
    auto prior=processes.find(key);
    if (prior!=processes.end()) return prior->second;
    auto* list=particle->GetProcessManager()->GetProcessList();
    G4VProcess* p=nullptr;
    for (int j=0;j<int(list->size());++j) {
      auto* q=(*list)[j];
      if (int(q->GetProcessType())*1000+q->GetProcessSubType()==code) { p=q; break; }
      if (auto* general=dynamic_cast<G4GammaGeneralProcess*>(q)) {
        if (code==4121) p=general->GetGammaNuclear();
        const char* name=code==2011 ? "Rayl" : code==2012 ? "phot" :
                         code==2013 ? "compt" : code==2014 ? "conv" : nullptr;
        if (name) p=general->GetEmProcess(name);
      }
      if (code==4121 && dynamic_cast<G4HadronicProcess*>(q)) p=q;
      if (p) break;
    }
    if (!p) fail("no process "+std::to_string(code)+" for "+particle->GetParticleName());
    processes[key]=p;
    return p;
  }

  void add(G4TrackVector& children,G4Track& t,const Secondary& s,const G4TouchableHandle& volume) {
#ifdef G5_FAST_HOST
    int index=s.pdg==22 ? 0 : s.pdg==11 ? 1 : s.pdg==-11 ? 2 : -1;
#endif
#ifdef G5_FAST_LEAVES
    // Only uncached species, including every ion, need the table.
    auto* particles=index<0 ? G4ParticleTable::GetParticleTable() : nullptr;
#else
    auto* particles=G4ParticleTable::GetParticleTable();
#endif
#ifdef G5_FAST_HOST
    auto* species=index<0 ? particles->FindParticle(s.pdg) : speciesCache[index];
#else
    auto* species=particles->FindParticle(s.pdg);
#endif
    if (!species && s.pdg>1000000000)
      species=particles->GetIonTable()->GetIon((s.pdg/10000)%1000,(s.pdg/10)%1000,0.);
    if (!species) fail("secondary species "+std::to_string(s.pdg));
    auto* dyn=new G4DynamicParticle(species,g4(s.direction),s.energy*CLHEP::MeV);
    dyn->SetPolarization(g4(s.polarization));
    auto* child=new G4Track(dyn,t.GetGlobalTime(),t.GetPosition());
    child->SetWeight(t.GetWeight());
    child->SetParentID(t.GetTrackID());
    child->SetCreatorProcess(process(t.GetDefinition(),s.creator));
    child->SetTouchableHandle(volume);
    if (s.energy==0) child->SetTrackStatus(fStopButAlive);
    children.push_back(child);
  }
};
// Run until Geant4 run-end callbacks, before thread-local allocators go away.
thread_local Worker* worker=nullptr;
}

#ifdef G5_CLOSED_SHADOW
void closedReason(const G4Track* t,int reason,bool hit,bool energetic) {
  if (!worker || !worker->shadowTrack) return;
  if (t!=worker->shadowTrack || t->GetTrackStatus()!=fStopAndKill ||
      t->GetUserInformation() || reason || hit || energetic) fail("observable closed track");
  ++worker->stats.closedChecked;
  worker->shadowTrack=nullptr;
}
#endif

void registerPath(int id,const G4NavigationHistory& history) {
  if (!worker) {
    if (std::getenv("G5_SHOWER_TRACE")) {
      std::signal(SIGSEGV,[](int signum) {
        void* frames[48];
        int size=backtrace(frames,48);
        backtrace_symbols_fd(frames,size,2);
        std::_Exit(128+signum);
      });
    }
    worker=new Worker;
  }
  if (worker->touch.size()<=std::size_t(id)) worker->touch.resize(id+1);
  worker->touch[id]=G4TouchableHandle(new G4TouchableHistory(history));
}

#ifdef G5_SHARED_SETUP
void verifyPath(int id,const G4NavigationHistory& history) {
  if (!worker) fail("missing worker in geometry shadow");
  const auto& stored=worker->touch.at(id);
  G4TouchableHistory original(history);
  int depth=original.GetHistoryDepth();
  if (stored->GetHistoryDepth()!=depth) fail("different worker path depth");
  for (int i=0;i<=depth;++i)
    if (stored->GetVolume(i)!=original.GetVolume(i) ||
        stored->GetCopyNumber(i)!=original.GetCopyNumber(i)) fail("different worker physical path");
}
#endif

void attach(const std::vector<Node>& nodes,const std::vector<Face>& faces) {
  if (!worker || worker->touch.size()!=nodes.size()) fail("placement count");
  auto& w=*worker;
  std::string name=std::filesystem::current_path().filename().string();
  if (name.size()!=4 || name.front()!='w') fail("expected worker directory");
  w.seed=std::stoi(setting("G5_SHOWER_SEED"))+std::stoi(name.substr(1));
  if (w.seed<1 || w.seed>=65536) fail("seed overflow");
  if (std::getenv("G5_SHOWER_COST")) w.replay=std::make_unique<cost::Replay>();
#ifdef G5_FAST_HOST
  const int codes[]={22,11,-11};
  for (int k=0;k<3;++k) {
    auto* a=G4ParticleTable::GetParticleTable()->FindParticle(codes[k]);
    if (!a || a->GetPDGEncoding()!=codes[k]) fail("species lookup");
    w.speciesCache[k]=a;
  }
#endif
#ifdef G5_SHARED_SETUP
  auto start=setup::Clock::now();
  bool owner=false;
  auto& data=*w.tables;
  const std::string file=setting("G5_SHOWER_GEOMETRY");
  std::call_once(data.once,[&] {
    owner=true;
    data.file=file;
    data.index=paths(nodes);
    data.nodes=nodes;
    data.faces=faces;
    data.localPaths.build(nodes);
    std::ifstream in(file,std::ios::binary);
    Header h{};
    in.read(reinterpret_cast<char*>(&h),sizeof h);
    if (!in || h.magic!=magic || h.nodes!=int(nodes.size()) || h.faces!=int(faces.size()))
      fail("geometry header");
    std::ifstream mapping(file+".materials");
    int id;
    std::string name;
    while (mapping>>id>>name) data.materials[id]=name;
    std::vector<Node> stored(nodes.size());
    in.read(reinterpret_cast<char*>(stored.data()),stored.size()*sizeof(Node));
    if (!in) fail("truncated geometry nodes");
    data.deviceCouple.reserve(nodes.size());
    for (int i=0;i<h.nodes;++i) {
      const auto& a=stored[i];
      const auto& v=nodes[i];
      if (a.copy!=v.copy || a.parent!=v.parent || a.physicalId!=v.physicalId ||
          a.region!=v.region || a.readout.volume!=v.readout.volume ||
          a.readout.pitchX!=v.readout.pitchX || a.readout.pitchV!=v.readout.pitchV ||
          a.firstChild!=v.firstChild || a.children!=v.children ||
          std::memcmp(&a.local,&v.local,sizeof(Transform))) fail("inconsistent placement "+std::to_string(i));
      data.deviceCouple.push_back(a.couple);
    }
    std::vector<Face> surfaces(faces.size());
    in.read(reinterpret_cast<char*>(surfaces.data()),surfaces.size()*sizeof(Face));
    if (!in || std::memcmp(surfaces.data(),faces.data(),faces.size()*sizeof(Face))) fail("surface mismatch");
  });
  const auto& shared=data;
  if (shared.file!=file || shared.nodes.size()!=nodes.size() || shared.faces.size()!=faces.size())
    fail("different worker geometry");
  for (int k=0;k<int(nodes.size());++k) {
    auto* lv=w.touch[k]->GetVolume()->GetLogicalVolume();
    if (shared.materials.at(w.deviceCouple.at(k))!=lv->GetMaterial()->GetName()) fail("worker material");
    if (w.placement(w.touch[k]())!=k) fail("placement table mismatch");
  }
  std::printf("G5_PATH_INDEX nodes=%zu checked=%d\n",nodes.size(),int(w.verifyPaths));
#ifdef G5_RELOCATE
  std::printf("G5_VOLUME_CHECK enabled=%d\n",int(w.verifyRelocate));
#endif
  w.locator.SetWorldVolume(G4TransportationManager::GetTransportationManager()->GetNavigatorForTracking()->GetWorldVolume());
  const double tableMs=setup::ms(start);
#else
  w.index=paths(nodes);
  w.nodes=nodes;
#ifdef G5_PATHS
  w.localPaths.build(nodes);
  for (int k=0;k<int(nodes.size());++k) {
    if (w.placement(w.touch[k]())!=k) fail("placement table mismatch");
  }
  std::printf("G5_PATH_INDEX nodes=%zu checked=%d\n",nodes.size(),int(w.verifyPaths));
#ifdef G5_RELOCATE
  std::printf("G5_VOLUME_CHECK enabled=%d\n",int(w.verifyRelocate));
#endif
#endif
  w.faces=faces;
  w.locator.SetWorldVolume(G4TransportationManager::GetTransportationManager()->GetNavigatorForTracking()->GetWorldVolume());
  const std::string file=setting("G5_SHOWER_GEOMETRY");
  std::ifstream in(file,std::ios::binary);
  Header h{};
  in.read(reinterpret_cast<char*>(&h),sizeof(h));
  if (!in || h.magic!=magic || h.nodes!=int(nodes.size()) || h.faces!=int(faces.size())) fail("geometry header");
  std::map<int,std::string> materials;
  std::ifstream mapping(file+".materials");
  int id;
  std::string material;
  while (mapping>>id>>material) materials[id]=material;
  for (int i=0;i<h.nodes;++i) {
    Node stored{};
    in.read(reinterpret_cast<char*>(&stored),sizeof stored);
#ifdef G5_GRAPH
    w.deviceCouple.push_back(stored.couple);
#endif
    const auto& v=nodes[i];
    auto* lv=w.touch[i]->GetVolume()->GetLogicalVolume();
#ifdef G5_HIT_ROUTE
    if (!in || stored.readout.axis!=v.readout.axis || stored.readout.collection!=v.readout.collection)
      fail("inconsistent readout axis or collection");
#endif
    if (!in || stored.copy!=v.copy || stored.parent!=v.parent || stored.physicalId!=v.physicalId ||
        stored.region!=v.region || stored.readout.volume!=v.readout.volume ||
        stored.readout.pitchX!=v.readout.pitchX || stored.readout.pitchV!=v.readout.pitchV ||
        stored.firstChild!=v.firstChild || stored.children!=v.children ||
        std::memcmp(&stored.local,&v.local,sizeof(Transform)) ||
        materials.at(stored.couple)!=lv->GetMaterial()->GetName()) fail("inconsistent placement "+std::to_string(i));
  }
  for (const auto& face:faces) {
    Face stored{};
    in.read(reinterpret_cast<char*>(&stored),sizeof stored);
    if (!in || std::memcmp(&stored,&face,sizeof face)) fail("surface mismatch");
  }
#endif
  w.score=std::getenv("G5_SHOWER_NO_OUTPUT")==nullptr;
#ifdef G5_HIT_ROUTE
  if (!w.score || std::string(setting("G5_CALO_TRUTH"))!="all") fail("cell route needs full output");
  w.route.open();
#endif
#ifdef G5_CLOSED
  if (!w.score || std::string(setting("G5_CALO_TRUTH"))!="all") fail("closed playback requires full truth");
#endif
  void* library=dlopen(setting("G5_SHOWER_LIBRARY"),RTLD_NOW|RTLD_LOCAL);
  if (!library) fail(dlerror());
#ifdef G5_GRAPH
  auto native=reinterpret_cast<decltype(&g5_graph_api)>(dlsym(library,"g5_graph_api"));
  if (!native) fail("no graph API");
  w.native=native();
#ifdef G5_STAGEOUT
  w.stage.configure();
#ifdef G5_RECOVER
  w.pending.configure(w.stage);
#endif
#endif
  if (w.native->open(setting("G5_NATIVE_ROOT"),setting("G5_ATOMIC"))) fail(w.native->error());
#ifdef G5_SHARED_SETUP
  std::printf("G5_SETUP_TABLES mode=%s owner=%d nodes=%zu faces=%zu table_ms=%.6f service_ms=%.6f\n",
              setup::label(),int(owner),nodes.size(),faces.size(),tableMs,setup::ms(start)-tableMs);
#endif
#else
  auto get=reinterpret_cast<decltype(&g5_shower_api)>(dlsym(library,"g5_shower_api"));
  if (!get) fail("no device API");
  w.api=get();
  if (w.api->open(setting("G5_SHOWER_DATA"),file.c_str(),setting("G5_SHOWER_ALIGNMENT"))) fail(w.api->error());
#endif
}

namespace {
#ifdef G5_GRAPH
bool consume(Worker&,G4Track*);
#ifdef G5_EMPTY
bool consumeEmpty(Worker&,G4Track*,int&);
#endif
#endif
Particle particle(G4Track* t,const G4VTouchable& location,bool boundary,[[maybe_unused]] int placed) {
  int id=t->GetTrackID();
  auto* creator=t->GetCreatorProcess();
  int code=creator ? int(creator->GetProcessType())*1000+creator->GetProcessSubType() : -1;
#ifdef G5_DENSE_IDS
  if (id<=0) fail("invalid Geant4 track ID");
  int root=worker->roots.root(id,t->GetParentID());
  auto random=worker->randomBlock.find(id);
  auto block=random==worker->randomBlock.end() ? std::uint64_t(0) : random->second;
#ifdef G5_ROOT_CHECK
  auto& shadow=worker->ancestry;
  auto up=shadow.find(t->GetParentID());
  int expected=shadow.emplace(id,up==shadow.end() ? id : up->second).first->second;
  if (expected!=root || block!=worker->randomBlock[id]) fail("Geant4 root mapping");
#endif
#else
  auto block=worker->randomBlock[id];
  auto& tree=worker->ancestry;
  auto parent=tree.find(t->GetParentID());
  int root=tree.emplace(id,parent==tree.end() ? id : parent->second).first->second;
#endif
  Identity identity{worker->stats.key,std::uint64_t(id),std::uint64_t(t->GetParentID()),
                    std::uint64_t(root),t->GetDefinition()->GetPDGEncoding(),code};
  History history;
#ifdef G5_RELOCATE
  // Reuse only the immediate caller's query on this same touchable.
  if (placed<0 || (worker->verifyRelocate && placed!=worker->placement(&location)))
    fail("entry placement mismatch");
  const int known=placed;
  ++worker->stats.entries;
#elif defined(G5_STACK_INDEX)
  if (placed<0) fail("missing cached placement");
#ifdef G5_STACK_INDEX_SHADOW
  if (placed!=worker->placement(&location)) fail("different cached placement");
#endif
  const int known=placed;
#elif defined(G5_PATHS)
  const int known=worker->placement(&location);
#else
  const int known=outside;
#endif
  if (boundary) {
    auto* list=t->GetDefinition()->GetProcessManager()->GetProcessList();
    for (int i=0;i<int(list->size());++i) {
      auto* p=(*list)[i];
      const auto& name=p->GetProcessName();
      int k=name=="eIoni" || name=="GammaGeneralProc" ? 0 : name=="eBrem" ? 1 :
            name=="annihil" ? 2 : name=="CoulombScat" ? 4 :
            name=="electronNuclear" || name=="positronNuclear" ? 3 : -1;
#ifdef G5_GRAPH
      if (identity.pdg!=22)
        odd::history(history,p,k,location,worker->deviceCouple.at(known>=0 ? known : worker->placement(&location)));
#endif
      double mfp=p->GetCurrentInteractionLength();
      if (k>=0 && p->GetNumberOfInteractionLengthLeft()>=0 && mfp>0 && mfp<DBL_MAX)
        history.depth[k]=std::max(0.,p->GetNumberOfInteractionLengthLeft()-t->GetStep()->GetStepLength()/mfp);
    }
  }
  return enter(worker->index,*t,location,identity,history,t->GetCurrentStepNumber(),
               block,boundary,known);
}
}

#ifdef G5_INTERIOR
#include "../native/interior.inc"
#endif
#ifdef G5_FAST_HOST
bool completedBeforeNavigation(G4Track* t) {
  if (!worker || !worker->ready() || !em(*t)) return false;
  auto& w=*worker;
  auto found=w.child.find(t);
  if (found==w.child.end()) return false;
  w.event();
  if (found->second.head!=-2) {
#ifdef G5_INTERIOR
    return found->second.head>=0 && interior(w,t,found->second.born);
#else
    return false;
#endif
  }
#ifdef G5_FAST_LEAVES
  // event() fails on a changed event with outstanding histories.
  auto& budget=w.records(found->second).empty;
  w.child.erase(found);
  return consumeEmpty(w,t,budget);
#else
  return consume(w,t);
#endif
}
#endif
#ifdef G5_STACK_RECEIPT
bool finishedOnDevice(const G4Track* t) {
  if (!worker) return false;
  auto& w=*worker;
  if (w.consumed==w.completed.size() || w.completed[w.consumed]!=t) return false;
  if (t->GetTrackID()<=0 || t->GetParentID()<=0 || t->GetCurrentStepNumber()!=0 ||
      t->GetUserInformation() || t->GetKineticEnergy()>=100.*CLHEP::MeV ||
      !em(*t) || --w.empty<0) fail("invalid completed daughter");
  ++w.consumed;
  ++w.stats.roots;
  ++w.stats.ends;
  ++w.stats.omitted;
  ++w.stats.retired;
  return true; // The stack owns and disposes of this already transported track.
}
#endif
bool accept(G4Track* t) {
  if (!worker || !worker->ready() || !em(*t)) return false;
  auto& w=*worker;
  w.event();
#ifdef G5_GRAPH
#ifdef G5_INTERIOR
  if (w.verifyBirth) checkBirth(w,t);
#endif
  if (consume(w,t)) return true;
#endif
  int id=t->GetTrackID();
  if (w.hostOnly.count(id)) return false;
  auto it=w.entering.find(id);
  if (it==w.entering.end()) {
    const int placed=w.placement(t->GetTouchable());
    if (placed<0) return false;
    auto start=particle(t,*t->GetTouchable(),false,placed);
#ifdef G5_PHOTON_LINK
    bool apply=false;
    int slot=linkPhoton(*t,w.stats.event,start,apply);
    if (slot>=0) {
      if (!w.stats.proposals) w.stats.firstSlot=slot;
      ++w.stats.proposals;
      if (apply) ++w.stats.applied;
    }
#endif
    w.pending.push_back({t,start});
    ++w.stats.roots;
  } else {
    auto& start=it->second;
    t->SetTouchableHandle(w.touch[start.placement]);
    t->SetNextTouchableHandle(t->GetTouchableHandle());
    w.pending.push_back({t,start});
    w.entering.erase(it);
  }
  t->SetStep(nullptr);
#ifdef G5_RECOVER
  if (w.pending.input.back().id.event!=w.stats.key) fail("recover event mismatch");
  if (!w.stats.staged && !w.stage.early) {
    auto slot=w.pending.tryStart();
    if (slot)
      w.stage.early=std::make_unique<stageout::Request>(w.native,setting("G5_NATIVE_ROOT"),
          setting("G5_ATOMIC"),w.pending.seal(std::move(slot)));
  }
#elif defined(G5_STAGEOUT)
  // Only the values in snapshot cross threads. Later push_back calls can
  // relocate pending and Geant4 remains the sole owner of every track.
  if (!w.stats.staged && w.stage.prefetch && w.pending.size()==std::size_t(w.stage.threshold)) {
    if (w.stage.early) fail("duplicate stageout prefix");
    w.stage.early=w.submit(0,w.pending.size());
  }
#endif
  return true;
}

bool suspend(G4Track* t) {
  if (!worker || !worker->ready() || !em(*t) || t->GetTrackStatus()!=fAlive) return false;
  auto& w=*worker;
  if (w.hostOnly.count(t->GetTrackID())) return false;
  const int placed=w.placement(t->GetNextTouchable());
  if (placed<0) return false;
  // A late track still alive in the host manager can be completing
  // a protected tracker hit. Re-stacking it here invokes the birth cut.
  double excess=t->GetGlobalTime()-25.5*CLHEP::ns;
  if (excess>0 && excess*excess*CLHEP::c_squared>t->GetPosition().mag2()) {
    w.hostOnly.insert(t->GetTrackID());
    ++w.stats.protectedLate;
    return false;
  }
  auto start=particle(t,*t->GetNextTouchable(),true,placed);
  if (!w.entering.emplace(t->GetTrackID(),start).second) fail("double entry");
  if (start.nextRandomBlock) ++w.stats.returnVisits;
  else ++w.stats.roots;
  t->SetTouchableHandle(t->GetNextTouchableHandle());
  t->SetTrackStatus(fSuspend);
  return true;
}

namespace {
struct Frame {
  Outcome outcome;
  Contribution hit;
  Score score;
#ifdef G5_GRAPH
  Vec pre;
  int before;
  double last;
#ifdef G5_INDEX
  Worker::HistoryStart childKey[2];
#else
  std::uint64_t childKey[2];
#endif
#endif
};
struct TrackTape {
  Pending input;
  std::vector<Frame> frames;
  int zeroCount{};
  bool fallback{};
};

int code(int pdg,const Outcome& out) {
  if (out.transfer==Transfer::nuclear) return 4121;
  if (pdg==22) return out.process;
  switch(out.process) {
    case -3: return 1091;
    case -2: return 2010;
    case 1: return 2003;
    case 2: return 2005;
    case 4: return 2001;
    case 5: return 7401;
    case -4:
      for (int i=0;i<4;++i) if (out.next.depth[i]==-1.)
        return i==0 ? 2002 : i==1 ? 2003 : i==2 ? 2005 : 4121;
      return 2002;
    default: return 2002;
  }
}

// Retain the full physical crossing in the tape. Count an internal photon
// crossing as walked only inside the stack where the CPU enables its walk.
bool walked(const Worker& w,const Particle& p,const Outcome& r) {
  if (p.id.pdg!=22 || r.process!=1091 || r.next.placement<0 || r.late || r.path<=1.e-8) return false;
  const Node& a=w.nodes[p.placement];
  const Node& b=w.nodes[r.next.placement];
  if (a.children || b.children || a.parent<0 || b.parent<0) return false;
  int stave=w.nodes[a.parent].parent;
  if (stave<0 || stave!=w.nodes[b.parent].parent) return false;
  int region=w.nodes[stave].region;
  if (region!=0 && region!=1) return false;
  auto d=a.local.direction(p.direction);
  if (std::abs(region==0 ? d.z : d.y)<0.001) return false;
  for (const auto* v:{&a,&b}) {
    auto x=v->local.point(r.next.position);
    for (int k=0;k<v->solid.outer;++k) {
      const auto& face=w.faces[v->solid.first+k];
      if (std::abs(region==0 ? face.normal.z : face.normal.y)>0.999999) continue;
      if (face.bound-dot(face.normal,x)<=1.e-6) return false;
    }
  }
  return true;
}

void nuclear(Worker& w,G4Track& track,G4Step& step,G4TrackVector& children,G4VProcess* process) {
  auto* hadronic=dynamic_cast<G4HadronicProcess*>(process);
  if (!hadronic) fail("nuclear process resolution");
  ++w.stats.nuclear;
  hadronic->StartTracking(&track);
  hadronic->GetCrossSectionDataStore()->ComputeCrossSection(track.GetDynamicParticle(),track.GetMaterial());
  auto* change=hadronic->PostStepDoIt(track,step);
  change->UpdateStepForPostStep(&step);
  step.UpdateTrack();
  track.SetTrackStatus(change->GetTrackStatus());
  for (int i=0;i<change->GetNumberOfSecondaries();++i) {
    auto* child=change->GetSecondary(i);
    child->SetParentID(track.GetTrackID());
    child->SetCreatorProcess(hadronic->GetCreatorProcess());
    children.push_back(child);
  }
  change->Clear();
  hadronic->EndTracking();
}

#ifdef G5_STREAM_PLAY
// The next packet overwrites the scratch outcome. Retain only what
// dispatch needs from the preceding step, leaving physics caches in place.
struct PlaybackState {
  Identity id;
  Vec position,direction;
  double timeNs;
  int placement;
  std::uint64_t step,nextRandomBlock;
  bool atRest;
  PlaybackState(const Particle& p)
    : id(p.id),position(p.position),direction(p.direction),timeNs(p.timeNs),
      placement(p.placement),step(p.step),nextRandomBlock(p.nextRandomBlock),atRest(p.atRest) {}
};
#endif

// Read one checked step at a time. The final read can consume a hand-back
// marker without producing a step, including on a zero-step history.
template<bool Streaming=false,class Reader>
void dispatch(Worker& w,const ReplayInput& input,const bool& fallback,Reader&& read) {
  const auto* row=read();
  auto* t=input.track;
  auto* emgr=manager();
  auto* sm=emgr->GetTrackingManager()->GetSteppingManager();
  auto* ta=emgr->GetUserTrackingAction();
  auto* action=sm->GetUserAction();
#ifdef G5_REUSE_STEP
  G4Step& step=w.playback;
  auto* children=w.playbackChildren;
  if (!children->empty()) fail("uncleared secondary vector");
#else
  G4Step step;
  G4TrackVector* children=step.NewSecondaryVector();
#endif
#ifdef G5_STREAM_PLAY
  PlaybackState state=input.start;
#else
  auto state=input.start;
#endif
  t->SetStep(&step);
  step.InitializeStep(t);
  if (ta) ta->PreUserTrackingAction(t);
  bool advanced=false;
  while (row) {
    const auto& frame=*row;
    const auto& result=frame.outcome;
    const auto& to=result.next;
    if (advanced) step.CopyPostToPreStepPoint();
#ifdef G5_GRAPH
    if (state.id.pdg==22 && to.step>state.step+1) {
      for (auto j=state.step+1;j<to.step;++j) t->IncrementCurrentStepNumber();
      double dt=(result.path-frame.last)/(CLHEP::c_light*CLHEP::ns/CLHEP::mm);
      t->SetGlobalTime(t->GetGlobalTime()+dt);
      t->SetLocalTime(t->GetLocalTime()+dt);
      t->AddTrackLength(result.path-frame.last);
      t->SetPosition(g4(frame.pre));
      state.position=frame.pre;
      state.timeNs+=dt;
      step.GetPreStepPoint()->SetGlobalTime(state.timeNs);
      step.GetPreStepPoint()->SetLocalTime(t->GetLocalTime());
      step.GetPreStepPoint()->SetPosition(t->GetPosition());
    }
    state.placement=frame.before;
#endif
#ifdef G5_TOUCH_FAST
    if (t->GetTouchable()!=w.touch.at(state.placement)())
#endif
    t->SetTouchableHandle(w.touch.at(state.placement));
    auto* pre=step.GetPreStepPoint();
    auto* post=step.GetPostStepPoint();
#ifdef G5_TOUCH_FAST
    if (pre->GetTouchable()!=t->GetTouchable())
#endif
    pre->SetTouchableHandle(t->GetTouchableHandle());
#ifdef G5_RELOCATE
    auto* currentVolume=topVolume(t->GetTouchable());
    if (w.verifyRelocate && (currentVolume!=t->GetVolume() || currentVolume!=pre->GetPhysicalVolume()))
      fail("pre-step volume mismatch");
    auto* lv=currentVolume->GetLogicalVolume();
#else
    auto* lv=t->GetVolume()->GetLogicalVolume();
#endif
    pre->SetMaterial(lv->GetMaterial());
    pre->SetMaterialCutsCouple(lv->GetMaterialCutsCouple());
    pre->SetSensitiveDetector(lv->GetSensitiveDetector());
    int id=code(state.id.pdg,result);
#ifdef G5_STREAM_PLAY
    if constexpr (Streaming) w.stats.countStep(state.id.pdg,id,result.draws);
#endif
    auto* by=w.process(t->GetDefinition(),id);
    post->SetProcessDefinedStep(by);
    post->SetStepStatus(state.atRest ? fAtRestDoItProc : to.boundary ? fGeomBoundary :
                        (result.process==-2 || result.process==-1) ? fAlongStepDoItProc : fPostStepDoItProc);
    post->SetPosition(g4(to.position));
    post->SetMomentumDirection(g4(to.direction));
    post->SetKineticEnergy(to.kineticMeV);
    post->SetPolarization(g4(to.polarization));
    double dt=to.timeNs-state.timeNs;
    post->SetGlobalTime(to.timeNs);
    post->SetLocalTime(t->GetLocalTime()+dt);
    post->SetProperTime(t->GetProperTime()+dt*t->GetDefinition()->GetPDGMass()/t->GetTotalEnergy());
#ifdef G5_RELOCATE
    auto* destination=currentVolume;
#endif
    if (to.placement>=0) {
#ifdef G5_TOUCH_FAST
      if (post->GetTouchable()!=w.touch.at(to.placement)())
#endif
      post->SetTouchableHandle(w.touch.at(to.placement));
#ifdef G5_RELOCATE
      // Compare actual handle targets, never just the logical volume or
      // the copy number. Both step points retain their usual handles.
      if (post->GetTouchable()==t->GetTouchable()) ++w.stats.sharedVolume;
      else destination=topVolume(post->GetTouchable());
#endif
    }
    else {
      auto direction=g4(state.direction);
      // Keep the full direction-sensitive search and a fresh history.
      auto* located=w.locator.LocateGlobalPointAndSetup(post->GetPosition(),&direction,false,false);
      if (!located) fail("calorimeter exit outside world");
#ifdef G5_RELOCATE
      destination=located;
      ++w.stats.located;
#endif
      post->SetTouchableHandle(w.locator.CreateTouchableHistoryHandle());
    }
#ifdef G5_RELOCATE
    if (w.verifyRelocate && destination!=post->GetPhysicalVolume()) fail("post-step volume mismatch");
    auto* nextVolume=destination==currentVolume ? lv : destination->GetLogicalVolume();
#else
    auto* nextVolume=post->GetPhysicalVolume()->GetLogicalVolume();
#endif
    post->SetMaterial(nextVolume->GetMaterial());
    post->SetMaterialCutsCouple(nextVolume->GetMaterialCutsCouple());
    post->SetSensitiveDetector(nextVolume->GetSensitiveDetector());
#ifdef G5_GRAPH
    step.SetStepLength(frame.last);
#else
    step.SetStepLength(result.path);
#endif
    step.SetTotalEnergyDeposit(result.deposit);
    step.SetNonIonizingEnergyDeposit(0.);
    t->IncrementCurrentStepNumber();
    step.UpdateTrack();
    t->AddTrackLength(step.GetStepLength());
    t->SetTrackStatus(result.terminated ? fStopAndKill : to.atRest ? fStopButAlive : fAlive);
    for (int j=0;j<result.count;++j) {
#ifdef G5_CLOSED_SHADOW
      if (w.shadowTrack && (t!=w.shadowTrack || t->GetPosition()!=g4(to.position) ||
          t->GetGlobalTime()!=to.timeNs || t->GetWeight()!=w.shadowWeight ||
          t->GetTouchable()!=w.touch.at(frame.before)())) fail("different closed birth inputs");
#endif
      w.add(*children,*t,result.children[j],t->GetTouchableHandle());
#ifdef G5_GRAPH
      if (!result.late && em(*children->back())) {
#ifdef G5_STACK_RECEIPT
        if (frame.childKey[j].head==-2) {
          w.completed.push_back(children->back());
          continue;
        }
#endif
        if (!w.child.emplace(children->back(),frame.childKey[j]).second)
          fail("recycled unresolved child");
      }
#endif
    }
    if (result.transfer==Transfer::vacancy) {
      ++w.stats.vacancies;
      Return request{to,result.transfer,result.atom,result.shell,result.vacancyEnergy};
      auto products=relaxOnHost(request,*lv->GetMaterialCutsCouple());
      step.AddTotalEnergyDeposit(products.depositMeV);
      double sum=products.depositMeV;
      for (auto& child:products.daughters) {
        sum+=child.energy;
        w.add(*children,*t,child,t->GetTouchableHandle());
      }
      if (std::abs(sum-result.vacancyEnergy)>1.e-10) fail("atomic energy balance");
    }
    if (result.transfer==Transfer::nuclear) nuclear(w,*t,step,*children,by);
    w.stats.deposit+=step.GetTotalEnergyDeposit();
    if (lv->GetSensitiveDetector() && step.GetTotalEnergyDeposit()>0) {
      ++w.stats.scored;
      if (w.score) {
        // Include the residual of an atomic relaxation in this step.
        Contribution hit{};
        Score status;
#ifdef G5_SCORE_ONCE
        // The stream already evaluated the same endpoint, clock, placement
        // and particle. The pre-point and deposit can change in dispatch.
        if (Streaming && frame.before==state.placement &&
            !std::memcmp(&state.position,&frame.pre,sizeof(Vec)) &&
            !std::memcmp(&state.id,&to.id,sizeof(Identity)) &&
            result.deposit==step.GetTotalEnergyDeposit()) {
          status=frame.score;
          if (status==Score::recorded) hit=frame.hit;
          ++w.stats.reusedScores;
        } else
#endif
        status=score(w.nodes.at(state.placement),
                     {state.id,to.step,state.position,to.position,to.timeNs,step.GetTotalEnergyDeposit()},hit);
        if (status==Score::invalid) fail("cell index");
        if (result.deposit==step.GetTotalEnergyDeposit() &&
            (status!=frame.score || (status==Score::recorded && frame.hit.cell!=hit.cell)))
          fail("host and device scoring disagree");
        if (status==Score::recorded) {
#ifdef G5_READBACK
          // A host nuclear interaction can make an additional deposit.
          // Otherwise retain the exact device record with the host ID.
          if (step.GetTotalEnergyDeposit()==result.deposit) hit=frame.hit;
#endif
#ifdef G5_PACKET_SCORE
          // Recorded photon steps carry their device pre-point. At one
          // crossing the host may have the original point instead of the
          // reverse translation of the final point. Keep the DD4hep hit
          // unchanged. Match the readback convention for the auxiliary
          // midpoint only after checking every other stored field.
          if (result.deposit==step.GetTotalEnergyDeposit()) {
            if (std::memcmp(&hit,&frame.hit,offsetof(Contribution,midpoint)))
              fail("different score fields before midpoint");
            if (std::memcmp(&hit.midpoint,&frame.hit.midpoint,sizeof(Vec))) {
              if (state.id.pdg!=22 || std::memcmp(&state.position,&frame.pre,sizeof(Vec))==0)
                fail("unexpected pre-point difference");
              ++w.stats.differentMidpoints;
              hit.midpoint=frame.hit.midpoint;
            }
          }
#endif
          w.stats.contributions.push_back(hit);
          ++w.stats.recorded;
        }
#ifdef G5_HIT_ROUTE
        // Only a fully unchanged EM score can supply a lookup hint.
        // Atomic, nuclear, past-window and altered steps keep DDG4's
        // lookup. The SD and user callbacks always see the real step.
        bool same=Streaming && status==Score::recorded && frame.score==Score::recorded &&
                  result.transfer==Transfer::none && result.deposit==step.GetTotalEnergyDeposit() &&
                  !std::memcmp(&state.position,&frame.pre,sizeof(Vec)) &&
                  frame.hit.cell==hit.cell && pre->GetTouchable()==w.touch.at(frame.before)() &&
                  pre->GetPosition()==g4(state.position) && post->GetPosition()==g4(to.position);
        w.route.deliver(lv->GetSensitiveDetector(),step,w.nodes.at(state.placement),hit,w.stats,same);
#else
        lv->GetSensitiveDetector()->Hit(&step);
#endif
      }
    }
    if (!result.walked && action) action->UserSteppingAction(&step);
#if defined(G5_STACK_TRACE) && defined(G5_AUDIT)
    if ((to.atRest || state.atRest) && to.timeNs-g4(to.position).mag()/(CLHEP::c_light*CLHEP::ns/CLHEP::mm)>25.5) {
      bool before=to.atRest && !state.atRest && !result.late && !result.count &&
                  t->GetTrackStatus()==fStopButAlive;
      bool after=state.atRest && !to.atRest && result.late && result.terminated &&
                 result.count==2 && result.children[0].pdg==22 && result.children[1].pdg==22 &&
                 t->GetTrackStatus()==fStopAndKill;
      if (state.id.pdg!=-11 || to.kineticMeV!=0 || !(before || after)) fail("late at-rest status");
      if (after && !w.restPhotons.emplace(t->GetTrackID(),2).second)
        fail("duplicate late annihilation");
      std::printf("G5_REST_WINDOW key=%u track=%d step=%llu before=%d photons=%d energy=%.17g\n",
                  w.stats.key,t->GetTrackID(),(unsigned long long)to.step,int(before),result.count,
                  after ? result.children[0].energy+result.children[1].energy : result.deposit);
    }
#endif
    if (result.late) {
      ++w.stats.late;
      w.stats.lateEnergy+=to.kineticMeV;
    }
    state=to;
    advanced=true;
    row=read();
    if (t->GetTrackStatus()==fStopAndKill && row)
      fail("device advanced past track end");
  }
  const auto status=t->GetTrackStatus();
  bool resume=status==fAlive || status==fStopButAlive || status==fSuspend;
  if (fallback) {
    ++w.stats.fallback;
    w.hostOnly.insert(t->GetTrackID());
  }
  if (resume) {
    w.randomBlock[t->GetTrackID()]=state.nextRandomBlock;
    t->SetTrackStatus(fSuspend);
    if (advanced) t->SetTouchableHandle(t->GetNextTouchableHandle());
    if (state.placement==outside) ++w.stats.exits;
    else if (fallback) ++w.stats.returned;
    else ++w.stats.resumed;
  } else ++w.stats.ends;
  if (ta) ta->PostUserTrackingAction(t);
  t->SetStep(nullptr);
  w.stats.secondary+=long(children->size());
  if (resume) emgr->GetStackManager()->PushOneTrack(t);
  else delete t;
  emgr->StackTracks(children);
#ifdef G5_STACK_RECEIPT
  if (w.consumed!=w.completed.size()) fail("lost or reordered completion at stacking");
  w.completed.clear();
  w.consumed=0;
#endif
#ifdef G5_REUSE_STEP
  children->clear();
  step.SetTrack(nullptr);
#endif
}

void dispatch(Worker& w,TrackTape& tape) {
  std::size_t i=0;
  dispatch(w,tape.input,tape.fallback,[&]() -> const Frame* {
    return i<tape.frames.size() ? &tape.frames[i++] : nullptr;
  });
}

#ifdef G5_GRAPH
#include "../native/receive.inc"
#endif
void transport(Worker& w,std::size_t first,std::size_t count) {
  std::vector<TrackTape> tape(count);
  std::vector<Particle> active;
  std::vector<int> slot;
  for (std::size_t i=0;i<count;++i) {
    tape[i].input=w.pending[first+i];
    active.push_back(tape[i].input.start);
    slot.push_back(int(i));
  }
  std::vector<Outcome> results(count);
  std::vector<Contribution> hits(w.score ? count : 0);
  std::vector<Score> scores(count);
  std::vector<double> error(count);
  std::vector<int> draws(count);
  while (!active.empty()) {
    int n=int(active.size());
    w.stats.occupancy.push_back(n);
    TransferStats perf{};
    if (w.api->run(n,active.data(),results.data(),w.score ? hits.data() : nullptr,
                   scores.data(),error.data(),&perf)) fail(w.api->error());
    if (w.replay) {
      auto save=Clock::now();
      w.replay->record(w.stats.event,n,active.data(),results.data(),hits.data(),scores.data(),error.data());
      w.stats.captureMs+=elapsed(save);
      if (n<1024) w.stats.smallKernel+=perf.kernelMs;
    }
    w.stats.kernel+=perf.kernelMs;
    w.stats.exchange+=perf.roundTripMs;
    w.stats.sent+=perf.inputBytes;
    w.stats.received+=perf.outputBytes;
    w.stats.peakBytes=std::max(w.stats.peakBytes,perf.peakBytes);
    ++w.stats.calls;
    if (n<1024) w.stats.tail+=perf.roundTripMs;
    w.stats.peak=std::max(w.stats.peak,long(n));
    int live=0;
    for (int i=0;i<n;++i) {
      int track=slot[i];
      auto& r=results[i];
      auto& history=tape[track];
      const auto& from=active[i];
      auto reason=r.transfer;
      if (reason==Transfer::invalid || reason==Transfer::locate)
        fail("invalid device outcome for "+std::to_string(from.id.track));
      if (reason==Transfer::ambiguous || reason==Transfer::muonPair) {
        history.fallback=true;
        continue;
      }
      if (r.next.id.track!=from.id.track || r.next.step!=from.step+1) fail("device track identity");
      if (r.geometric==0) ++history.zeroCount;
      else history.zeroCount=0;
      if (history.zeroCount>=4) {
        history.fallback=true;
        continue;
      }
      r.walked=walked(w,from,r);
      draws[track]+=r.draws;
      if (r.walked) ++w.stats.planes;
      else {
        if (from.id.pdg==22) ++w.stats.photons;
        else ++w.stats.charged;
        ++w.stats.processes[code(from.id.pdg,r)];
        ++w.stats.draws[{from.id.pdg,draws[track]}];
        draws[track]=0;
      }
      w.stats.maxResidual=std::max(w.stats.maxResidual,std::abs(error[i]));
      w.stats.sumResidual+=error[i];
      w.stats.borrowed+=r.restFromMatter;
      w.stats.restToMatter+=r.restToMatter;
      if (r.restFromMatter || r.restToMatter) ++w.stats.nonzeroRest;
      if (r.dropped>0) {
        ++w.stats.dropped;
        w.stats.dropEnergy+=r.dropped;
      }
      history.frames.push_back({r,w.score ? hits[i] : Contribution{},scores[i]});
      if (reason==Transfer::none && !r.terminated && !r.late) {
        active[live]=r.next;
        slot[live++]=track;
      }
    }
    active.resize(live);
    slot.resize(live);
  }
  auto dispatchStart=Clock::now();
  for (auto& t:tape) dispatch(w,t);
  w.stats.dispatchMs+=elapsed(dispatchStart);
}
}

void drain() {
  if (!worker || worker->pending.empty()) return;
  auto& w=*worker;
  auto begin=Clock::now();
#ifdef G5_GRAPH
  nativeDrain(w);
#else
  for (std::size_t first=0;first<w.pending.size();first+=capacity)
    transport(w,first,std::min(std::size_t(capacity),w.pending.size()-first));

#endif
  w.pending.clear();
  w.stats.drainMs+=elapsed(begin);
}
void finish() {
  if (!worker) return;
  if (!worker->pending.empty() || !worker->entering.empty()) fail("unfinished event");
  worker->complete();
#ifdef G5_STACK_INDEX
  if (worker->stats.event>=0) worker->child.finish(worker->stats.key);
#endif
#ifdef G5_SHARED_SETUP
  const auto finishStart=Clock::now();
  saveSummary(worker->stats,worker->saved,true);
  const double drainMs=elapsed(finishStart);
#else
  worker->stats.save();
#endif
  if (worker->replay) worker->replay->measure(*worker->api);
  delete worker;
  worker=nullptr;
#ifdef G5_SHARED_SETUP
  std::printf("G5_SETUP_END mode=%s writers=%d drain_ms=%.6f release_ms=%.6f\n",
              setup::label(),setup::writers(),drainMs,elapsed(finishStart)-drainMs);
#endif
}
}

#ifdef G5_STACK_TRACE
namespace shower {
void stackRejected(const G4Track* t,const char* reason,double range,double safety) {
  if (!worker) return;
  auto& w=*worker;
#ifdef G5_AUDIT
  auto pending=w.restPhotons.find(t->GetParentID());
  if (pending!=w.restPhotons.end()) {
    if (std::strcmp(reason,"late") || t->GetDefinition()->GetPDGEncoding()!=22)
      fail("unexpected annihilation disposition");
    std::printf("G5_REST_STACK key=%u parent=%d track=%d energy=%.17g\n",w.stats.key,
                t->GetParentID(),t->GetTrackID(),t->GetKineticEnergy());
    if (!--pending->second) w.restPhotons.erase(pending);
  }
#endif
  auto entry=w.child.find(const_cast<G4Track*>(t));
  if (entry==w.child.end()) return;
  auto a=entry->second;
  auto pos=t->GetPosition();
  auto dir=t->GetMomentumDirection();
  Geometry g{w.nodes.data(),w.faces.data(),6,5.e-10};
  Vec x{pos.x(),pos.y(),pos.z()},d{dir.x(),dir.y(),dir.z()};
  auto gap=g.intersect(a.born,x,d);
  int place=w.placement(t->GetTouchable());
  int count=0,hits=0,children=0;
  const auto& batch=w.records(a).batch;
#ifdef G5_DELTA
  odd::delta::Cursor cursor;
  for (int i=a.head;i>=0;) {
    const auto& r=cursor.get(batch,i);
    ++count;
    hits=-1;
    children+=r.count;
    i=r.next;
  }
#else
  for (int i=a.head;i>=0;i=batch.steps[i].next) {
    ++count;
#ifdef G5_READBACK
    hits+=batch.steps[i].hit>=0;
#else
    hits=-1;  // This packet layout has no score indices.
#endif
#ifdef G5_PASSIVE
    if (batch.steps[i].count<0) { ++count; continue; }
#endif
    children+=batch.steps[i].count;
  }
#endif
  std::fprintf(stderr,"G5_STACK_REJECT reason=%s event=%d track=%d parent=%d pdg=%d energy=%.17g "
               "time=%.17g pos=%.17g,%.17g,%.17g dir=%.17g,%.17g,%.17g placed=%d birth=%d couple=%d "
               "range=%.17g safety=%.17g exported=%.17g head=%d steps=%d hits=%d children=%d\n",
               reason,w.stats.event,t->GetTrackID(),t->GetParentID(),t->GetDefinition()->GetPDGEncoding(),
               t->GetKineticEnergy(),t->GetGlobalTime(),pos.x(),pos.y(),pos.z(),dir.x(),dir.y(),dir.z(),place,
               a.born,w.deviceCouple.at(a.born),range,safety,gap.clearance,a.head,count,hits,children);
  std::fflush(stderr);
  fail("host rejected unresolved device child");
}
}
#endif
