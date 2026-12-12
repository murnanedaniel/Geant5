#!/usr/bin/env python3
"""Navigation and field time by region and particle class, from a context pass (stacks_ctx.tsv.gz of bench/jobs/profile_stack_node.sh).
A sample is 'field' if a frame of its stack is field propagation (G4PropagatorInField::ComputeStep, the zero- and constant-field drivers,
chord finder, steppers), else 'navigation' if a frame is transportation, the navigator, safety, the path finder or the photon slab walk, or if
its innermost function is navigation code; else 'rest'. Samples with a cut stack are left out."""
import collections, gzip, re, sys
FIELD = re.compile(r"G4PropagatorInField::ComputeStep|ZeroDriver|ConstantField|G4ChordFinder|G4MagInt_Driver|G4IntegrationDriver|G4InterpolationDriver|G4FSALIntegrationDriver|G4ClassicalRK4|G4DormandPrince|G4MagErrorStepper|G4Mag_UsualEqRhs|G4EquationOfMotion|G4MultiLevelLocator|G4BrentLocator|G4VIntersectionLocator")
NAV = re.compile(r"G4Transportation::(AlongStepGetPhysicalInteractionLength|PostStepDoIt|AlongStepDoIt|StartTracking|PostStepGetPhysicalInteractionLength)|G4Navigator::|G4SafetyHelper::|G4PathFinder::|G5SlabWalkManager::walk|G4VoxelNavigation|G4NormalNavigation|G4ReplicaNavigation|G4ParameterisedNavigation|G4VoxelSafety|G4SafetyCalculator|G4TransportationManager::")
LEAFNAV = re.compile(r"^(G4Navigator|G4Voxel|G4NormalNavigation|G4Box|G4Trd|G4Tubs|G4Polyhedra|G4Polycone|G4Cons|G4SubtractionSolid|G4UnionSolid|G4IntersectionSolid|G4SafetyHelper|G4AffineTransform|G4NavigationLevel|G4NavigationHistory|G4VPhysicalVolume|G4ReplicaNavigation|G4ParameterisedNavigation|G4SmartVoxel|G4TouchableHistory)")
TRACKER = re.compile(r"Pixels|Strips|BeamPipe|PST")
CALO = re.compile(r"^(ECal|HCal)")
EM = {"e-", "e+", "gamma"}
def region(place, particle):
    if particle == "no track": return "no track"
    r = "calorimeter" if CALO.search(place) else "tracker" if TRACKER.search(place) else "other"
    return r + (" EM" if particle in EM else " non-EM")
tab = collections.defaultdict(collections.Counter); rooted = cut = 0
sub = collections.defaultdict(collections.Counter)
for l in gzip.open(sys.argv[1], "rt"):
    if l[0] == "#": continue
    n, p, s, st = l.rstrip("\n").split("\t", 3); n = int(n)
    if st.startswith("[cut]"): cut += n; continue
    rooted += n
    fr = [x.split("@")[0] for x in st.split(";")]
    leaf = fr[-1] if fr[-1] != "[unknown]" or len(fr) == 1 else fr[-2]
    if any(FIELD.search(x) for x in fr): k = "field"
    elif any(NAV.search(x) for x in fr) or LEAFNAV.search(leaf): k = "navigation"
    else: k = "rest"
    r = region(s, p); tab[r][k] += n; tab[r]["all"] += n
    if k != "rest": sub[(r, k)][p] += n
L = float(sys.argv[2]) if len(sys.argv) > 2 else 80.0
print("rooted samples %d, cut %d (%.1f%%); node-ms = share of rooted x %.1f" % (rooted, cut, 100. * cut / (rooted + cut), L))
print("%-22s %8s %8s %8s %8s | %7s %7s %7s | %5s %5s" % ("class", "all", "nav", "field", "rest", "nav ms", "fld ms", "all ms", "nav%", "fld%"))
tot = collections.Counter()
for r in sorted(tab, key=lambda r: -tab[r]["all"]):
    t = tab[r]; tot.update(t)
    print("%-22s %8d %8d %8d %8d | %7.2f %7.2f %7.2f | %5.1f %5.1f" % (r, t["all"], t["navigation"], t["field"], t["rest"], L * t["navigation"] / rooted, L * t["field"] / rooted, L * t["all"] / rooted, 100. * t["navigation"] / t["all"], 100. * t["field"] / t["all"]))
t = tot
print("%-22s %8d %8d %8d %8d | %7.2f %7.2f %7.2f | %5.1f %5.1f" % ("all", t["all"], t["navigation"], t["field"], t["rest"], L * t["navigation"] / rooted, L * t["field"] / rooted, L * t["all"] / rooted, 100. * t["navigation"] / t["all"], 100. * t["field"] / t["all"]))
for (r, k), c in sorted(sub.items()):
    if sum(c.values()) > 0.003 * rooted: print("  %-22s %-10s %s" % (r, k, ", ".join("%s %.2f" % (p, L * v / rooted) for p, v in c.most_common(4))))
