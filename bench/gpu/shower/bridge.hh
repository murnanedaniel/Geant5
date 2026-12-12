#pragma once
#include <vector>
#include "geometry.hh"
class G4Track;
class G4NavigationHistory;
namespace shower {
void registerPath(int id,const G4NavigationHistory&);
void attach(const std::vector<Node>&,const std::vector<Face>&);
bool accept(G4Track*);
bool suspend(G4Track*);
void drain();
void finish();
}
