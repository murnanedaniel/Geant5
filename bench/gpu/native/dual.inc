// A caller keeps its response until the next flush. The two event
// readers share immutable arrays, never their Geant4 tracks or actions.
struct Storage {
#ifdef G5_ASYNC_SERVICE
  AsyncRecords downloaded;
#endif
  std::vector<Packet> steps;
  std::vector<Birth> births;
  std::vector<int> heads;
  void swap(Service& worker) {
    steps.swap(worker.steps);
    births.swap(worker.births);
    heads.swap(worker.heads);
  }
};
struct Request {
  const Particle* start;
  int count;
  Response* reply;
  std::shared_ptr<Storage> records;
  std::exception_ptr error;
  bool done=false;

  void publish(const Response& combined,const Reduction& portion,int first,
               const std::shared_ptr<Storage>& owner) {
    auto& r=*reply;
    r=combined;
    r.compact=portion;
    r.birthHeads=r.heads+r.roots;
    r.heads+=first;
    r.roots=count;
    // The two readers use global packet and birth indices, with
    // different root slices and event-local callback budgets.
    if (first) {
      r.sent=r.received=r.waves=0;
      r.kernel=r.wall=0.;
    }
    records=owner;
  }
};
std::deque<Request*> waiting;
struct Client {
  std::shared_ptr<Storage> records;
  std::vector<Particle> input;
  void execute(Service& worker,Request& a,Request* b) {
    input.assign(a.start,a.start+a.count);
    if (b) input.insert(input.end(),b->start,b->start+b->count);
    if (!records || records.use_count()!=1) records=std::make_shared<Storage>();
    Response combined{};
    records->swap(worker);
    try {
      worker.run(input.data(),int(input.size()),combined);
    } catch (...) {
      records->swap(worker);
      throw;
    }
    records->swap(worker);
    a.publish(combined,worker.portions[1],0,records);
    if (b) b->publish(combined,worker.portions[2],a.count,records);
    std::printf("G5_JOIN events=%d first=%u second=%u roots=%d packets=%d\n",
                b ? 2 : 1,unsigned(a.start->id.event),b ? unsigned(b->start->id.event) : 0,
                int(input.size()),combined.count);
  }
#ifdef G5_ASYNC_SERVICE
#include "async_join.inc"
#endif
  void run(const Particle* p,int n,Response& r) {
    auto arrival=Clock::now();
    require(n>0 && n<=slots,"invalid live input");
    for (int i=0;i<n;++i) require(p[i].id.event==p[0].id.event,"mixed event request");
    Request me{p,n,&r};
#ifdef G5_ASYNC_SERVICE
    if (pool.async.enabled) {
      require(p->id.event==unsigned(p->id.event),"event key overflow");
      runAsync(me,arrival);
      return;
    }
#endif
    std::unique_lock<std::mutex> guard(pool.lock);
    waiting.push_back(&me);
    pool.available.wait(guard,[&]{
      return me.done || (!pool.idle.empty() && !waiting.empty() && waiting.front()==&me);
    });
    if (!me.done) {
      int id=pool.idle.front();
      pool.idle.pop_front();
      waiting.pop_front();
      Request* other=nullptr;
      // Combine only calls already waiting. A small pair has the same
      // hard storage checks as a single call, with no truncation.
      if (std::getenv("G5_JOIN_LIVE") && !waiting.empty()) {
        auto* next=waiting.front();
        if (next->start->id.event!=p[0].id.event && n+next->count<=65536) {
          other=next;
          waiting.pop_front();
        }
      }
      guard.unlock();
      pool.available.notify_all();
      try { execute(pool.slot[id],me,other); }
      catch (...) { me.error=std::current_exception(); }
      guard.lock();
      if (other) {
        other->error=me.error;
        other->done=true;
      }
      pool.idle.push_back(id);
      pool.available.notify_all();
    }
    guard.unlock();
    if (me.error) std::rethrow_exception(me.error);
    records=std::move(me.records);
    require(records && r.steps==records->steps.data() && r.births==records->births.data() &&
            r.heads>=records->heads.data() && r.heads+n<=r.birthHeads &&
            r.birthHeads+r.created==records->heads.data()+records->heads.size(),"live batch ownership");
    r.wall=ms(arrival);
  }
};
thread_local Client client;
