// Optional Linux lookup adapter for the installed DDG4 ABI. No hit,
// particle, filter, history, collection or segmentation object is changed.
#include "hit_route.hh"
#include <cstdio>
#include <cstdlib>
#include <dlfcn.h>
#include <sys/stat.h>

class G4Step;
namespace dd4hep::sim { class Geant4Sensitive; }
using Action = dd4hep::sim::Geant4Sensitive;
using Method = long long (*)(Action*,const G4Step*);

#define G5_DDG4_CELL "_ZN6dd4hep3sim15Geant4Sensitive6cellIDEPK6G4Step"
extern "C" long long g5_cell_id(Action*,const G4Step*) asm(G5_DDG4_CELL);

namespace {
using odd::hitroute::Receipt;
thread_local Receipt current;
struct Receiver {
  Action* action;
  const void* detector;
};
thread_local Receiver receivers[4]{};

Method original() {
  // The Python plugin loader may have loaded DDG4 locally. Resolve
  // exactly the library named in the common run manifest.
  const char* path=std::getenv("G5_CELL_DDG4");
  void* lib=path ? dlopen(path,RTLD_NOW|RTLD_NOLOAD) : nullptr;
  auto* address=lib ? dlsym(lib,G5_DDG4_CELL) : nullptr;
  Dl_info info{};
  struct stat chosen{},loaded{};
  if (!address || reinterpret_cast<Method>(address)==&g5_cell_id ||
      !dladdr(address,&info) || !info.dli_fname || stat(path,&chosen) ||
      stat(info.dli_fname,&loaded) || chosen.st_dev!=loaded.st_dev ||
      chosen.st_ino!=loaded.st_ino) {
    std::fprintf(stderr,"cannot identify DDG4 cell lookup\n");
    std::abort();
  }
  return reinterpret_cast<Method>(address);
}
}

extern "C" Receipt* g5_cell_lease() { return &current; }

extern "C" long long g5_cell_id(Action* action,const G4Step* step) {
  static auto reference=original();
  auto& h=current;
  if (!step || h.step!=step || h.used || !h.detector || h.collection<0 || h.collection>=4)
    return reference(action,step);

  auto& known=receivers[h.collection];
  // Prime with a true lookup for each readout on this thread. An
  // unexpected additional action always retains ordinary processing.
  if (known.action && (known.action!=action || known.detector!=h.detector))
    return reference(action,step);
  h.used=true;
  if (!known.action || h.shadow) {
    auto id=reference(action,step);
    h.checked=true;
    h.different=std::uint64_t(id)!=h.cell;
    if (!h.different) known={action,h.detector};
    return id;
  }
  long long id;
  static_assert(sizeof(id)==sizeof(h.cell));
  __builtin_memcpy(&id,&h.cell,sizeof(id));
  return id;
}
