"""Add record probes to a private build of the pinned benchmark plugin."""
from pathlib import Path
import sys

src = Path(sys.argv[1])
def change(file, old, new):
    path = src / file
    text = path.read_text()
    if text.count(old) != 1:
        raise ValueError((path, old))
    path.write_text(text.replace(old, new))

change("CMakeLists.txt", "find_package(Geant4 REQUIRED)",
       "find_package(Geant4 REQUIRED)\nfind_package(G4HepEm REQUIRED)")
change("CMakeLists.txt", "USES DD4hep::DDG4", """        src/Geant5StepRecord.cpp src/observe.cpp
  USES G4HepEm::g4HepEmInit G4HepEm::g4HepEmDataJsonIO DD4hep::DDG4""")
electron = "src/Geant5ElectronManager.cpp"
walk = "src/Geant5SlabWalk.cpp"
record = "src/Geant5StepRecord.cpp"
for file in (electron, walk, record):
    path = src / file
    path.write_text('#include "hooks.hh"\n' + path.read_text())
change(electron, "        ++steps;", "        ++steps;\n        exact::begin(track, previous);")
change(electron, "      step->SetStepLength(length);",
       "      exact::geometric(length);\n      step->SetStepLength(length);")
change(record, "      ++s.recorded;", "      ++s.recorded;\n      exact::finish(step);")
change(walk, "        const Slab& slab = st.slabs[k];",
       "        const auto count = exact::draws();\n        const Slab& slab = st.slabs[k];")
change(walk, "        m = e;", """        if (!shadow && m_kind == 0)
          exact::plane(track, slab.lv, after.lv, {m.x.x(),m.x.y(),m.x.z()}, m.global,
                       {e.x.x(),e.x.y(),e.x.z()}, e.global, n, -1, count);
        m = e;""")
change(walk, "      if (n == 0) {", """      if (n && !m_kind)
        exact::plane(track, st.slabs[k].lv, nullptr, {m.x.x(),m.x.y(),m.x.z()}, m.global,
                     {m.x.x(),m.x.y(),m.x.z()}, m.global, n, reason, lastCount);
      if (n == 0) {""")
change(walk, "      Reason reason = Other;\n      const G4Material", "      Reason reason = Other;\n      unsigned long lastCount = 0;\n      const G4Material")
change(walk, "const auto count = exact::draws();", "const auto count = lastCount = exact::draws();")
# The production pool has the same inputs on 16 workers. Keep the entire first
# worker. This also keeps the record below the memory of one GPU per partition.
for method in ("begin(const G4Track* t)", "end(const G4Track* t)", "operator()(const G4Step* step, G4SteppingManager*)"):
    signature = "void " + method + " override {"
    change(record, signature, signature + '\n      if (!exact::recording()) return;')
em = "src/Geant5EmSettings.cpp"
change(em, "#include <DDG4/Factories.h>", '#include "hooks.hh"\n#include <DDG4/Factories.h>')
change(em, "void end(const G4Run*) override {", "void end(const G4Run*) override {\n      exact::exportTables();")
