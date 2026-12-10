"""Timing-only additions for the factor-of-two estimate; applied after onload_patch.py. Not for production."""
import sys
r = sys.argv[1] + '/src/'


def edit(name, pairs):
    s = open(r + name).read()
    for a, b in pairs:
        assert s.count(a) == 1, (name, s.count(a), a[:80])
        s = s.replace(a, b)
    open(r + name, 'w').write(s)


edit('accel/SetupOptions.cc', [('''    if (so.track_order != TrackOrder::size_)
''', '''    if (char const* v = std::getenv("G5_CELER_ORDER"))
    {
        p.control.track_order = static_cast<TrackOrder>(std::atoi(v));
    }
    else if (so.track_order != TrackOrder::size_)
'''), ('''    p.diagnostics.timers.action = so.action_times;
''', '''    p.diagnostics.timers.action = so.action_times;
    p.diagnostics.action = std::getenv("G5_CELER_DIAG") != nullptr;
''')])
edit('celeritas/ext/detail/HitProcessor.cc', [('''    trace_counter("process-hits", out.size());
''', '''    trace_counter("process-hits", out.size());
    static bool const drop = std::getenv("G5_CELER_DROP") != nullptr;
    if (drop)
    {
        return;
    }
''')])
edit('accel/LocalTransporter.cc', [('''#include <csignal>
''', '''#include <array>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <ctime>
'''), ('''//! Trace the number of active, alive, dead, and queued tracks
class TrackCounters
''', '''//! Timing only: one row per step iteration, written at the end
struct IterTrace
{
    std::vector<std::array<double, 8>> rows;
    static bool on()
    {
        static bool const v = std::getenv("G5_CELER_TRACE") != nullptr;
        return v;
    }
    static double now(clockid_t c)
    {
        timespec t;
        clock_gettime(c, &t);
        return t.tv_sec + 1e-9 * t.tv_nsec;
    }
    void write(int tid)
    {
        if (!on() || rows.empty())
            return;
        std::string n = std::string(std::getenv("G5_CELER_TRACE")) + "."
                        + std::to_string(tid) + ".f64";
        if (std::FILE* f = std::fopen(n.c_str(), "wb"))
        {
            std::fwrite(rows.data(), sizeof(rows[0]), rows.size(), f);
            std::fclose(f);
        }
        rows.clear();
    }
};
thread_local IterTrace iter_trace;

//! Trace the number of active, alive, dead, and queued tracks
class TrackCounters
'''), ('''    if (hit_processor_)
    {
        // Process hits from the previous step while this one runs
''', '''    bool const tr = IterTrace::on();
    auto wall = [tr] { return tr ? IterTrace::now(CLOCK_MONOTONIC) : 0; };
    auto cpu = [tr] { return tr ? IterTrace::now(CLOCK_THREAD_CPUTIME_ID) : 0; };
    double const w0 = wall(), c0 = cpu();
    if (hit_processor_)
    {
        // Process hits from the previous step while this one runs
'''), ('''    auto result = step_->get();
    if (hit_processor_)
    {
''', '''    double const w1 = wall(), c1 = cpu();
    auto result = step_->get();
    double const w2 = wall(), c2 = cpu();
    if (tr)
    {
        // end time, hit wall, hit cpu, wait wall, wait cpu, active, alive, queued
        iter_trace.rows.push_back({w2,
                                   w1 - w0,
                                   c1 - c0,
                                   w2 - w1,
                                   c2 - c1,
                                   double(result.active),
                                   double(result.alive),
                                   double(result.queued)});
    }
    if (hit_processor_)
    {
'''), ('''    std::size_t num_optical_steps{0};
    {
        auto msg = CELER_LOG_LOCAL(info);
''', '''    iter_trace.write(get_geant_thread_id());
    std::size_t num_optical_steps{0};
    {
        auto msg = CELER_LOG_LOCAL(info);
''')])
