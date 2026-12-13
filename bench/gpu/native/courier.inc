// Included inside AsyncService. A waiting caller owns its request, inputs
// and reply until its personal condition variable signals completion.
struct Submission {
  const Particle* source;
  int count;
  Response* reply;
  AsyncRecords* output;
  Clock::time_point arrival;
  std::condition_variable ready;
  std::exception_ptr error;
  bool done=false;
};
std::deque<Submission*> pending;
std::vector<std::thread> handlers;
bool closing=false;
int dispatch=0;
void serve() {
  // The GPU, stream and slot are owned by this process. Each handler
  // joins its CUDA context once, then reuses it for unrelated events.
  const auto status=cudaSetDevice(0);
  for (;;) {
    std::unique_lock<std::mutex> guard(lock);
    available.wait(guard,[&] {
      return closing || (!pending.empty() && (failed || (!idle.empty() && !free.empty())));
    });
    if (closing && pending.empty()) return;
    auto it=pending.begin();
    if (dispatch==2 && !failed && !closing) {
      // Prefer the shortest request, unless the oldest has waited 2 ms.
      if (ms(pending.front()->arrival)<2.)
        for (auto i=it+1;i!=pending.end();++i)
          if ((*i)->count<(*it)->count) it=i;
    }
    Submission& item=**it;
    pending.erase(it);
    try {
      check(status);
      require(!failed && !closing,"stopped delivery handler");
      auto* lane=idle.back();
      idle.pop_back();
      auto* bank=free.back();
      free.pop_back();
      guard.unlock();
      AsyncHeader header;
      execute(item.source,item.count,nullptr,0,*item.reply,*item.output,
              lane,bank,item.arrival,header);
      guard.lock();
    } catch (...) {
      if (!guard.owns_lock()) guard.lock();
      failed=true;
      item.error=std::current_exception();
      available.notify_all();
    }
    // Signal before unlocking. Only then may the caller destroy item.
    item.done=true;
    item.ready.notify_one();
  }
}
void startHandlers() {
  if (const auto* s=std::getenv("G5_COURIER_MODE")) {
    require(std::string(s)=="1" || std::string(s)=="2","invalid delivery policy");
    dispatch=s[0]-'0';
    for (std::size_t n=0;n<free.size();++n) handlers.emplace_back([this]{serve();});
  }
  std::printf("G5_COURIER mode=%d handlers=%zu\n",dispatch,handlers.size());
}
~AsyncService() {
  {
    std::lock_guard<std::mutex> guard(lock);
    closing=true;
  }
  available.notify_all();
  for (auto& t:handlers) t.join();
}
void submit(const Particle* p,int n,Response& r,AsyncRecords& owner,Clock::time_point arrival) {
  Submission item{p,n,&r,&owner,arrival};
  std::unique_lock<std::mutex> guard(lock);
  require(!closing && !failed,"unavailable delivery service");
  pending.push_back(&item);
  available.notify_one();
  item.ready.wait(guard,[&]{return item.done;});
  if (item.error) std::rethrow_exception(item.error);
  owner.verify(r);
  r.wall=ms(arrival);
}
