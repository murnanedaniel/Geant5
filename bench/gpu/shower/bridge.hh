#pragma once
#include <vector>
#include "geometry.hh"
class G4Track;
class G4NavigationHistory;
namespace shower {
void registerPath(int id,const G4NavigationHistory&);
#ifdef G5_SHARED_SETUP
void verifyPath(int id,const G4NavigationHistory&);
#endif
void attach(const std::vector<Node>&,const std::vector<Face>&);
bool accept(G4Track*);
#ifdef G5_FAST_HOST
bool completedBeforeNavigation(G4Track*);
#endif
bool suspend(G4Track*);
void drain();
void finish();
}
#ifdef G5_STACK_TRACE
namespace shower {
void stackRejected(const G4Track*,const char*,double,double);
}
#endif
#ifdef G5_STACK_RECEIPT
namespace shower {
bool finishedOnDevice(const G4Track*);
}
#endif
