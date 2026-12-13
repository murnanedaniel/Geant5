"""Build a read-only, root-only version of Geant5's step observer in a private plugin."""
from pathlib import Path
import sys

root=Path(sys.argv[1])
src=root/'src'
cmake=root/'CMakeLists.txt'
def replace(s,find,repl):
    assert s.count(find)==1,find
    return s.replace(find,repl)


cmake.write_text(replace(cmake.read_text(),'USES DD4hep::DDG4','src/Geant5StepRecord.cpp\n  USES DD4hep::DDG4'))
(src/'StartWalk.hh').write_text('''#pragma once
#include <G4Track.hh>
#include <G4EventManager.hh>
#include <G4Event.hh>
namespace rootprobe {
struct Walk {
  int event=-1,track=-1,next=-1;
  G4ThreeVector x;
  double time{};
};
extern thread_local Walk last;
inline void remember(const G4Track& t,int n,const G4ThreeVector& x,double time) {
  auto& w=last;
  if (!n) {
    w.event=G4EventManager::GetEventManager()->GetConstCurrentEvent()->GetEventID();
    w.track=t.GetTrackID();
    w.x=x;
    w.time=time;
  }
  w.next=t.GetCurrentStepNumber()+n+2;
}
}
''')
slab=src/'Geant5SlabWalk.cpp'
slab.write_text('#include "StartWalk.hh"\n'+replace(slab.read_text(),'        m = e;',
    '''        if (!shadow && !m_kind) rootprobe::remember(*track,n,m.x,m.global);
        m = e;'''))
s=Path('bench/plugin/src/Geant5StepRecord.cpp').read_text()
s=replace(s,'      ++s.recorded;','      return; // no heavy record of individual steps')
s=replace(s,'        if (std::fwrite(&r, sizeof r, 1, f) != 1)', '''        if constexpr (std::is_same_v<R,TrackRec>) {
          if (r.kind!=1 && r.kind!=2) return;
        } else return;
        if (std::fwrite(&r, sizeof r, 1, f) != 1)''')
s=replace(s,'      return r;\n    }\n  }', '''      auto& saved=rootprobe::last;
      if (kind==2 && r.pdg==22 && saved.event==r.event && saved.track==r.track && saved.next==r.steps) {
        for (int i=0;i<3;++i) r.x[i]=saved.x[i]/CLHEP::mm;
        r.time=saved.time/CLHEP::ns;
      }
      return r;
    }
  }''')
(src/'Geant5StepRecord.cpp').write_text('#include "StartWalk.hh"\n#include <type_traits>\nthread_local rootprobe::Walk rootprobe::last;\n'+s)
