// Counts the calls of the random engine of CLHEP, by symbol interposition on the image's CLHEP
// (its calls between functions go through the dynamic symbol table, and so does the vtable of the engine).
//   g++ -O2 -shared -fPIC -o libcount_engine.so count_engine.cpp -ldl     then G5_PRELOAD=.../libcount_engine.so:...
// g5_engine_draws() gives the numbers drawn so far on the calling thread.
// At exit it prints one line: the calls of HepRandom::getTheEngine, of MixMaxRng::flat through the virtual table, of
// MixMaxRng::flatArray, the numbers these arrays held, and the calls of RandGaussQ::transformQuick. The image's flatArray
// has flat() inlined, so its numbers are not among the flat calls: the numbers drawn are flat + in_arrays. The iterate
// count has only the calls from flat() for the same reason.
#include <atomic>
#include <cstdio>
#include <dlfcn.h>

namespace {
struct Count { std::atomic<unsigned long> n[6]{}; } total;
struct Local {
    unsigned long n[6]{};
    ~Local() { for (int i = 0; i < 6; ++i) total.n[i] += n[i]; }
};
thread_local Local here;
template <class F> F next(const char* name) {
    void* p = dlsym(RTLD_NEXT, name);
    if (!p) { std::fprintf(stderr, "G5_ENGINE no symbol %s\n", name); }
    return reinterpret_cast<F>(p);
}
struct Report {
    ~Report() {
        // the main thread's own counts are added by its thread_local destructor, which runs before this one
        std::printf("G5_ENGINE getTheEngine=%lu flat=%lu flatArray=%lu in_arrays=%lu iterate=%lu gaussq=%lu\n",
                    total.n[0].load(), total.n[1].load(), total.n[2].load(), total.n[3].load(), total.n[4].load(), total.n[5].load());
        std::fflush(stdout);
    }
} report;
}

extern "C" {
// Numbers drawn so far on the calling thread (flat calls plus the numbers of arrays). Found by G5StepRecord with dlsym.
unsigned long g5_engine_draws() { return here.n[1] + here.n[3]; }
void* _ZN5CLHEP9HepRandom12getTheEngineEv() {
    static auto f = next<void* (*)()>("_ZN5CLHEP9HepRandom12getTheEngineEv");
    ++here.n[0]; return f();
}
double _ZN5CLHEP9MixMaxRng4flatEv(void* self) {
    static auto f = next<double (*)(void*)>("_ZN5CLHEP9MixMaxRng4flatEv");
    ++here.n[1]; return f(self);
}
void _ZN5CLHEP9MixMaxRng9flatArrayEiPd(void* self, int n, double* v) {
    static auto f = next<void (*)(void*, int, double*)>("_ZN5CLHEP9MixMaxRng9flatArrayEiPd");
    ++here.n[2]; here.n[3] += n; f(self, n, v);
}
void _ZN5CLHEP9MixMaxRng7iterateEv(void* self) {
    static auto f = next<void (*)(void*)>("_ZN5CLHEP9MixMaxRng7iterateEv");
    ++here.n[4]; f(self);
}
double _ZN5CLHEP10RandGaussQ14transformQuickEd(double r) {
    static auto f = next<double (*)(double)>("_ZN5CLHEP10RandGaussQ14transformQuickEd");
    ++here.n[5]; return f(r);
}
}
