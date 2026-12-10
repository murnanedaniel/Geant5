// Engine changes of CLHEP::HepRandom, for stack/patches/clhep/engine-pointer-per-thread.patch. Prints one line per check
// and a digest of the numbers drawn; the output has to be the same on the image's CLHEP and on the patched one.
//   g++ -std=c++20 -O2 -pthread -I<clhep>/include -o test_engine_pointer test_engine_pointer.cpp -L<clhep>/lib -lCLHEP-2.4.7.2
#include <CLHEP/Random/JamesRandom.h>
#include <CLHEP/Random/MixMaxRng.h>
#include <CLHEP/Random/Random.h>
#include <cstdio>
#include <thread>
using namespace CLHEP;
static int bad = 0;
static void check(const char* what, bool ok) { std::printf("%s: %s\n", what, ok ? "ok" : "FAILED"); bad += !ok; }
static HepRandomEngine* seen = nullptr;
struct Probe : MixMaxRng { ~Probe() { seen = HepRandom::getTheEngine(); } };  // asks for the engine while it is destroyed
static double draw(int n) { double s = 0; for (int i = 0; i < n; ++i) s = s * 0.5 + HepRandom::getTheEngine()->flat(); return s; }
int main() {
    HepRandomEngine* first = HepRandom::getTheEngine();
    check("default engine is MixMax", first->name() == "MixMaxRng" && first == HepRandom::getTheEngine());
    first->setSeed(12345, 0); double a = draw(100);
    HepRandom::setTheSeed(12345); double b = draw(100);
    check("same seed, same numbers", a == b);
    double v[40]; HepRandom::setTheSeed(12345); HepRandom::getTheEngine()->flatArray(40, v);
    HepRandom::setTheSeed(12345); bool same = true; for (double x : v) same = same && x == HepRandom::getTheEngine()->flat();
    check("flatArray and flat give the same sequence", same);
    auto state = HepRandom::getTheEngine()->put(); double c = draw(50); HepRandom::getTheEngine()->get(state);
    check("state saved and restored", c == draw(50));
    HepJamesRandom james(77); HepRandom::setTheEngine(&james);
    check("setTheEngine", HepRandom::getTheEngine() == &james);
    double d = draw(100);
    MixMaxRng other(5); { HepRandom r(other); }
    check("engine by reference", HepRandom::getTheEngine() == &other);
    auto* probe = new Probe; { HepRandom r(probe); }
    check("engine by pointer", HepRandom::getTheEngine() == probe);
    auto* next = new MixMaxRng(9); { HepRandom r(next); }
    check("old engine destroyed, sees the new one", seen == next && HepRandom::getTheEngine() == next);
    auto* probe2 = new Probe; seen = nullptr; { HepRandom r(probe2); } HepRandom::setTheEngine(&james);
    check("the same through setTheEngine", seen == &james && HepRandom::getTheEngine() == &james);
    HepRandomEngine* t1 = nullptr; HepRandomEngine* t2 = nullptr; MixMaxRng mine(3);
    std::thread([&] { t1 = HepRandom::getTheEngine(); HepRandom::setTheEngine(&mine); t2 = HepRandom::getTheEngine(); }).join();
    check("threads have their own engine", t1 != &james && t2 == &mine && HepRandom::getTheEngine() == &james);
    std::printf("numbers %.17g %.17g %.17g\n", a, c, d);
    return bad != 0;
}
