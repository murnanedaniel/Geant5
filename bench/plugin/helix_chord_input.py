#!/usr/bin/env python3
"""Write a one-event HepMC3 file that makes the chord search of G4ExactHelixStepper fail (WP9).

    helix_chord_input.py <output.hepmc3>

Forty electrons and positrons of 26 to 101 keV start in an air gap of the long strip endcap.
Their helix diameters in 3 T go from 0.250 to 0.262 mm, just above the allowed chord distance of
0.25 mm. With "--uniform-field helix:..." the unmodified stepper ends in the Geant4 exception
GeomNav0003; with G5HelixStepper (src/Geant5UniformField.cpp) the event must end with code 0 and
no GeomField0003 warning. Run it with --events 1 --no-vertex-smearing.
"""
import math
import sys

N, MASS, START = 40, 0.51099895, "681.443117 807.702961 -1567.56406 0"
with open(sys.argv[1], "w") as f:
    f.write("HepMC::Version 3.03.00\nHepMC::Asciiv3-START_EVENT_LISTING\n")
    f.write(f"E 0 1 {N + 2}\nU MEV MM\n")
    f.write("P 1 0 2212 0 0 7.0e6 7.0e6 938.27 4\nP 2 0 2212 0 0 -7.0e6 7.0e6 938.27 4\n")
    f.write(f"V -1 0 [1,2] @ {START}\n")
    for i in range(N):
        pt = 0.299792458 * 3 * (0.2500 + 0.012 * i / (N - 1)) / 2  # MeV, for 3 T and the diameter in mm
        phi, pz = -0.2353 + 0.5 * i, 0.2039 * (0.6 + 0.05 * (i % 20))
        px, py = pt * math.cos(phi), pt * math.sin(phi)
        e = math.sqrt(px * px + py * py + pz * pz + MASS * MASS)
        f.write(f"P {i + 3} -1 {11 if i % 2 == 0 else -11} {px:.12e} {py:.12e} {pz:.12e} {e:.12e} {MASS:.8e} 1\n")
    f.write("HepMC::Asciiv3-END_EVENT_LISTING\n")
