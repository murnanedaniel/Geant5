"""Attach the hybrid transport callbacks to a private checkout of the pinned G5 managers."""
from pathlib import Path
import sys

source = Path(sys.argv[1])
here = Path(sys.argv[2]).resolve() if len(sys.argv)>2 else Path(__file__).resolve().parent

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

# Optional diagnosis of intermediate fSuspend callbacks in the Geant5
# full-truth control. No particle selection condition is changed.
if os.getenv('G5_RETAIN_REASON'):
    truth='src/Geant5CaloTruth.cpp'
    replace(truth,'    if (m_mode > 0) {','''    if (m_mode != 0) except("full truth required");
    {''')
    replace(truth,'        if (auto it = m_suspended.find(id); it != m_suspended.end()) p.reason |= it->second;',
            '''        if (auto it = m_suspended.find(id); it != m_suspended.end()) {
          bool restored=(it->second & G4PARTICLE_ABOVE_ENERGY_THRESHOLD) &&
                        !reason.isSet(G4PARTICLE_ABOVE_ENERGY_THRESHOLD);
          if (restored) ++m_recovered;
          p.reason |= it->second;
          m_suspended.erase(it);
        }''')
    replace(truth,'  int m_mode{-1};','''  long m_recovered{};
  int m_mode{-1};''')
    replace(truth,'    m_entered.clear();','''    m_recovered=0;
    m_entered.clear();''')
    replace(truth,'  void end(const G4Event*) override {}','''  void end(const G4Event*) override {
    std::printf("G5_RESUME_TRUTH recovered=%ld pending=%zu\\n",m_recovered,m_suspended.size());
    if (!m_suspended.empty()) except("unresolved suspended truth");
  }''')

if '-DG5_CLOSED_SHADOW' in os.getenv('G5_HOST_FLAGS','').split():
    if not os.getenv('G5_RETAIN_REASON'):
        raise ValueError('full truth required for closed branch check')
    p=source/truth
    p.write_text('class G4Track; namespace shower { void closedReason(const G4Track*,int,bool,bool); }\n'+p.read_text())
    replace(truth,'    if (!keep) p.reason = 0;',
            '    if (!keep) p.reason = 0;\n    ::shower::closedReason(track,p.reason,trackerHit || caloHit,energetic);')

if '-DG5_STACK_RECEIPT' in os.getenv('G5_HOST_FLAGS','').split():
    # The Geant5 electron drop action precedes the time window action.
    # Dispatch to the receipt check only after both accepted this birth.
    replace('src/Geant5Window.cpp',
            '        if (!late(track->GetGlobalTime(), track->GetPosition(), m_limit)) return TrackClassification();',
            '''        if (!late(track->GetGlobalTime(), track->GetPosition(), m_limit)) {
          if (::shower::finishedOnDevice(track)) return TrackClassification(fKill);
          return TrackClassification();
        }''')
