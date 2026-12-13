#ifdef G5_CLOSED
#include "closed.inc"
#ifdef G5_LINEAR
#include "linear.inc"
#endif
#endif
// Included in the private Geant5 tracking manager bridge. Replay only
// data already returned by the graph. Geant4 assigns each new track ID.
#ifdef G5_INDEX
void play(Worker& w,const ReplayInput& source,Worker::HistoryStart first) {
  auto key=first.key;
  auto& owner=w.records(first);
  auto& batch=owner.batch;
#else
void play(Worker& w,const Pending& source,std::uint64_t key) {
  auto& batch=w.batch;
#endif
#ifdef G5_FAST_HOST
  // The tracking manager stacks daughters after dispatch, without
  // recursively playing them. Guard that assumption explicitly.
  static thread_local bool inUse=false;
  if (inUse) fail("recursive playback");
  inUse=true;
#endif
#ifdef G5_STREAM_PLAY
  bool fallback=false;
  Frame f{};
  f.outcome.next=source.start;
#else
#ifdef G5_FAST_HOST
  static thread_local TrackTape tape;
  tape.frames.clear();
  tape.fallback=false;
  tape.zeroCount=0;
#else
  TrackTape tape{};
#endif
  tape.input=source;
  bool& fallback=tape.fallback;
  auto current=source.start;
#endif
#ifdef G5_INDEX
  if (first.head<0) fail("missing device history");
  int index=first.head;
#ifdef G5_DELTA
#ifndef G5_STREAM_PLAY
#error "Journal playback requires the streaming reader"
#endif
  odd::delta::Cursor cursor;
#endif
#ifdef G5_PASSIVE
  bool second=false;
#endif
#ifdef G5_STREAM_PLAY
  auto read=[&]() -> const Frame* {
    if (index<0) return nullptr;
    const auto& current=f.outcome.next;
#elif defined(G5_PASSIVE)
  for (;index>=0;) {
#else
  for (;index>=0;index=batch.steps[index].next) {
#endif
    if (index>=batch.count || --owner.remaining<0) fail("device packet index");
#ifdef G5_DELTA
    const auto& r=cursor.get(batch,index);
    int next=r.next;
#else
    int next=batch.steps[index].next;
#endif
    if (next!=-1 && (next<=index || next>=batch.count)) fail("device packet order");
#else
  auto found=w.head.find(key);
  if (found==w.head.end()) fail("missing device history");
  int index=found->second;
  w.head.erase(found);
  for (;index>=0;index=w.nextRecord[index]) {
    int next=w.nextRecord[index];
#endif
#ifdef G5_PASSIVE
    const auto& packet=batch.steps[index];
    odd::Packet decoded;
    if (packet.count<0) {
      if (index==first.head || packet.count<-(1<<24) || current.atRest ||
          (current.id.pdg!=11 && current.id.pdg!=-11) ||
          current.placement!=packet.before || packet.before<0 ||
          w.nodes.at(packet.before).readout.collection>=0 ||
          w.touch.at(packet.before)->GetVolume()->GetLogicalVolume()->GetSensitiveDetector())
        fail("invalid passive pair");
      odd::passive::decode(packet,second,current.position,current.step,current.nextRandomBlock,decoded);
      if (!second) {
        ++w.stats.passivePairs;
        next=index; // Read this slot again for the second callback.
      }
      second=!second;
    }
    const auto& r=packet.count<0 ? decoded : packet;
#elif !defined(G5_DELTA)
    const auto& r=batch.steps[index];
#endif
    if (r.key!=key) fail("device lineage");
#ifdef G5_DUAL
    if (r.event!=w.stats.key) fail("cross-event callback");
#endif
    if (r.transfer==Transfer::ambiguous) {
      if (next>=0) fail("step after hand-back");
      fallback=true;
      if (r.step==current.step) {
#ifdef G5_STREAM_PLAY
        return nullptr;
#else
        break;
#endif
      }
      if (current.id.pdg!=22 || r.process!=1091 || !r.boundary || r.after<0 || r.count || r.deposit)
        fail("invalid partial photon flight");
      ++w.stats.interrupted;
    }
    if (r.step<=current.step || r.before<0 || r.count<0 || r.count>2)
      fail("step order track "+std::to_string(key)+" from "+std::to_string(current.step)+
           " to "+std::to_string(r.step)+" before "+std::to_string(r.before)+
           " after "+std::to_string(r.after)+" n "+std::to_string(r.count));
    const auto previous=current.step;
#ifndef G5_STREAM_PLAY
    Frame f{};
    f.outcome.next=current;
#endif
    f.pre=r.pre; f.before=r.before; f.last=r.last;
    auto& step=f.outcome;
    auto& to=step.next;
    to.position=r.end; to.direction=r.dir; to.kineticMeV=r.energy;
    to.timeNs=r.time; to.step=r.step; to.nextRandomBlock=r.counter;
    to.placement=r.after; to.atRest=r.atRest; to.boundary=r.boundary;
    step.count=r.count;
    if (r.count && (r.offset<0 || batch.created<r.count || r.offset>batch.created-r.count))
      fail("daughter offset");
    for (int j=0;j<r.count;++j) {
      const auto& child=batch.births[r.offset+j];
      step.children[j]=child.child;
#ifdef G5_INDEX
#ifdef G5_DUAL
      f.childKey[j]={child.key,batch.birthHeads[r.offset+j],r.before};
#else
      f.childKey[j]={child.key,batch.heads[batch.roots+r.offset+j],r.before};
#ifdef G5_RECOVER
      f.childKey[j].slot=first.slot;
#elif defined(G5_STAGEOUT)
      f.childKey[j].owner=&owner;
#endif
#endif
#else
      f.childKey[j]=child.key;
#endif
    }
    step.process=r.process; step.draws=r.draws;
    step.transfer=r.transfer; step.path=r.path; step.geometric=r.last;
    step.terminated=r.stopped; step.late=r.late; step.vacancyEnergy=r.binding;
    step.atom=r.atom; step.shell=r.shell; step.deposit=r.deposit;
    auto status=score(w.nodes.at(r.before),{to.id,to.step,r.pre,r.end,r.time,r.deposit},f.hit);
    f.score=status;
#ifdef G5_HIT_ROUTE
    if (status==Score::recorded) {
      const auto& readout=w.nodes.at(r.before).readout;
      auto proposed=readout.volume | (std::uint64_t(r.grid)<<32);
      if (proposed!=f.hit.cell) fail("GPU grid and worker score disagree");
      if (--w.routePending<0) fail("extra cell packet");
      ++w.stats.routeInput;
      f.hit.cell=proposed;
    }
#endif
#ifdef G5_READBACK
    if ((r.hit>=0)!=(status==Score::recorded)) fail("device score selection");
    if (r.hit>=0) {
      if (r.hit>=batch.hits || w.read[r.hit]++) fail("device score index");
      const auto& h=batch.scored[r.hit];
      if (h.particle.event!=to.id.event || h.particle.track!=r.key || h.particle.pdg!=to.id.pdg ||
          h.step!=r.step || h.cell!=f.hit.cell || h.collection!=f.hit.collection ||
          h.timeNs!=f.hit.timeNs || h.depositGeV!=f.hit.depositGeV ||
          std::memcmp(h.center,f.hit.center,sizeof(h.center))) fail("device score record");
      f.hit=h;
      f.hit.particle=to.id;
      --w.unread;
      ++w.stats.matchedHits;
    }
#endif
    if (to.id.pdg==22) {
      ++w.stats.photons;
      w.stats.planes+=to.step-previous-1;
    } else ++w.stats.charged;
#ifdef G5_STREAM_PLAY
    index=next;
    return &f;
  };
#ifdef G5_CLOSED
  if (takeClosed(w,source,first)) {
#ifdef G5_CLOSED_SHADOW
    if (w.shadowTrack) fail("recursive closed check");
    w.shadowTrack=source.track;
    w.shadowWeight=source.track->GetWeight();
    const auto packets=owner.remaining;
    const auto births=w.stats.secondary;
    const auto hits=w.stats.scored;
    const auto ended=w.stats.ends;
    dispatch<true>(w,source,fallback,read);
    if (fallback || w.shadowTrack || hits!=w.stats.scored || w.stats.ends!=ended+1)
      fail("missing or observable closed callback");
    w.stats.closedPackets+=packets-owner.remaining;
    w.stats.closedBirths+=w.stats.secondary-births;
#else
#ifdef G5_LINEAR
    linearClosed(w,source,first);
#else
    playClosed(w,source,fallback,read);
#endif
#endif
  } else
#endif
  {
    dispatch<true>(w,source,fallback,read);
  }
#else
    ++w.stats.processes[code(current.id.pdg,step)];
    ++w.stats.draws[{to.id.pdg,r.draws}];
    tape.frames.push_back(f);
    current=to;
#ifdef G5_PASSIVE
    index=next;
#endif
  }
  dispatch(w,tape);
#endif
#ifdef G5_FAST_HOST
  inUse=false;
#endif
}

#ifdef G5_EMPTY
bool consumeEmpty(Worker& w,G4Track* t,int& budget) {
  if (t->GetUserInformation() || t->GetParentID()<=0 || t->GetKineticEnergy()>=100.*CLHEP::MeV)
    fail("invalid omitted callback");
  ++w.stats.roots;
  ++w.stats.ends;
  ++w.stats.omitted;
  if (--budget<0) fail("duplicate omitted callback");
  t->SetStep(nullptr);
  delete t;
  return true;
}
#endif

bool consume(Worker& w,G4Track* t) {
  auto found=w.child.find(t);
  if (found==w.child.end()) return false;
  auto key=found->second;
  w.child.erase(found);
#ifdef G5_INDEX
  auto& owner=w.records(key);
  const auto& batch=owner.batch;
#endif
#ifdef G5_EMPTY
  if (key.head==-2) return consumeEmpty(w,t,owner.empty);
#endif
#ifdef G5_BIRTH_TRACE
  const int initial=w.placement(t->GetTouchable());
  if (initial!=key.born) {
    auto x=t->GetPosition(),u=t->GetMomentumDirection();
    Geometry g{w.nodes.data(),w.faces.data(),6,0.5*G4GeometryTolerance::GetInstance()->GetSurfaceTolerance()};
    Vec position{x.x(),x.y(),x.z()},direction{u.x(),u.y(),u.z()};
    auto bounds=g.intersect(key.born,position,direction);
#ifdef G5_DELTA
    odd::delta::Cursor traceCursor;
    const auto& first=traceCursor.get(batch,key.head);
#else
    auto& first=batch.steps[key.head];
#endif
    std::fprintf(stderr,"G5_BIRTH event=%d track=%d parent=%d pdg=%d energy=%.17g "
                 "pos=%.17g,%.17g,%.17g dir=%.17g,%.17g,%.17g born=%d initial=%d locate=%d "
                 "room=%.17g exit=%.17g packet=%d process=%d transfer=%d before=%d after=%d "
                 "length=%.17g volume=%s\n",
                 w.stats.event,t->GetTrackID(),t->GetParentID(),t->GetDefinition()->GetPDGEncoding(),
                 t->GetKineticEnergy(),x.x(),x.y(),x.z(),u.x(),u.y(),u.z(),key.born,initial,
                 g.locate(position,direction),bounds.clearance,bounds.far,key.head,first.process,int(first.transfer),
                 first.before,first.after,first.path,t->GetVolume() ? t->GetVolume()->GetName().c_str() : "none");
    std::fflush(stderr);
  }
#endif
#ifdef G5_INDEX
  // Geant4 can start an outward-going daughter in the world even
  // though the device has a zero crossing from the parent's slice.
  // In that case there is no material step to play back.
#ifdef G5_STACK_INDEX
  // The saved parent handle can only replace a path query if the
  // current object is that very same, already checked immutable handle.
  const bool same=key.born>=0 && key.born<int(w.touch.size()) &&
                  t->GetTouchable() && t->GetTouchable()==w.touch[key.born]();
  const int placed=same ? key.born : w.placement(t->GetTouchable());
#ifdef G5_STACK_INDEX_SHADOW
  if (placed!=w.placement(t->GetTouchable())) fail("changed child placement");
#endif
#else
  const int placed=w.placement(t->GetTouchable());
#endif
  if (placed<0) {
    if (key.head<0 || key.head>=batch.count) fail("missing outward history");
#ifdef G5_DELTA
    odd::delta::Cursor exitCursor;
    const auto& r=exitCursor.get(batch,key.head);
#else
    const auto& r=batch.steps[key.head];
#endif
#ifdef G5_DUAL
    if (r.event!=w.stats.key) fail("cross-event exit");
#endif
    auto x=t->GetPosition();
    auto u=t->GetMomentumDirection();
    if (t->GetDefinition()->GetPDGEncoding()!=22 || r.key!=key.key || r.next!=-1 ||
        r.process!=1091 || r.transfer!=Transfer::leave || !r.boundary ||
        r.after!=outside || r.before!=key.born || r.path!=0. || r.last!=0. ||
        r.deposit!=0. || r.count || r.stopped || r.late || r.step!=1 ||
        r.end.x!=x.x() || r.end.y!=x.y() || r.end.z!=x.z() ||
        r.dir.x!=u.x() || r.dir.y!=u.y() || r.dir.z!=u.z() ||
        r.time!=t->GetGlobalTime() || r.energy!=t->GetKineticEnergy())
      fail("inconsistent outward history");
    if (--owner.remaining<0) fail("duplicate outward history");
    ++w.stats.roots;
    ++w.stats.exits;
    ++w.stats.outsideAtBirth;
    w.randomBlock[t->GetTrackID()]=r.counter;
    return false;
  }
#else
  constexpr int placed=outside;
#endif
  auto start=particle(t,*t->GetTouchable(),false,placed);
  ++w.stats.roots;
  auto time=Clock::now();
  play(w,{t,start},key);
  w.stats.drainMs+=elapsed(time);
  return true;
}

#ifdef G5_STAGEOUT
#include "stageout.inc"
#else
void nativeDrain(Worker& w) {
  w.complete();
  std::vector<Particle> input;
#ifdef G5_STREAM_PLAY
  input.reserve(w.pending.size());
#endif
  for (auto& item:w.pending) input.push_back(item.start);
#ifdef G5_PHOTON_LINK
  for (const auto& root:input) {
    if (root.id.pdg==22 && !root.step && !root.boundary && root.depth[0]>=0.) {
      if (!root.id.parent || root.atRest || root.nextRandomBlock || !std::isfinite(root.depth[0]))
        fail("unexpected fresh photon depth");
      ++w.stats.sentDepth;
    }
  }
#endif
  auto& b=w.batch;
  if (w.native->run(input.data(),int(input.size()),&b)) fail(w.native->error());
#ifdef G5_AUDIT
  w.stats.dropped+=b.dropped;
  w.stats.dropEnergy+=b.removed;
  w.stats.borrowed+=b.borrowed;
  w.stats.restToMatter+=b.restToMatter;
  w.stats.sumResidual+=std::abs(b.residual);
  w.stats.peakBytes=std::max(w.stats.peakBytes,b.memory);
  w.stats.occupancy.insert(w.stats.occupancy.end(),b.population,b.population+b.waves);
#endif
  w.stats.calls+=b.waves; w.stats.kernel+=b.kernel; w.stats.exchange+=b.wall;
  w.stats.sent+=b.sent; w.stats.received+=b.received;
  w.stats.maxResidual=std::max(w.stats.maxResidual,b.maxError);
  w.stats.peak=std::max(w.stats.peak,long(b.peak));
#ifdef G5_INDEX
  if (b.roots!=int(w.pending.size())) fail("missing graph root");
#ifdef G5_DUAL
  w.remaining=b.compact.saved;
#else
  w.remaining=b.count;
#ifdef G5_HIT_ROUTE
  if (w.routePending || b.hits<0 || b.hits>b.count) fail("unsettled cell stream");
  w.routePending=b.hits;
#endif
#ifdef G5_CLOSED
  if (b.count<0 || b.created<0 || b.tracks!=b.roots+b.created) fail("invalid closed bank");
#if !defined(G5_BRANCH_TAGS) || defined(G5_CLOSED_SHADOW)
  w.tree.assign(b.count,unknownTree);
#endif
#endif
#endif
#ifdef G5_PASSIVE
  // The reduction counts missing slots, including the existing empty
  // histories. Charge one extra callback for each decoded pair.
  int pairs=b.compact.omitted-b.compact.charged-b.compact.photons;
  if (pairs<0 || pairs>w.remaining) fail("passive pair count");
  w.remaining+=pairs;
#endif
#ifdef G5_READBACK
  w.read.assign(b.hits,0);
  w.unread=b.hits;
#endif
#ifdef G5_EMPTY
  w.empty=b.compact.tracks;
  w.stats.charged+=b.compact.charged;
  w.stats.photons+=b.compact.photons;
  w.stats.planes+=b.compact.planes;
  w.stats.deposit+=b.compact.deposit;
#endif
  for (int i=0;i<b.roots;++i) {
    auto& item=w.pending[i];
    play(w,item,{item.start.id.track,b.heads[i]});
  }
#else
  w.nextRecord.resize(b.count);
  w.head.reserve(b.tracks);
  for (int i=b.count;i-->0;) {
    auto key=b.steps[i].key;
    auto entry=w.head.emplace(key,i);
    w.nextRecord[i]=entry.second ? -1 : entry.first->second;
    entry.first->second=i;
  }
  for (auto& item:w.pending) play(w,item,item.start.id.track);
#endif
}
#endif
