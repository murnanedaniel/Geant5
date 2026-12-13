// The device pointer arrays and CUDA streams belong to one process.
// Host responses must outlive the lease, through consumption by DD4hep.
#if !defined(G5_INDEX) || defined(G5_AUDIT) || defined(G5_READBACK)
#error "The lease must transfer ownership of every host response array"
#endif
struct Pool {
#ifdef G5_BIG_STREAM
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
      for (auto& runner:slot) runner.open(base,active);
      for (int i=0;i<int(slot.size());++i) idle.push_back(i);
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
struct Client {
  std::vector<Packet> steps;
  std::vector<Birth> births;
  std::vector<int> heads;
  void exchange(Service& worker) {
    steps.swap(worker.steps);
    births.swap(worker.births);
    heads.swap(worker.heads);
  }
  void run(const Particle* p,int n,Response& r) {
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
    r.wall=ms(arrival);
  }
};
thread_local Client client;
