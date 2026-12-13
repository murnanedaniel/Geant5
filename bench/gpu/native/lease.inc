// The device pointer arrays and CUDA streams belong to one process.
// Host responses must outlive the lease, through consumption by DD4hep.
#if !defined(G5_INDEX)
#error "The lease must transfer ownership of every host response array"
#endif
#ifdef G5_ASYNC_SERVICE
#include "async.inc"
#endif
struct Pool {
#ifdef G5_ASYNC_SERVICE
  AsyncService async;
#endif
#ifdef G5_MULTI_SERVICE
  std::array<Service,serviceCapacity> slot;
#elif defined(G5_TEAM)
  std::array<Service,1> slot;
#elif defined(G5_BIG_STREAM)
  std::array<Service,2> slot;
#else
  std::array<Service,4> slot;
#endif
  std::mutex lock;
  std::condition_variable available;
  std::once_flag once;
  std::deque<int> idle;
  std::string root,activation;
  void open(const char* base,const char* active) {
    check(cudaSetDevice(0));
    std::call_once(once,[&]{
      root=base;
      activation=active;
#ifdef G5_MULTI_SERVICE
      const int count=activeGraphs();
#else
      const int count=int(slot.size());
#endif
      for (int i=0;i<count;++i) slot[i].open(base,active);
#ifdef G5_ASYNC_SERVICE
      async.open(slot);
#endif
      for (int i=0;i<count;++i) idle.push_back(i);
    });
    require(root==base && activation==active,"different physics in one device pool");
  }
  int borrow() {
    std::unique_lock<std::mutex> guard(lock);
    available.wait(guard,[this]{ return !idle.empty(); });
    int result=idle.front();
    idle.pop_front();
    return result;
  }
  void giveBack(int id) {
    {
      std::lock_guard<std::mutex> guard(lock);
      idle.push_back(id);
    }
    available.notify_one();
  }
};
Pool pool;
#ifdef G5_DUAL
#include "dual.inc"
#else
struct Client {
#ifdef G5_ASYNC_SERVICE
  AsyncRecords response;
#endif
  std::vector<Packet> steps;
  std::vector<Birth> births;
  std::vector<int> heads;
#ifdef G5_AUDIT
  std::vector<int> population;
#endif
#ifdef G5_READBACK
  std::vector<Contribution> scored;
#endif
  void exchange(Service& worker) {
#ifdef G5_AUDIT
    population.swap(worker.population);
#endif
#ifdef G5_READBACK
    scored.swap(worker.scored);
#endif
    steps.swap(worker.steps);
    births.swap(worker.births);
    heads.swap(worker.heads);
  }
  void run(const Particle* p,int n,Response& r) {
#ifdef G5_ASYNC_SERVICE
    if (pool.async.enabled) {
      pool.async.run(p,n,r,response);
      return;
    }
#endif
    auto arrival=Clock::now();
    int id=pool.borrow();
    auto& worker=pool.slot[id];
    exchange(worker);
    try {
      worker.run(p,n,r);
    } catch (...) {
      exchange(worker);
      pool.giveBack(id);
      throw;
    }
    exchange(worker);
    pool.giveBack(id);
    require(r.steps==steps.data() && r.births==births.data() && r.heads==heads.data(),"lost worker ownership");
#ifdef G5_AUDIT
    require(r.population==population.data(),"lost occupancy records");
#endif
#ifdef G5_READBACK
    require(r.scored==scored.data(),"lost contributions");
#endif
    r.wall=ms(arrival);
  }
};
thread_local Client client;
#endif
