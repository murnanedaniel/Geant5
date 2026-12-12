#!/usr/bin/env python3
"""Calorimeter e-/e+ samples sorted into the parts of a step: first by a frame in the stack (sensitive detector, stepping action,
start and end of a track), then by the innermost function. step_groups.py stacks_ctx.tsv.gz"""
import collections, gzip, re, sys
STACK = [("sensitive detector", r"Geant4SensDetActionSequence|::Hit$|ProcessHits"),
         ("stepping action: profiling tag (not official)", r"G5TagStepAction|TagThread|tagThread"),
         ("stepping action: window, readout, dd4hep", r"UserSteppingAction|G5WindowStepAction"),
         ("track start and end", r"StartTracking|EndTracking|UserTrackingAction|GetProcessNumber|SetInitialStep|G4SteppingManager::Stepping|InvokeAtRest"),
         ("secondaries: model sampling", r"SampleSecondaries")]
LEAF = [("navigation and field", r"^G4Navigator|^G4Voxel|^G4NormalNavigation|^G4MultiLevelLocator|ZeroDriver|ConstantField|^G4PropagatorInField::ComputeStep|^G4Box|^G4Trd|^G4Tubs|^G4Polyhedra|^G4Polycone|^G4Cons|^G4SubtractionSolid|^G4UnionSolid|^G4IntersectionSolid|^G4SafetyHelper|^G4SafetyCalculator|SlabWalk|g5_slab|^\\(anonymous namespace\\)::(Why|Line|distChord|load)|^G4AffineTransform|^G4NavigationLevel|^G4VPhysicalVolume|^G4ReplicaNavigation|^G4ParameterisedNavigation|^G4ChordFinder|^G4.*Driver|^G4.*Stepper|^G4Mag|^G4Equation|^G4UniformMagField|^G4FieldManager|^G4.*Locator"),
        ("msc model maths (Urban, WentzelVI)", r"^G4UrbanMscModel|^G4WentzelVI|^G4WentzelOK|^CLHEP::Hep3Vector::rotateUz"),
        ("energy-loss fluctuations", r"Fluctuation"),
        ("random numbers", r"^CLHEP::(MixMax|Rand|HepRandom::getTheEngine)|^G4MTRandom|mixmax"),
        ("tables: out-of-line lookups", r"^G4PhysicsVector|^G4PhysicsLogVector|^G4Physics2DVector|^G4VMscModel::Get|^G4VEnergyLossProcess::ComputeLambdaForScaledEnergy|^G4VEmProcess::ComputeIntegralLambda|^G4EmCorrections|^G4LossTableManager"),
        ("process frames, own code (inlined lookups, caches, particle-change set-up)", r"^G4VMultipleScattering::|^G4VEnergyLossProcess::|^G4VEmProcess::|^G4Transportation::|^G4HadronicProcess::|^G4VProcess::|^G4StepLimiter|^G4UserSpecialCuts|^G4VMscModel::|^G4VEmModel::"),
        ("particle change, step and track updates", r"^G4ParticleChange|^G4VParticleChange|^G4Step::|^G4StepPoint::|^G4Track::|^G4DynamicParticle::"),
        ("manager own code (dispatch, loop)", r"G5ElectronManager"),
        ("touchable, volume and material getters", r"^G4TouchableHistory|^G4LogicalVolume::|^G4VTouchable|^G4Material|^G4PropagatorInField::(FindAndSetFieldManager|GimmeTrajectory)|^G4FieldTrack::"),
        ("libm and maths", r"^__(ieee754|exp|log|sin|cos|sqrt)|^(exp|log|sin|cos|sincos|sqrt|pow|atan2|acos)$|G4Log|G4Exp"),
        ("allocation", r"malloc|free$|^operator (new|delete)|scalable_|tbbmalloc|G4Allocator"),
        ("thread-local storage", r"__tls_get_addr")]
STACK = [(n, re.compile(p)) for n, p in STACK]; LEAF = [(n, re.compile(p)) for n, p in LEAF]
g, unk, em, rooted = collections.Counter(), collections.Counter(), 0, 0
for l in gzip.open(sys.argv[1], "rt"):
    if l[0] == "#": continue
    n, p, s, st = l.rstrip("\n").split("\t", 3); n = int(n)
    if st.startswith("[cut]"): continue
    rooted += n
    if p not in ("e-", "e+") or not re.search("ECal|HCal", s): continue
    em += n; fr = [x.split("@")[0] for x in st.split(";")]
    for name, rx in STACK:
        if any(rx.search(x) for x in fr): g[name] += n; break
    else:
        leaf = fr[-1]
        if leaf == "[unknown]" and len(fr) > 1: leaf = fr[-2]
        if leaf == "clock_gettime": g["stepping action: profiling tag (not official)"] += n; continue
        for name, rx in LEAF:
            if rx.search(leaf): g[name] += n; break
        else: g["other"] += n; unk[leaf] += n
print("e+- in the calorimeters: %d of %d rooted samples (%.2f%%)" % (em, rooted, 100. * em / rooted))
for k, n in g.most_common(): print("%6.2f%%  %s" % (100. * n / em, k))
print("other, largest:", [(k, round(100. * v / em, 2)) for k, v in unk.most_common(12)])
