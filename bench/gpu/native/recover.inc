// One speculative prefix at most per event. Submit the suffix directly
// from the original reader. If no probe succeeded, this is the whole
// unchanged service request, with no helper thread or input repacking.
void nativeDrain(Worker& w) {
  const auto flush=Clock::now();
  w.complete();
  auto& queue=w.pending;
  auto& stage=w.stage;
  const auto n=queue.size(),cut=queue.cut();
  const bool split=cut!=0;
  if (split!=bool(stage.early) || n!=cut+queue.input.size() || !n ||
      (split && (w.stats.staged || cut<std::size_t(stage.threshold) || queue.prior<0)))
    fail("inconsistent recover prefix");
  auto& prefix=stage.parts[0];
  auto& direct=stage.parts[split ? 1 : 0];
  if (split) {
    prefix.request=std::move(stage.early);
    w.stats.staged=true;
  }

  const auto start=Clock::now();
  if (cut<n) {
    recover::Claim foreground;
    if (w.native->run(queue.input.data(),int(n-cut),&direct.batch)) fail(w.native->error());
    w.stats.exchange+=direct.batch.wall;
  }
  const auto finish=Clock::now();
  double wait=0.,lead=0.,both=0.;
  if (split) {
    const auto early=prefix.request->receive();
    wait=elapsed(finish);
    w.stats.exchange+=wait;
    prefix.batch=early.response;
    const auto span=[](Clock::time_point a,Clock::time_point b) {
      return std::max(0.,std::chrono::duration<double,std::milli>(b-a).count());
    };
    lead=span(early.begin,std::min(early.end,flush));
    if (cut<n) both=span(std::max(early.begin,start),std::min(early.end,finish));
    playRange(w,prefix,0,cut);
  }
  if (cut<n) playRange(w,direct,cut,n);
  if (queue.size()!=n) fail("recover root count changed");
  std::printf("G5_RECOVER key=%u roots=%zu prefix=%zu packets_a=%d packets_b=%d "
              "threshold=%d delay=%d interval=%d limit=%d probes=%d soon=%d busy=%d prior=%d "
              "gather_ms=%.6f preflush_ms=%.6f both_ms=%.6f wait_ms=%.6f\n",
              w.stats.key,n,cut,split ? prefix.batch.count : 0,cut<n ? direct.batch.count : 0,
              stage.threshold,queue.delay,queue.interval,queue.limit,queue.probes,queue.soon,
              queue.busy,queue.prior,queue.gather,lead,both,wait);
}
