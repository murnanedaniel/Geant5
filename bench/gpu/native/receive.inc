// Included in the private Geant5 tracking manager bridge. Replay only
// data already returned by the graph. Geant4 assigns each new track ID.
void play(Worker& w,Pending source,std::uint64_t key) {
  auto& batch=w.batch;
  TrackTape tape{};
  tape.input=source;
  auto current=source.start;
  auto found=w.head.find(key);
  if (found==w.head.end()) fail("missing device history");
  int index=found->second;
  w.head.erase(found);
  for (;index>=0;index=w.nextRecord[index]) {
    const auto& r=batch.steps[index];
    if (r.key!=key) fail("device lineage");
    if (r.transfer==Transfer::ambiguous) {
      if (w.nextRecord[index]>=0) fail("step after hand-back");
      tape.fallback=true;
      break;
    }
    if (r.step<=current.step || r.before<0 || r.count>2)
      fail("step order track "+std::to_string(key)+" from "+std::to_string(current.step)+
           " to "+std::to_string(r.step)+" before "+std::to_string(r.before)+
           " after "+std::to_string(r.after)+" n "+std::to_string(r.count));
    Frame f{};
    f.pre=r.pre; f.before=r.before; f.last=r.last;
    auto& step=f.outcome;
    auto& to=step.next;
    to=current;
    to.position=r.end; to.direction=r.dir; to.kineticMeV=r.energy;
    to.timeNs=r.time; to.step=r.step; to.nextRandomBlock=r.counter;
    to.placement=r.after; to.atRest=r.atRest; to.boundary=r.boundary;
    step.count=r.count;
    for (int j=0;j<r.count;++j) {
      if (r.offset+j>=batch.created) fail("daughter offset");
      const auto& child=batch.births[r.offset+j];
      step.children[j]=child.child;
      f.childKey[j]=child.key;
    }
    step.process=r.process; step.draws=r.draws;
    step.transfer=r.transfer; step.path=r.path; step.geometric=r.last;
    step.terminated=r.stopped; step.late=r.late; step.vacancyEnergy=r.binding;
    step.atom=r.atom; step.shell=r.shell; step.deposit=r.deposit;
    auto status=score(w.nodes.at(r.before),{to.id,to.step,r.pre,r.end,r.time,r.deposit},f.hit);
    f.score=status;
    if (to.id.pdg==22) {
      ++w.stats.photons;
      w.stats.planes+=to.step-current.step-1;
    } else ++w.stats.charged;
    ++w.stats.processes[code(current,step)];
    ++w.stats.draws[{to.id.pdg,r.draws}];
    tape.frames.push_back(f);
    current=to;
  }
  dispatch(w,tape);
}

bool consume(Worker& w,G4Track* t) {
  auto found=w.child.find(t);
  if (found==w.child.end()) return false;
  auto key=found->second;
  w.child.erase(found);
  auto start=particle(t,*t->GetTouchable(),false);
  ++w.stats.roots;
  auto time=Clock::now();
  play(w,{t,start},key);
  w.stats.drainMs+=elapsed(time);
  return true;
}

void nativeDrain(Worker& w) {
  if (!w.head.empty() || !w.child.empty()) fail("unclaimed device daughters");
  std::vector<Particle> input;
  for (auto& item:w.pending) input.push_back(item.start);
  auto& b=w.batch;
  if (w.native->run(input.data(),int(input.size()),&b)) fail(w.native->error());
  w.stats.calls+=b.waves; w.stats.kernel+=b.kernel; w.stats.exchange+=b.wall;
  w.stats.sent+=b.sent; w.stats.received+=b.received;
  w.stats.maxResidual=std::max(w.stats.maxResidual,b.maxError);
  w.stats.peak=std::max(w.stats.peak,long(b.peak));
  w.nextRecord.resize(b.count);
  w.head.reserve(b.tracks);
  for (int i=b.count;i-->0;) {
    auto key=b.steps[i].key;
    auto entry=w.head.emplace(key,i);
    w.nextRecord[i]=entry.second ? -1 : entry.first->second;
    entry.first->second=i;
  }
  for (auto& item:w.pending) play(w,item,item.start.id.track);
}
