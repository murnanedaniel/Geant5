#pragma once
#include "record.hh"
class G4Track;
class G4Step;
class G4LogicalVolume;
namespace exact {
void exportTables();
bool recording();
void begin(const G4Track*, double);
void geometric(double);
void finish(const G4Step*);
unsigned long draws();
void plane(const G4Track*, const G4LogicalVolume*, const G4LogicalVolume*, Vec, double, Vec, double, int, int, unsigned long);
}
