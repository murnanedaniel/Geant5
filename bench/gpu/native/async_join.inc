// Part of the dual client. The asynchronous service is selected once
// per process, so its queue always uses the asynchronous service lock.
void runAsync(Request& me,Clock::time_point arrival) {
  auto& service=pool.async;
  // Release the previous response before admission. A slower reader can
  // still own that slice, including after the other worker has exited.
  records=std::make_shared<Storage>();

  std::unique_lock<std::mutex> guard(service.lock);
  waiting.push_back(&me);
  service.available.wait(guard,[&]{
    // An assigned partner is off the queue. Even on a different lane's
    // failure it must keep its input and Request alive until publication.
    return me.done || (!waiting.empty() && waiting.front()==&me &&
           (service.failed || (!service.idle.empty() && !service.free.empty())));
  });
  if (!me.done) {
    waiting.pop_front();
    if (service.failed) {
      guard.unlock();
      service.wake();
      throw std::runtime_error("previous async service failure");
    }
    auto* lane=service.idle.back();
    service.idle.pop_back();
    auto* bank=service.free.back();
    service.free.pop_back();

    // Never hold resources to await a partner. Preserve the synchronous
    // dual service's root limit and all device capacity checks.
    Request* other=nullptr;
    if (std::getenv("G5_JOIN_LIVE")) {
      for (auto it=waiting.begin();it!=waiting.end();++it) {
        auto* next=*it;
        if (next->start->id.event!=me.start->id.event && me.count+next->count<=65536) {
          other=next;
          waiting.erase(it);
          break;
        }
      }
    }
    guard.unlock();
    service.wake();
    try {
      AsyncHeader result;
      Response combined{};
      service.execute(me.start,me.count,other ? other->start : nullptr,other ? other->count : 0,
                      combined,records->downloaded,lane,bank,arrival,result);
      me.publish(combined,result.portions[0],0,records);
      if (other) other->publish(combined,result.portions[1],me.count,records);
      std::printf("G5_JOIN events=%d first=%u second=%u roots=%d packets=%d\n",
                  other ? 2 : 1,unsigned(me.start->id.event),
                  other ? unsigned(other->start->id.event) : 0,combined.roots,combined.count);
    } catch (...) {
      me.error=std::current_exception();
    }
    guard.lock();
    if (other) {
      other->error=me.error;
      other->done=true;
    }
    guard.unlock();
    service.wake();
  } else guard.unlock();

  if (me.error) std::rethrow_exception(me.error);
  records=std::move(me.records);
  const auto& r=*me.reply;
  const auto* data=records->downloaded.data;
  const auto* births=data+r.count*sizeof(Packet);
  const auto* heads=reinterpret_cast<const int*>(births+r.created*sizeof(Birth));
  require(r.steps==reinterpret_cast<const Packet*>(data) &&
          r.births==reinterpret_cast<const Birth*>(births) &&
          r.heads>=heads && r.heads+me.count<=r.birthHeads &&
          r.birthHeads+r.created==heads+r.tracks && r.roots==me.count,
          "lost joined async response");
}
