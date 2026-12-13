// Use only for already transported, independently certified, hitless
// subtrees. The original birth and Geant4 stack interfaces remain active.
#if !defined(G5_BRANCH_TAGS) || defined(G5_CLOSED_SHADOW)
#error "Linear replay requires checked device tags"
#endif
void linearClosed(Worker& w,const ReplayInput& source,Worker::HistoryStart first) {
  auto* t=source.track;
  const auto& b=w.batch;
  const int species=source.start.id.pdg;
  auto& children=w.branchChildren;
  if (!children.empty()) fail("overlapping closed births");
  auto prior=source.start.step;
  // The compact replay reader does not update the depth array. Preserve
  // its initial contents for the vetoed interaction histogram.
  Outcome process{};
  process.next.depth[0]=source.start.depth[0];
  process.next.depth[1]=source.start.depth[1];
  process.next.depth[2]=source.start.depth[2];
  process.next.depth[3]=source.start.depth[3];
  for (int i=first.head;;++i) {
    if (i<0 || i>=b.count || --w.remaining<0) fail("linear packet budget");
    const auto& r=b.steps[i];
    if (r.key!=first.key || r.step<=prior || r.transfer!=Transfer::none || r.late ||
        !(r.time<=25.5*CLHEP::ns) || r.before<0 || r.after<0 ||
        r.before>=int(w.nodes.size()) || r.after>=int(w.nodes.size()) ||
        (r.stopped ? r.next!=-1 : r.next!=i+1) || !(r.deposit>=0.) ||
        (r.deposit>0 && (w.nodes[r.before].readout.collection>=0 ||
         w.touch.at(r.before)->GetVolume()->GetLogicalVolume()->GetSensitiveDetector())) ||
        r.count<0 || r.count>2 || (r.count && (r.offset<0 || r.offset>b.created-r.count)))
      fail("invalid linear closure");
    ++w.stats.closedPackets;
    if (species==22) {
      ++w.stats.photons;
      w.stats.planes+=r.step-prior-1;
    } else ++w.stats.charged;
    prior=r.step;
    process.process=r.process;
    const int id=code(species,process);
    w.stats.countStep(species,id,r.draws);
    w.process(t->GetDefinition(),id);
    w.stats.deposit+=r.deposit;
    if (r.count) {
      t->SetGlobalTime(r.time);
      t->SetPosition(g4(r.end));
      for (int j=r.offset;j<r.offset+r.count;++j) {
        const auto& birth=b.births[j];
        int head=b.heads[b.roots+j];
        if (head!=-2 && (head<0 || head>=b.count || (b.steps[head].branch>>31) ||
                        (b.steps[head].branch&0x7fffffffu)!=unsigned(first.head+1)))
          fail("observable child in a closed branch");
        w.add(children,*t,birth.child,w.touch.at(r.before));
        Worker::HistoryStart history{birth.key,head,r.before};
        if (!w.child.emplace(children.back(),history).second) fail("duplicate linear child");
      }
    }
    if (r.stopped) break;
  }
  ++w.stats.ends;
  w.stats.secondary+=long(children.size());
  w.stats.closedBirths+=long(children.size());
  t->SetStep(nullptr);
  delete t;
  manager()->StackTracks(&children);
  children.clear();
}
