#!/usr/bin/env python3
"""Parts of the Geant4 pass without calorimeter EM (docs/benchmarks/rest_of_geant4.md).

  rest_parts.py <perf_flat.tsv.gz>          shares of the event loop by part, from perf self time by symbol
  rest_parts.py --corrected <perf_flat.tsv.gz>   the same after the review of PR 138: the function name without its argument
                                             list is matched, explicit overrides come first, and a group for shared C++ runtime
  rest_parts.py --costmap <costmap.json>    shares of the event cycle by subdetector and particle, from the step profiler

The perf input is `perf report --no-children --sort dso,sym -F overhead,sample,dso,sym -t TAB`. A symbol goes to the
first part whose pattern matches "dso<TAB>symbol". The patterns were written before the run; the unassigned share is
printed, and above 15% the split is marked incomplete.
First line of the output: a one-line summary."""
import collections
import gzip
import json
import re
import sys

G4 = r"G4[A-Za-z0-9_]*"
PARTS = [  # (part, pattern on "dso\tsymbol")
    ("navigation", r"G4(Navigator|VoxelNavigation|NormalNavigation|ParameterisedNavigation|ReplicaNavigation|RegularNavigation|"
                   r"VoxelSafety|SafetyHelper|PathFinder|MultiNavigator|Transportation|CoupledTransportation|PropagatorInField|"
                   r"ChordFinder|MagInt|MagHelix|Mag_UsualEqRhs|EquationOfMotion|FieldTrack|[A-Za-z]*Stepper|[A-Za-z]*Driver|"
                   r"ClassicalRK4|DormandPrince|CachedMagneticField|UniformMagField|FieldManager|"
                   r"Box|Tubs|Cons|Trd|Trap|Para|Polyhedra|Polycone|Sphere|Orb|Torus|ExtrudedSolid|GenericTrap|Ellipt[a-z]*|"
                   r"BooleanSolid|UnionSolid|SubtractionSolid|IntersectionSolid|DisplacedSolid|MultiUnion|VSolid|CSGSolid|"
                   r"AffineTransform|TouchableHistory|NavigationLevel|NavigationHistory|SmartVoxel|LogicalVolume|"
                   r"VPhysicalVolume|PVPlacement|PVReplica|ReflectedSolid|VoxelLimits|GeomTools|TransportationManager|"
                   r"G5SlabWalk)|G5(Slab|Walk)|SlabWalk|TGeo|libG4geometry|Geant5.*Walk"),
    ("scoring", r"dd4hep::sim::(Geant4Sensitive|Geant4SensDet|Geant4HitCollection|Geant4Calorimeter|Geant4Tracker|Geant4Hits|"
                r"Geant4VolumeManager|Geant4Mapping|Geant4GeometryInfo)|Geant4Sensitive|Geant4Hit|SensitiveAction|"
                r"G4(SDManager|VSensitiveDetector|HCofThisEvent|THitsCollection|VHitsCollection|SDStructure|VReadOutGeometry)|"
                r"dd4hep::(DDSegmentation|Segmentation|CartesianGrid|Polar|BitField|BitFieldElement|VolumeManager|IDDescriptor|"
                r"detail::VolumeManager)|libDDSegmentation|G5Readout|ReadoutWindow|CaloHit|TrackerHit"),
    ("truth", r"dd4hep::sim::(Geant4ParticleHandler|Geant4UserParticleHandler|Geant4Particle|Geant4TrackInformation|"
              r"Geant4MonteCarloTruth|Geant4TrackingAction|Geant4TrackingActionSequence|Geant4StackingAction|"
              r"Geant4GeneratorAction|Geant4PrimaryHandler|Geant4InputAction|Geant4InteractionMerger|Geant4Vertex)|"
              r"ParticleHandler|MCParticle|G5(Truth|Particle)"),
    ("output", r"podio|edm4hep|EDM4hep|Geant4Output|libRIO|libTree|libCore\.so|libNet|libzstd|liblz4|libz\.so|"
               r"libxxhash|ZSTD|LZ4|R__zip|TBuffer|TBranch|TTree|TBasket|TKey|TFile"),
    ("hadronic physics", r"G4(Had[A-Za-z]*|Hadron[A-Za-z]*|Cascade[A-Za-z]*|INCL|BinaryCascade|BinaryLight|Precompound|PreCompound|"
                         r"Evaporation|Fermi[A-Za-z]*|Excitation|Excited|ChipsElastic|ChipsKaon|ChipsProton|Chips[A-Za-z]*|"
                         r"Diffuse[A-Za-z]*|BGG[A-Za-z]*|Ion[A-Z][A-Za-z]*|CrossSection[A-Za-z]*|ComponentGG[A-Za-z]*|"
                         r"[A-Za-z]*CrossSection|KineticTrack[A-Za-z]*|Lund[A-Za-z]*|Fragment[A-Za-z]*|Nucle[a-z]*[A-Z]?[A-Za-z]*|"
                         r"ReactionProduct|Decay[A-Za-z]*|StatMF[A-Za-z]*|GEM[A-Za-z]*|V3DNucleus|Glauber[A-Za-z]*|Level[A-Za-z]*|"
                         r"PhotonEvaporation|NeutronHP|ParticleHP[A-Za-z]*|HP[A-Z][A-Za-z]*|FTF[A-Za-z]*|QGS[A-Za-z]*|"
                         r"Parton[A-Za-z]*|String[A-Za-z]*|ExcitedString|Quasi[A-Za-z]*|Elastic[A-Za-z]*|CHIPS[A-Za-z]*|"
                         r"NeutronCapture|NeutronInelastic|ProtonInelastic|PionPlus|PionMinus|Kaon[A-Za-z]*|Bertini|"
                         r"ElementaryParticleCollider|IntraNucleiCascader|NucleiModel|InuclE[A-Za-z]*|Inucl[A-Za-z]*|"
                         r"CascadeInterface|Collider[A-Za-z]*|LorentzConvertor|CascadParticle|CascadSpecialFunctions|CascadeChannel[A-Za-z]*|EquilibriumEvaporator|NonEquilibriumEvaporator|BigBanger|"
                         r"EvaporationInterface|Pre[A-Z][A-Za-z]*|Neutron[A-Za-z]*|Gamma(Nuclear|Transition)[A-Za-z]*|"
                         r"Electro(Nuclear|VDNuclear)[A-Za-z]*|ChargeExchange[A-Za-z]*|Coherent[A-Za-z]*)"),
    ("electromagnetic physics", r"G4(eIoni|eIonisation|MollerBhabha|BetheBloch|Bragg[A-Za-z]*|UrbanMsc|WentzelVI|WentzelOK|"
                                r"eCoulomb|UniversalFluctuation|LossFluctuation|VEnergyLoss|VEmProcess|VMultipleScattering|"
                                r"KleinNishina|PEEffect|Livermore[A-Za-z]*|BetheHeitler|SeltzerBerger|eBrem[A-Za-z]*|"
                                r"eplusAnnihilation|eeToTwoGamma|Gamma[A-Z][A-Za-z]*|LossTable[A-Za-z]*|EmCalculator|hIoni|"
                                r"MuIoni|MuBrems|MuPair|ePairProduction|hBrems|hPair|Rayleigh|Compton|ICRU[A-Za-z0-9]*|PAI[A-Za-z]*|"
                                r"ionIoni|ionIonisation|VEmModel|EmModel[A-Za-z]*|EmParameters|VMsc[A-Za-z]*|MscStepLimit|"
                                r"eMultipleScattering|hMultipleScattering|GoudsmitSaunderson|EmBias[A-Za-z]*|EmCorrections|"
                                r"EmSaturation|EmDataHandler|EmUtility|EmElementSelector|ElectronIonPair|LindhardSorensen|"
                                r"PhotoElectric[A-Za-z]*|Conversion[A-Za-z]*|Penelope[A-Za-z]*|CoulombScattering|"
                                r"eCoulombScattering|SauterGavrila[A-Za-z]*|Polarization[A-Za-z]*|ElectronManager|"
                                r"Physics(Vector|Table|FreeVector|LogVector|LinearVector|OrderedFreeVector)|"
                                r"ProductionCuts[A-Za-z]*|MaterialCutsCouple|LossTableManager|EnergyLoss[A-Za-z]*)|"
                                r"G5(Electron|Lean|Em)[A-Za-z]*|ElectronManager"),
    ("stepping and tracking core", r"G4(SteppingManager|TrackingManager|Step\b|Step::|StepPoint|Track\b|Track::|StackManager|"
                                   r"EventManager|ParticleChange[A-Za-z]*|VParticleChange|DynamicParticle|ProcessManager|"
                                   r"VProcess|VDiscreteProcess|VContinuousDiscreteProcess|VRestDiscreteProcess|"
                                   r"VRestContinuousDiscreteProcess|SteppingVerbose|UserSteppingAction|TrackStack|SmartTrackStack|"
                                   r"StackedTrack|TrackStatus|ProcessTable|ProcessVector|ParticleDefinition|ParticleTable|"
                                   r"Allocator[A-Za-z]*|AllocatorPool|UserLimits|StepLimiter|UserSpecialCuts|"
                                   r"FastSimulation[A-Za-z]*|VUserTrackInformation|TrackVector|SecondaryTracks|"
                                   r"WorkerRunManager|WorkerThread|MTRunManager|TaskRunManager|RunManager|Event\b|Event::|"
                                   r"PrimaryParticle|PrimaryVertex|ThreeVector|LorentzVector|Material[A-Za-z]*|Element[A-Za-z]*|"
                                   r"Region[A-Za-z]*|AutoLock|Cache[A-Za-z]*)|CLHEP::Hep(3Vector|LorentzVector|Rotation|Boost)|"
                                   r"dd4hep::sim::Geant4(SteppingAction|UserSteppingAction|Action|Context|Kernel|EventAction|Run)|"
                                   r"libGeant5Bench|Geant5"),
    ("random numbers", r"CLHEP::(MixMax|Ranlux|RanecuEngine|Hep(Random|JamesRandom)|RandFlat|RandGauss|RandExponential|"
                       r"RandPoisson|RandBit|RandGamma|RandBinomial|RandGeneral|RandLandau)|mixmax|G4Random|G4MTRand|G4Uniform"),
    ("math library", r"libm\.so|libmvec|__ieee754|__exp|__log|__pow|__sin|__cos|__atan|__sqrt|__ieee|_ZGV"),
    ("allocator and libc", r"libc\.so|libtbbmalloc|libstdc\+\+|malloc|free\b|operator new|operator delete|memcpy|memset|memmove|"
                           r"pthread|libgcc_s"),
]
PAT = [(n, re.compile(p)) for n, p in PARTS]
# Corrections after the review (results/rest-of-geant4-2026-12-12/review_astra.md): matched before PARTS, on "dso<TAB>name"
# where name is the symbol without its argument list.
OVERRIDES = [
    ("navigation", r"Rk4::rhs|Rk4::one|Line<|accurateLoop|[A-Za-z]*Chord|ZeroDriver|[A-Za-z]*Driver::|FieldManager|IntersectionLocator|Geant5ConstantField|ConstantField|Geant4Field::GetFieldValue|OverlayedField::magneticField"),
    ("electromagnetic physics", r"G4UrbanFluctuation|G4[A-Za-z]*Fluctuation"),
    ("output", r"Geant4Output2EDM4hep|Geant4OutputAction"),
    ("bank", r"G5EmBank|Geant5EmBank"),
    ("shared C++ runtime", r"__dynamic_cast|__do_dyncast|__cxa_|__tls_get_addr|_Unwind|std::_Rb_tree|std::__detail|"
                           r"CLHEP::HepLorentzVector|CLHEP::Hep3Vector|CLHEP::operator|G4Pow::|G4Exp\b|G4Log\b|ObjectExtensions::extension"),
    ("hadronic physics", r"G4(Proton|Neutron|PionPlus|PionMinus|PionZero|KaonPlus|KaonMinus|KaonZero[A-Za-z]*|Lambda|"
                         r"Deuteron|Triton|Alpha|He3|GenericIon)::Definition|G4VEmissionProbability|G4PiData|G4Fancy3DNucleus|"
                         r"G4CollisionOutput|G4LorentzConvertor|G4CascadParticle"),
]
OPAT = [(n, re.compile(p)) for n, p in OVERRIDES]


def name_only(sym):
    """the symbol without its argument list and the perf prefix: 'a::b(int, double) const' -> 'a::b'"""
    sym = sym.replace("[.] ", "").strip()
    depth, out = 0, []
    for ch in sym:
        if ch == "(" and depth == 0 and out and out[-1] not in " <":
            break
        if ch == "<": depth += 1
        elif ch == ">": depth -= 1
        out.append(ch)
    return "".join(out).strip()


def perf(path, corrected=False):
    c, unk = collections.Counter(), collections.Counter()
    top = collections.defaultdict(collections.Counter)
    total = 0
    for line in gzip.open(path, "rt"):
        f = line.rstrip("\n").split("\t")
        if len(f) < 4:
            continue
        try:
            n = int(f[1].strip())
        except ValueError:
            continue
        dso, sym = f[2].strip(), f[3].strip()
        key = dso + "\t" + (name_only(sym) if corrected else sym)
        total += n
        for name, p in (OPAT + PAT if corrected else PAT):
            if p.search(key):
                c[name] += n
                top[name][key] += n
                break
        else:
            c["unassigned"] += n
            unk[key] += n
    if not total:
        sys.exit("no samples")
    share = 100.0 * c["unassigned"] / total
    print("samples %d, unassigned %.1f%%%s" % (total, share, " (split INCOMPLETE)" if share > 15 else ""))
    names = [n for n, _ in PARTS] + (["bank", "shared C++ runtime"] if corrected else []) + ["unassigned"]
    for name in names:
        print("%-28s %6.2f%%" % (name, 100.0 * c[name] / total))
    if corrected:
        print("largest symbols per group:")
        for name in names[:-1]:
            print("  " + name + ": " + "; ".join("%s %.2f%%" % (k.split("\t")[1][:60], 100.0 * n / total) for k, n in top[name].most_common(4)))
    print("largest unassigned symbols:")
    for k, n in unk.most_common(25):
        print("  %6.3f%%  %s" % (100.0 * n / total, k.replace("\t", "  ")))


def costmap(path):
    d = json.load(gzip.open(path, "rt") if path.endswith(".gz") else open(path))
    cm = d["costmap"]
    t = cm["totals"]
    cyc = t["event_cycle_cpu_s"]
    calo = re.compile(r"^(ECal|HCal)")
    em = {"e-", "e+", "gamma"}
    rows = collections.Counter()
    for r in cm["by_subdetector_particle"]:
        inside = bool(calo.match(r["subdetector"]))
        kind = "EM" if r["particle"] in em else "other"
        rows[("calorimeter" if inside else "outside") + " " + kind] += r["seconds"]
    step = t["step_seconds"]
    print("event cycle %.1f s over %d events; stepping %.1f%% of it; calorimeter hadronic (non-EM particles in ECal and HCal) %.1f%% of the cycle"
          % (cyc, t["events"], 100.0 * step / cyc, 100.0 * rows["calorimeter other"] / cyc))
    for k in ("calorimeter other", "calorimeter EM", "outside other", "outside EM"):
        print("%-20s %6.2f%% of the cycle" % (k, 100.0 * rows[k] / cyc))
    print("%-20s %6.2f%% of the cycle" % ("outside stepping", 100.0 * (cyc - step) / cyc))
    print("by subdetector and particle, share of the cycle:")
    for r in sorted(cm["by_subdetector_particle"], key=lambda r: -r["seconds"])[:20]:
        print("  %-14s %-10s %6.2f%%  %d steps" % (r["subdetector"], r["particle"], 100.0 * r["seconds"] / cyc, r["steps"]))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--costmap":
        costmap(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == "--corrected":
        perf(sys.argv[2], corrected=True)
    elif len(sys.argv) == 2:
        perf(sys.argv[1])
    else:
        sys.exit(__doc__)
