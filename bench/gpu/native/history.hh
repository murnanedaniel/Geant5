#pragma once
#include "../shower/entry.hh"
#include <G4UrbanMscModel.hh>
#include <G4VMultipleScattering.hh>
#include <G4VProcess.hh>
#include <G4LogicalVolume.hh>
#include <G4MaterialCutsCouple.hh>

namespace shower {
void beforeLength(G4VProcess&,double&,double&,int&);
}
namespace odd {
using namespace shower;
// Read persistent state from the same live process instance that limited
// the entry step. Use the Geant4 member access convention of the recorder.
template<class Tag,auto M> struct HistoryField {
  friend auto field(Tag) { return M; }
};
#define ODD_FIELD(x) struct x { friend auto field(x); }; template struct HistoryField<x,&G4UrbanMscModel::x>
ODD_FIELD(rangeinit);
ODD_FIELD(fr);
ODD_FIELD(tlimitmin);
ODD_FIELD(firstStep);
#undef ODD_FIELD
inline void history(History& h,G4VProcess* proc,int k,const G4VTouchable& at,int deviceCouple) {
  if (k==0 || k==1) {
    double energy=DBL_MAX,rate=0.;
    int previous=-1;
    beforeLength(*proc,energy,rate,previous);
    auto* current=at.GetVolume()->GetLogicalVolume()->GetMaterialCutsCouple();
    if (current && previous==int(current->GetIndex()) && energy<DBL_MAX)
      h.cache[k]={energy,rate,deviceCouple};
  }
  if (auto* scatter=dynamic_cast<G4VMultipleScattering*>(proc)) {
    for (int j=0;j<scatter->NumberOfModels();++j) {
      if (auto* u=dynamic_cast<G4UrbanMscModel*>(scatter->GetModelByIndex(j))) {
        h.rangeFactor=u->*field(fr{});
        h.initialRange=u->*field(rangeinit{});
        h.minimum=u->*field(tlimitmin{});
        h.first=u->*field(firstStep{});
      }
    }
  }
}
}
