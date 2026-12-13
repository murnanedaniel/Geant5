"""Attach the hybrid transport callbacks to a private checkout of the pinned G5 managers."""
from pathlib import Path
import sys

source = Path(sys.argv[1])
here = Path(__file__).resolve().parent

def replace(path, old, new):
    p = source / path
    text = p.read_text()
    if text.count(old) != 1:
        raise ValueError((p,old))
    p.write_text(text.replace(old,new))

replace("CMakeLists.txt","src/Geant5Cells.cpp",
        f"src/Geant5Cells.cpp {here}/workload.cpp {here}/bridge.cpp {here}/export.cpp {here}/export_gamma.cpp")
for file,line in (("Geant5ElectronManager.cpp","        if (m_trace) trace(em, track, step);"),
                  ("Geant5SlabWalk.cpp","        if (m_log) log(em, track);")):
    name="src/"+file
    p=source/name
    p.write_text(f'#include "{here}/bridge.hh"\n'+p.read_text())
    start="    void HandOverOneTrack(G4Track* track) override {"
    replace(name,start,"    void FlushEvent() override { ::shower::drain(); }\n"+start)
    replace(name,start,start+"""
#ifdef G5_FAST_HOST
      if (::shower::completedBeforeNavigation(track)) return;
#endif""")
    before="      sm->SetInitialStep(track);\n      G4UserTrackingAction* ta"
    replace(name,before,"""      sm->SetInitialStep(track);
      if (::shower::accept(track)) return;
      G4UserTrackingAction* ta""")
    replace(name,line,line+"\n        if (::shower::suspend(track)) break;")

settings="src/Geant5EmSettings.cpp"
p=source/settings
p.write_text('namespace dd4hep::sim { void flushWorkload(); } namespace shower { void exportGeometry(); void finish(); }\n'+p.read_text())
replace(settings,'      std::printf("G5_EM_THREAD id=', '      ::shower::exportGeometry();\n      std::printf("G5_EM_THREAD id=')
replace(settings,'    void end(const G4Run*) override {','    void end(const G4Run*) override {\n      ::dd4hep::sim::flushWorkload(); ::shower::finish();')
with (source/'CMakeLists.txt').open('a') as cmake:
    cmake.write('\ntarget_compile_definitions(Geant5Bench PRIVATE G5_LIVE)\n')

import os
if os.getenv('G5_STACK_TRACE'):
    for name in [settings,'src/Geant5Window.cpp']:
        p=source/name
        p.write_text(f'#include "{here}/bridge.hh"\n'+p.read_text())
    replace(settings,'      ++t_killed;','''      ::shower::stackRejected(t,"drop",g5_plate_range(*t),g5_plate_distance(*t));
      ++t_killed;''')
    replace('src/Geant5Window.cpp','        return TrackClassification(m_defer ? fWaiting : fKill);',
            '''        ::shower::stackRejected(track,"late",0.,0.);
        return TrackClassification(m_defer ? fWaiting : fKill);''')
