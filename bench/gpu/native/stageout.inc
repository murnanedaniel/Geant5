// Included from receive.inc with G5_STAGEOUT. All operations here,
// including dispatch and stacking, run on the original Geant4 worker.
void playRange(Worker& w,stageout::Part& part,std::size_t first,std::size_t last) {
  const auto& b=part.batch;
  if (b.roots!=int(last-first) || b.count<b.roots || b.compact.saved!=b.count ||
      b.created<0 || b.tracks!=b.created+b.roots || b.compact.tracks<0 ||
      b.compact.tracks>b.created || !b.steps || !b.heads || (b.created && !b.births) ||
      b.sent!=b.roots*sizeof(Particle) ||
      b.received!=b.count*sizeof(odd::Packet)+b.created*sizeof(odd::Birth)+b.tracks*sizeof(int))
    fail("stageout response range");
  part.remaining=b.count;
  part.empty=b.compact.tracks;
  w.stats.calls+=b.waves;
  w.stats.kernel+=b.kernel;
  w.stats.sent+=b.sent;
  w.stats.received+=b.received;
  w.stats.maxResidual=std::max(w.stats.maxResidual,b.maxError);
  w.stats.peak=std::max(w.stats.peak,long(b.peak));
  w.stats.charged+=b.compact.charged;
  w.stats.photons+=b.compact.photons;
  w.stats.planes+=b.compact.planes;
  w.stats.deposit+=b.compact.deposit;
  for (std::size_t i=first;i<last;++i) {
#ifdef G5_RECOVER
    const ReplayInput item{w.pending.tracks[i],w.pending.start(i)};
    play(w,item,{item.start.id.track,b.heads[i-first],-1,unsigned(&part==&w.stage.parts[1])});
#else
    const auto& item=w.pending[i];
    play(w,item,{item.start.id.track,b.heads[i-first],-1,&part});
#endif
  }
}

#ifdef G5_RECOVER
#include "recover.inc"
#else
void nativeDrain(Worker& w) {
  const auto flush=Clock::now();
  w.complete();
  auto& stage=w.stage;
  auto& prefix=stage.parts[0];
  auto& suffix=stage.parts[1];
  const auto n=w.pending.size();
  const auto threshold=std::size_t(stage.threshold);
  const bool staged=!w.stats.staged && threshold && n>=threshold;
  const auto cut=staged ? threshold : n;
  const bool early=bool(stage.early);
  if (early!=(staged && stage.prefetch)) fail("missing or stale stageout prefix");
  if (staged) w.stats.staged=true;

  stageout::Delivery a{},b{};
  double waitA=0.,waitB=0.;
  if (early) {
    prefix.request=std::move(stage.early);
    // The prefix may still be running. The service already limits the
    // number of simultaneous graphs. Queue the suffix before waiting.
    if (cut<n) suffix.request=w.submit(cut,n);
    auto wait=Clock::now();
    a=prefix.request->receive();
    waitA=elapsed(wait);
    prefix.batch=a.response;
  } else {
    // Original thread-local client for small, repeated and control calls.
    auto input=w.snapshot(0,cut);
    if (w.native->run(input.data(),int(input.size()),&prefix.batch)) fail(w.native->error());
    waitA=prefix.batch.wall;
    if (cut<n) suffix.request=w.submit(cut,n);
  }
  w.stats.exchange+=waitA;
  const auto playBegin=Clock::now();
  playRange(w,prefix,0,cut);
  const auto playEnd=Clock::now();
  if (cut<n) {
    auto wait=Clock::now();
    b=suffix.request->receive();
    waitB=elapsed(wait);
    w.stats.exchange+=waitB;
    suffix.batch=b.response;
    playRange(w,suffix,cut,n);
  }
  if (w.pending.size()!=n) fail("pending roots changed during playback");
  if (staged) {
    const auto span=[](Clock::time_point start,Clock::time_point end) {
      return std::max(0.,std::chrono::duration<double,std::milli>(end-start).count());
    };
    // Intersections of CPU wall intervals. The service interval includes
    // its own admission wait, even when no CUDA work is executing yet.
    const auto lead=early ? span(a.begin,std::min(a.end,flush)) : 0.;
    const auto overlap=cut<n ? span(std::max(playBegin,b.begin),std::min(playEnd,b.end)) : 0.;
    std::printf("G5_STAGEOUT key=%u early=%d prefix=%zu suffix=%zu packets_a=%d packets_b=%d "
                "service_a_ms=%.6f service_b_ms=%.6f wait_a_ms=%.6f wait_b_ms=%.6f "
                "preflush_ms=%.6f play_a_ms=%.6f overlap_ms=%.6f\n",
                w.stats.key,int(early),cut,n-cut,prefix.batch.count,suffix.batch.count,
                prefix.batch.wall,suffix.batch.wall,waitA,waitB,lead,span(playBegin,playEnd),overlap);
  }
}
#endif
