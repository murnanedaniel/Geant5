// Private to pathasync. Classify immutable, *finished* packet trees after
// transport. A mark is indexed by the first packet in this response only.
// Every accepted daughter still goes through the Geant4 stack and receives
// its usual ID. Unknown or deep branches use ordinary playback.
#if !defined(G5_STREAM_PLAY) || !defined(G5_EMPTY) || !defined(G5_FAST_LEAVES) || !defined(G5_INTERIOR)
#error "closed playback requires the streaming path reader"
#endif
#if defined(G5_AUDIT) || defined(G5_DUAL) || defined(G5_STAGEOUT) || defined(G5_PASSIVE) || defined(G5_DELTA) || defined(G5_STACK_RECEIPT)
#error "closed playback requires single-event compact packets and normal stacking"
#endif

enum : unsigned char { unknownTree, openTree, checkingTree, closedTree, spentTree };

bool closedHistory(Worker& w,std::uint64_t key,int head,int levels) {
  const auto& b=w.batch;
  if (head<0 || head>=b.count) fail("invalid subtree head");
  auto& mark=w.tree[head];
  if (mark==checkingTree || mark==spentTree) fail("reused subtree");
  if (mark!=unknownTree) return mark==closedTree;
  if (levels<=0) return false;
  mark=checkingTree;
  for (int k=head;;) {
    const auto& r=b.steps[k];
    if (r.key!=key || r.count<0 || r.count>2 ||
        (r.count && (r.offset<0 || r.offset>b.created-r.count)) ||
        (r.next!=-1 && (r.next<=k || r.next>=b.count))) fail("invalid subtree packet");
    // Time itself is a sufficient upper bound on retarded time. Keep
    // all requested interactions, exits and late steps on the old path.
    if (r.transfer!=Transfer::none || r.late || !(r.time<=25.5*CLHEP::ns) ||
        r.before<0 || r.after<0 || r.before>=int(w.nodes.size()) || r.after>=int(w.nodes.size()) ||
        !(r.deposit>=0.) || (r.deposit>0 && w.nodes[r.before].readout.collection>=0) ||
        r.stopped!=(r.next==-1)) break;
    bool quiet=true;
    for (int j=0;j<r.count;++j) {
      auto index=r.offset+j;
      const auto& birth=b.births[index];
      const auto& c=birth.child;
      const int next=b.heads[b.roots+index];
      if ((c.pdg!=11 && c.pdg!=-11 && c.pdg!=22) || !(c.energy>=0 && c.energy<100.) ||
          (next!=-2 && (next<0 || !closedHistory(w,birth.key,next,levels-1)))) {
        quiet=false;
        break;
      }
    }
    if (!quiet) break;
    if (r.next<0) {
      mark=closedTree;
      ++w.outstandingTrees;
      return true;
    }
    k=r.next;
  }
  mark=openTree;
  return false;
}

bool takeClosed(Worker& w,const ReplayInput& source,Worker::HistoryStart first) {
  auto* t=source.track;
  // Root histories include suspended particles and are never candidates.
  if (first.born<0) return false;
  if (first.head<0 || first.head>=w.batch.count) fail("missing tree entry");
  if (t->GetUserInformation() || t->GetParentID()<=0 || t->GetTrackID()<=0 ||
      t->GetCurrentStepNumber()!=0 || !(t->GetKineticEnergy()<100.*CLHEP::MeV) ||
      (t->GetTrackStatus()!=fAlive && t->GetTrackStatus()!=fStopButAlive)) {
#if defined(G5_BRANCH_TAGS)
    if (!(w.batch.steps[first.head].branch>>31)) fail("unexpected tagged track state");
#else
    if (w.tree[first.head]==closedTree) fail("unexpected state in closed branch");
#endif
    return false;
  }
#ifdef G5_BRANCH_TAGS
  const auto& packet=w.batch.steps[first.head];
  if (packet.key!=first.key || !(packet.branch&0x7fffffffu)) fail("unmarked branch");
  const bool accepted=(packet.branch>>31)==0;
#ifdef G5_CLOSED_SHADOW
  if (closedHistory(w,first.key,first.head,512)!=accepted) fail("different branch closure");
#endif
  if (!accepted) return false;
#else
  if (!closedHistory(w,first.key,first.head,8)) return false;
#endif
#if !defined(G5_BRANCH_TAGS) || defined(G5_CLOSED_SHADOW)
  w.tree[first.head]=spentTree;
  if (--w.outstandingTrees<0) fail("unbalanced closed histories");
#endif
  // Compare the complete selection order to the shadow reader per event.
  const auto ids=(std::uint64_t(t->GetTrackID())<<32)|unsigned(t->GetParentID());
  w.stats.branchOrder=(w.stats.branchOrder^ids)*0x9e3779b97f4a7c15ULL;
  ++w.stats.closed;
  return true;
}

#ifndef G5_CLOSED_SHADOW
template<class Reader>
void playClosed(Worker& w,const ReplayInput& source,const bool& fallback,Reader&& read) {
  auto* t=source.track;
  auto& children=w.branchChildren;
  if (!children.empty()) fail("uncleared branch daughters");
  bool stopped=false;
  while (const auto* frame=read()) {
    const auto& out=frame->outcome;
    if (stopped || out.late || out.transfer!=Transfer::none || frame->score!=Score::none ||
        (out.deposit>0 && w.touch.at(frame->before)->GetVolume()->GetLogicalVolume()->GetSensitiveDetector()))
      fail("nonempty response in closed branch");
    stopped=out.terminated;
    ++w.stats.closedPackets;
    const int id=code(source.start.id.pdg,out);
    w.stats.countStep(source.start.id.pdg,id,out.draws);
    w.process(t->GetDefinition(),id);
    w.stats.deposit+=out.deposit;
    if (!out.count) continue;
    // Worker::add reads position, time, parent ID, definition and weight.
    // The birth touchable is the pre-step placement even at a crossing.
    t->SetGlobalTime(out.next.timeNs);
    t->SetPosition(g4(out.next.position));
    for (int j=0;j<out.count;++j) {
      w.add(children,*t,out.children[j],w.touch.at(frame->before));
      if (!w.child.emplace(children.back(),frame->childKey[j]).second)
        fail("unresolved branch daughter");
    }
  }
  if (!stopped || fallback) fail("unfinished closed history");
  ++w.stats.ends;
  w.stats.secondary+=long(children.size());
  w.stats.closedBirths+=long(children.size());
  t->SetStep(nullptr);
  delete t;
  manager()->StackTracks(&children);
  children.clear();
}
#endif
