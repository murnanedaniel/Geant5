// A completed Summary owns only host values and containers. Never send
// a track, a hit collection, or a reference into a worker to this queue.
// Each producer keeps at most one outstanding save.
class SummaryOutput {
  using Task=std::packaged_task<void()>;
  std::deque<Task> jobs;
  std::vector<std::thread> threads;
  std::mutex mutex;
  std::condition_variable ready;
  bool stop=false;

  void run() {
    for (;;) {
      Task task;
      {
        std::unique_lock<std::mutex> guard(mutex);
        ready.wait(guard,[&] { return stop || !jobs.empty(); });
        if (jobs.empty()) return;
        task=std::move(jobs.front());
        jobs.pop_front();
      }
      task(); // The originating worker observes errors via its future.
    }
  }

  void shutdown() {
    {
      std::lock_guard<std::mutex> guard(mutex);
      stop=true;
    }
    ready.notify_all();
    for (auto& t:threads) t.join();
  }

public:
  explicit SummaryOutput(int writers) {
    try {
      threads.reserve(writers);
      for (int i=0;i<writers;++i) threads.emplace_back([this] { run(); });
    } catch (...) {
      shutdown();
      throw;
    }
  }
  ~SummaryOutput() { shutdown(); }

  std::future<void> submit(Summary&& summary) {
    auto queued=Clock::now();
    Task task([saved=std::move(summary),queued]() mutable {
      // Drop large vectors when writing ends, even if the producer is
      // still tracking and has not consumed its future.
      Summary local=std::move(saved);
      const auto start=Clock::now();
      local.save();
      std::printf("G5_SETUP_SAVED key=%u records=%zu queue_ms=%.6f work_ms=%.6f\n",
                  local.key,local.contributions.size(),
                  std::chrono::duration<double,std::milli>(start-queued).count(),elapsed(start));
    });
    auto result=task.get_future();
    {
      std::lock_guard<std::mutex> guard(mutex);
      if (stop) fail("closed summary output");
      jobs.push_back(std::move(task));
    }
    ready.notify_one();
    return result;
  }
};

void saveSummary(Summary& summary,std::future<void>& saved,bool final) {
  int writers=setup::writers();
  if (!writers) {
    summary.save();
    return;
  }
  if (saved.valid()) saved.get();
  if (summary.event<0) return;
  static SummaryOutput output(writers);
  saved=output.submit(std::move(summary));
  if (final) saved.get();
}
