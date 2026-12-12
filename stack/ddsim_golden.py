#!/usr/bin/env python3
"""Run ddsim on the golden unit with the reference configuration.

This is the steering used for ColliderML ttbar production (hard_scatter/ttbar), written
out in one file with no dependence on the production repository:

  OpenDataDetector as shipped in the image, FTFP_BERT, DD4hep default range cut and field
  stepper, event seeding on, beam-spot vertex smearing, full-truth particle handler with a
  100 MeV threshold, EDM4hep output.

Run it inside the image:

  stack/run_in_image.sh python3 stack/ddsim_golden.py --input golden.hepmc3 \
      --output out/edm4hep.root --events 8 --threads 1 --seed 1001

Benchmark hooks (off by default, so the default run is the unmodified reference):
  --bench-json FILE     attach the event timing action of bench/plugin
  --census FILE         field and navigation census of bench/plugin (slows the run)
  --profile-steps       also attach the stepping and tracking profiler (slows the run)
  --tag-log DIR         write the step context log for the call-graph profile (bench/telemetry)
  --kill-calo           kill test (issue 1): stop every track entering the ECal or HCal envelope
  --suspend-test N      suspend every N-th secondary track once (test of the truth handler with resumed tracks)
Time limit for the readout window of decision 0010 (off by default):
  --late-limit NS       stop every track past this retarded time
  --late-observe NS     stop nothing, but print every tracker hit that the limit would cut short
  --readout-window NS   write only the hits and particles inside the readout window
Other test modes:
  --gun PARTICLE        particle gun in place of the HepMC3 input (single-particle battery)
Physics configurations under test (docs/benchmarks/calo_steps.md), off by default:
  --hepem               e-, e+ and gamma tracked by the G4HepEm tracking manager (bench/hepem)
  --woodcock REGION     with --hepem: Woodcock tracking of photons in this detector region (repeatable)
  --ui COMMAND          extra Geant4 UI command at configure time, for example
                        "/process/em/UseGeneralProcess true" (a ~ is read as a space)
"""
import argparse
import json
import math
import os
import sys
import time


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", help="HepMC3 input file")
    ap.add_argument("--output", required=True, help="EDM4hep output file (.root)")
    ap.add_argument("--events", type=int, required=True)
    ap.add_argument("--skip", type=int, default=0, help="input events to skip")
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--seed", type=int, default=1001)
    ap.add_argument("--compact", default=os.environ.get("G5_ODD_COMPACT", "/opt/odd/xml/OpenDataDetector.xml"))
    ap.add_argument("--physics-list", default="FTFP_BERT")
    ap.add_argument("--print-level", type=int, default=6, help="DD4hep print level; production uses 6")
    ap.add_argument("--no-vertex-smearing", action="store_true")
    ap.add_argument("--bench-json", default=None)
    ap.add_argument("--profile-steps", action="store_true")
    ap.add_argument("--profile-time", action="store_true",
                    help="with --profile-steps: a second table of steps by region, particle, global time and energy")
    ap.add_argument("--tag-log", default=None, help="directory for the step context log of bench/telemetry")
    ap.add_argument("--census", default=None, metavar="JSON",
                    help="field and navigation census of bench/plugin (G5Census*Action); slows the run")
    ap.add_argument("--null-field", default=None, metavar="PREFIXES",
                    help="comma-separated name prefixes of world daughters that get a field manager without a field "
                         "(G5NullFieldRunAction of bench/plugin); refused per volume if its surface sees a field")
    ap.add_argument("--uniform-field", default=None, metavar="STEPPER:PREFIXES",
                    help="world daughters that get a constant field and the stepper rk4, helix or dopri, for example "
                         "helix:Pixels,PST,ShortStrips,LongStrips (G5UniformFieldRunAction of bench/plugin)")
    ap.add_argument("--kill-calo", action="store_true",
                    help="stop every track that enters a calorimeter envelope (G5KillCaloAction of bench/plugin)")
    ap.add_argument("--late-limit", type=float, default=0.0, metavar="NS",
                    help="stop every track whose retarded time t - |x|/c is past this (G5WindowStepAction and "
                         "G5WindowStackAction of bench/plugin; docs/benchmarks/readout_window.md)")
    ap.add_argument("--slab-walk", choices=["gamma", "neutron", "both"], default=None,
                    help="photons and/or neutrons cross the ECal slabs without a Geant4 step per plane "
                         "(G5SlabWalkPhysics of bench/plugin; docs/benchmarks/integrate_out.md)")
    ap.add_argument("--slab-walk-mode", choices=["walk", "off", "shadow", "nudge"], default="walk",
                    help="tests of --slab-walk with the same tracking manager and stock transport: no walk (off), every walk "
                         "predicted and compared with the stock run (shadow), track starts shifted by a rounding error (nudge)")
    ap.add_argument("--slab-walk-log", default=None, metavar="DIR",
                    help="test of --slab-walk: write every interaction point and the state of the random engine")
    ap.add_argument("--slab-walk-profile", choices=["time", "exact"], default=None,
                    help="test of --slab-walk: predict every call of a process in a walk from an earlier slab of the same material and "
                         "time the calls (time) or compare the random engine too (exact); changes nothing (docs/benchmarks/slab_jump.md)")
    ap.add_argument("--slab-walk-jump", action="store_true",
                    help="with --slab-walk: photons replace the step-length calls in a walk by their arithmetic where the material was met "
                         "earlier in the walk (docs/benchmarks/slab_jump.md)")
    ap.add_argument("--slab-check", default=None, metavar="REGION",
                    help="test: are the staves of the regions that start with this name stacks of slabs that the walk could cross (X28)")
    ap.add_argument("--zero-field", choices=["on", "check"], default=None,
                    help="shorten the field integration where the field is exactly zero, with the same bits (docs/ideas.md, X34); "
                         "check: the stock code answers, the shortened code runs next to it and is compared")
    ap.add_argument("--constant-field", choices=["on", "check"], default=None,
                    help="do not ask DD4hep for the field inside the solenoid, where it is constant, with the same bits (docs/ideas.md, X35); "
                         "check: as for --zero-field")
    ap.add_argument("--cascade", default=None, metavar="DIR[,record=THR][,classes=FILE][,contig=SEED:EVENTS]",
                    help="measurement: time every Bertini call by caller, and with record= write the calls whose priority lies below THR "
                         "(docs/benchmarks/bertini_capture.md). Needs libGeant5Cascade in G5_PLUGIN_PATH")
    ap.add_argument("--msc-capture", default=None, metavar="DIR[,record=FRACTION][,window=N][,max=N]",
                    help="measurement: count Urban msc and fluctuation calls per event, and with record= write that fraction of windows of "
                         "SampleScattering calls of e- and e+ (docs/benchmarks/simd_events.md). Needs libGeant5MscCapture in G5_PLUGIN_PATH")
    ap.add_argument("--zero-field-study", default=None, metavar="EVERY,MAX",
                    help="study: compare a shortened field integration in zero field with the stock one, record and replay (X34)")
    ap.add_argument("--electron-manager", choices=["lean", "stock", "shadow", "census", "direct"], default=None,
                    help="e- and e+ with the step loop of G5ElectronManagerPhysics of bench/plugin (docs/ideas.md, X25); "
                         "stock is a test: the same manager with the step of Geant4; direct is lean with calls by class in the e- steps that pass its guards "
                         "(docs/benchmarks/step_parts.md)")
    ap.add_argument("--electron-programmes", default=None, metavar="DIR",
                    help="with --electron-manager census: count recurring step sequences of e- and e+ and time the parts of a step; changes "
                         "nothing (docs/benchmarks/shower_programmes.md)")
    ap.add_argument("--electron-trace", default=None, metavar="DIR",
                    help="test of --electron-manager: write length, safety, next volume and a hash of the state for every step")
    ap.add_argument("--range-census", default=None, metavar="DIR",
                    help="shadow census of electron range rejection and of random numbers at neutral boundary steps "
                         "(G5RangeCensusAction of bench/plugin)")
    ap.add_argument("--range-census-rng-every", type=int, default=16, metavar="N",
                    help="with --range-census: check the random engine for every N-th neutral track id")
    ap.add_argument("--late-observe", type=float, default=0.0, metavar="NS",
                    help="change nothing, but print every tracker hit that --late-limit NS would cut short")
    ap.add_argument("--late-finish", default=None, choices=["visit", "hit"],
                    help="with --late-limit: a track past the limit first completes its tracker and muon hits from before it. visit: until it "
                         "leaves the sensor. hit: until DD4hep closes the hit (Geant5Window.cpp)")
    ap.add_argument("--hit-record-trace", default=None, metavar="EVENT,TRACK", help="with --hit-record: print every step of this track")
    ap.add_argument("--hit-record-rules", action="store_true",
                    help="with --hit-record in stock transport: also record DIR_visit and DIR_hit, for the two rules of --late-finish")
    ap.add_argument("--hit-record", default=None, metavar="DIR",
                    help="change nothing, but write every tracker and muon hit with all its steps and with those up to 25.5 ns "
                         "(G5HitRecordAction of bench/plugin, read by bench/window/hit_record_check.py)")
    ap.add_argument("--late-defer", action="store_true",
                    help="test mode of --late-limit: track those tracks after all others instead of stopping them")
    ap.add_argument("--readout-window", type=float, default=0.0, metavar="NS",
                    help="remove every hit, contribution and particle past this retarded time before the event is written "
                         "(G5ReadoutAction of bench/plugin; same output as bench/window/readout_window)")
    ap.add_argument("--time-output", action="store_true", help="change nothing, but time the output action (G5ReadoutAction with no window)")
    ap.add_argument("--suspend-test", type=int, default=0, metavar="N",
                    help="test of truth bookkeeping: suspend every N-th secondary track once with fSuspendAndWait "
                         "(G5SuspendTestAction of bench/plugin); not a physics run")
    ap.add_argument("--gun", default=None, help="particle name, for example e-, gamma, pi+, neutron, mu-, geantino")
    ap.add_argument("--gun-energy", type=float, default=10.0, help="GeV")
    ap.add_argument("--gun-eta", type=float, nargs=2, default=[-3.0, 3.0], metavar=("MIN", "MAX"))
    ap.add_argument("--gun-multiplicity", type=int, default=1)
    ap.add_argument("--dump-maps", default=None, help="write the list of loaded shared objects to this file")
    ap.add_argument("--em-settings", default=None, metavar="K=V,...",
                    help="standard EM settings under test (docs/benchmarks/em_settings.md): apply, ecal_cut, hcal_cut (mm), "
                         "msc_type, msc_factor, emin (MeV), born for the absorber plates, and cut (mm) for all regions; \"print\" "
                         "changes nothing and prints the cuts in use")
    ap.add_argument("--drop-census", default=None, metavar="DIR",
                    help="change nothing, but record what the secondary electrons made in absorber plates deposit (bench/plugin/src/Geant5DropCensus.cpp)")
    ap.add_argument("--invisible-census", default=None, metavar="DIR",
                    help="change nothing, but sum the time of the largest subtrees without a hit or a truth record "
                         "(bench/plugin/src/Geant5InvisibleCensus.cpp, docs/benchmarks/invisible_subtrees.md)")
    ap.add_argument("--kill-shadow", metavar="TABLE",
                    help="change nothing, but mark what a frozen decision at birth (bench/gate/invisible_freeze.py) would remove "
                         "(G5KillShadow actions in bench/plugin/src/Geant5InvisibleCensus.cpp)")
    ap.add_argument("--kill-shadow-out", metavar="DIR", help="with --kill-shadow: where the marked losses go, one line per event")
    ap.add_argument("--kill-shadow-mark", type=int, default=1, help="with --kill-shadow: 0 runs the decisions only, for their cost")
    ap.add_argument("--kill-shadow-kill-rank", type=int, default=-1,
                    help="with --kill-shadow: a check of the marking, kill new secondaries whose cell has a rank of at most this")
    ap.add_argument("--invisible-census-dump", action="store_true",
                    help="with --invisible-census: also write one record per track with features at birth and subtree sums")
    ap.add_argument("--drop-census-emax", type=float, default=3.0, metavar="MEV", help="with --drop-census: highest energy of a candidate")
    ap.add_argument("--ui", action="append", default=[], help="extra Geant4 UI command at configure time")
    ap.add_argument("--hepem", action="store_true",
                    help="e-, e+ and gamma through the G4HepEm tracking manager (G5HepEmTrackingPhysics of bench/hepem)")
    ap.add_argument("--woodcock", action="append", default=[], metavar="REGION",
                    help="with --hepem: Woodcock tracking of photons in this detector region")
    ap.add_argument("--hepem-region", action="append", default=[], metavar="REGION",
                    help="with --hepem: G4HepEm only inside this detector region, Geant4 processes elsewhere (repeatable)")
    ap.add_argument("--hepem-particles", choices=["all", "electrons", "gamma"], default="all",
                    help="with --hepem: the particles G4HepEm takes (electrons: e- and e+)")
    ap.add_argument("--hepem-no-multiple-steps", action="store_true",
                    help="with --hepem: G4HepEm's combined multiple-scattering and transportation step off")
    ap.add_argument("--events-per-file", type=int, default=0, metavar="N",
                    help="write the EDM4hep output in closed chunks <output>.chunkNNNN.root of N events each, in the order the events end "
                         "(needs the DD4hep patch edm4hep-output-chunks; docs/benchmarks/chunked_output.md)")
    ap.add_argument("--ui-prerun", action="append", default=[],
                    help="extra Geant4 UI command before the run starts, for example \"/process/inactivate Rayl\"")
    ap.add_argument("--slab-trace", default=None, metavar="DIR",
                    help="shadow trace of the ECal steps for the slab navigator bound (bench/plugin, G5SlabTraceAction)")
    ap.add_argument("--slab-trace-every", type=int, default=32, metavar="N", help="trace the steps of every N-th track id")
    ap.add_argument("--hepem-verbose", type=int, default=0, help="verbosity of the G4HepEm tracking manager")
    ap.add_argument("--woodcock-energy-limit", type=float, default=None, metavar="MEV",
                    help="with --woodcock: photon energy below which Woodcock tracking is off (G4HepEm default 0.2)")
    ap.add_argument("--step-dump", default=None, metavar="PREFIX", help="absolute path: write every Geant4 step to <PREFIX>steps_<n>.bin, for single particles")
    ap.add_argument("--step-record", default=None, metavar="PREFIX",
                    help="absolute path: record the steps of e-, e+ and photons in the calorimeters (G5StepRecord of bench/plugin)")
    ap.add_argument("--em-stop", choices=["all", "calo"], default=None,
                    help="stop e-, e+ and gamma: all of them, or those that enter or are born in the four calorimeter "
                         "regions (G5EmBankStackAction, G5EmBankStepAction of bench/plugin)")
    ap.add_argument("--em-bank", action="store_true",
                    help="with --em-stop: write the stopped particles to files in the directory of --bench-json")
    ap.add_argument("--em-retarded-time", type=float, default=0.0, metavar="NS",
                    help="with --em-bank: leave out particles later than this retarded time")
    ap.add_argument("--em-source", default=None, metavar="FILE",
                    help="second pass: transport the particles of this bank (G5EmBankSourceAction); use with --gun geantino")
    ap.add_argument("--em-source-per-event", type=int, default=1, help="physics events of the bank per Geant4 event")
    ap.add_argument("--em-source-first", type=int, default=0, help="first physics event of the bank")
    ap.add_argument("--em-owner-truth", action="store_true",
                    help="with --em-source: link every hit to the truth particle of the first pass (bench/merge)")
    ap.add_argument("--celeritas", action="store_true",
                    help="e-, e+ and gamma offloaded to Celeritas (CelerPhysics of the Celeritas DDG4 plugin)")
    ap.add_argument("--celer-max-tracks", type=int, default=262144, help="with --celeritas: track slots per stream")
    ap.add_argument("--celer-init-capacity", type=int, default=8388608, help="with --celeritas: initialiser capacity")
    ap.add_argument("--celer-field-map", default=None, help="with --celeritas: covfie field map file")
    ap.add_argument("--celer-field-type", default="rz", choices=["rz", "cartesian"])
    ap.add_argument("--celer-region", action="append", default=[], metavar="REGION",
                    help="with --celeritas: offload only tracks that enter this detector region (repeatable); "
                         "Geant4 tracks e-, e+ and gamma elsewhere")
    ap.add_argument("--celer-ignore", action="append", default=None, metavar="PROCESS",
                    help="with --celeritas: Geant4 process Celeritas may ignore (default CoulombScat)")
    a = ap.parse_args(argv)
    # Every event of the output carries the options that differ from their defaults, as the string parameter G5_options. Paths and the numbers of
    # events and threads are left out. So a production file says with which limits it was made.
    other = {"input", "output", "events", "skip", "threads", "print_level", "compact", "bench_json", "dump_maps"}
    a.options_text = json.dumps({k: v for k, v in sorted(vars(a).items())
                                 if k not in other and v != ap.get_default(k) and not (isinstance(v, str) and "/" in v)})
    return a


def em_settings(text):
    """The values of --em-settings: (settings for all plates, limits of the drop per calorimeter, the keys of those limits that were given).
    No limit, cut or factor may be negative, infinite or nan: with nan every comparison in the plugin is false, and electrons of any energy would be dropped."""
    em = {"apply": 0, "ecal_cut": 0.7, "hcal_cut": 0.7, "msc_type": -1, "msc_factor": 0.04, "emin": 0.0, "born": 0, "cut": 0.0}
    drop = {k + c: 0.0 for k in ("born_", "deep_") for c in ("eb", "ee", "hb", "he")}
    drop["factor"] = 1.0
    chosen = set()
    if text == "print":
        return em, drop, chosen
    for item in text.split(","):
        key, _, value = item.partition("=")
        if key in drop:
            drop[key] = float(value)
            chosen.add(key)
        elif key in em:
            em[key] = type(em[key])(value)
        else:
            raise SystemExit("--em-settings: unknown key " + key)
    numbers = [v for v in list(em.values()) + list(drop.values()) if isinstance(v, float)]
    if not all(math.isfinite(v) and v >= 0 for v in numbers) or not drop["factor"] > 0:
        raise SystemExit("--em-settings: limits and cuts have to be finite and not negative, and factor above 0")
    if chosen and (em["born"] or em["emin"]):
        raise SystemExit("--em-settings: born_* and deep_* set the drop per calorimeter, without emin and born")
    return em, drop, chosen


CALO_REGIONS = ["ECalBarrelRegion", "ECalEndcapRegion", "HCalBarrelRegion", "HCalEndcapRegion"]
PLATE_REGIONS = ["G5AbsorberECal", "G5AbsorberHCal"]   # made by G5EmSettingsPhysics (bench/plugin/src/Geant5EmSettings.cpp)


def calo_regions(em_settings_text):
    """The Geant4 regions that hold the calorimeters. Every --em-settings other than "print" moves the absorber plates into
    regions of their own, so those are part of the calorimeters too."""
    return CALO_REGIONS + (PLATE_REGIONS if em_settings_text and em_settings_text != "print" else [])


def volume_prefixes(option, text):
    """The comma-separated name prefixes of an option; an empty one would match every volume or none."""
    names = [p.strip() for p in text.split(",")]
    if not all(names):
        raise SystemExit("%s: empty name in the list of volumes '%s'" % (option, text))
    return names


def build(a):
    from DDSim.DD4hepSimulation import DD4hepSimulation
    from g4units import GeV

    sim = DD4hepSimulation()
    sim.compactFile = [a.compact]
    sim.outputFile = a.output
    sim.numberOfEvents = a.events
    sim.skipNEvents = a.skip
    sim.numberOfThreads = a.threads
    sim.random.enableEventSeed = True
    sim.random.seed = a.seed
    sim.physics.list = a.physics_list

    if a.gun:
        sim.enableGun = True
        sim.gun.particle = a.gun
        sim.gun.energy = a.gun_energy * GeV
        sim.gun.position = (0.0, 0.0, 0.0)
        sim.gun.distribution = "eta"
        sim.gun.isotrop = True
        sim.gun.etaMin = a.gun_eta[0]
        sim.gun.etaMax = a.gun_eta[1]
        sim.gun.multiplicity = a.gun_multiplicity
    else:
        if not a.input:
            raise SystemExit("--input is required unless --gun is given")
        sim.inputFiles = [a.input]

    # Beam spot of the production configuration: x, y, z in mm and t in ns.
    if not a.no_vertex_smearing:
        sim.vertexOffset = [0.0, 0.0, 0.0, 0.0]
        sim.vertexSigma = [0.0125, 0.0125, 55.5, 0.185]

    sim.part.userParticleHandler = "Geant4FullTruthParticleHandler"
    sim.part.minimalKineticEnergy = 0.1 * GeV
    sim.part.keepAllParticles = False
    if os.environ.get("G5_CALO_TRUTH"):
        # Truth record that stops at the calorimeter entry: "all" (control), "backscatter" or "none"
        # (bench/plugin/src/Geant5CaloTruth.cpp). Needs --bench-json, which loads the plugin library.
        if not a.bench_json:
            raise SystemExit("G5_CALO_TRUTH needs --bench-json")
        from DDSim.Helper.ParticleHandler import ParticleHandler

        def calo_truth_handler(self, part, kernel, DDG4):
            user = DDG4.Action(kernel, "G5CaloTruthHandler/UserParticleHandler")
            user.TrackingVolume_Zmax = DDG4.tracker_region_zmax
            user.TrackingVolume_Rmax = DDG4.tracker_region_rmax
            user.TrackingVolume_Zmin = str(-float(DDG4.tracker_region_zmax))
            user.CaloBorn = os.environ["G5_CALO_TRUTH"]
            part.adopt(user)

        ParticleHandler.setupUserParticleHandler = calo_truth_handler

    sim.printLevel = a.print_level
    sim.ui.commandsConfigure = ["/run/verbose 0", "/event/verbose 0", "/tracking/verbose 0"] + [c.replace("~", " ") for c in a.ui]

    sim.meta.eventParameters = ["G5_options/C=" + a.options_text]

    if a.late_observe > 0 and a.late_limit > 0:
        raise SystemExit("--late-observe measures stock transport: not with --late-limit")
    if a.late_defer and not a.late_limit > 0:
        raise SystemExit("--late-defer needs --late-limit")
    if a.late_finish and (a.late_defer or not a.late_limit > 0):
        raise SystemExit("--late-finish needs --late-limit, without --late-defer")
    if a.hit_record_rules and (a.late_limit > 0 or not a.hit_record):
        raise SystemExit("--hit-record-rules needs --hit-record, without --late-limit")
    if a.late_limit > 0 and a.hepem:
        raise SystemExit("--late-limit was not tested with --hepem: G4HepEm steps its tracks outside the stepping action")
    if a.woodcock and not a.hepem:
        raise SystemExit("--woodcock needs --hepem")
    if a.hepem_region:
        raise SystemExit("--hepem-region does not work: a track that enters a region crashes when G4HepEm resumes it, and "
                         "before that was seen such tracks stayed with Geant4 (docs/benchmarks/calo_steps.md)")
    if a.hepem and a.suspend_test:
        raise SystemExit("--suspend-test does not work with --hepem: G4HepEm ends a suspended track")
    if a.profile_steps and not a.bench_json:
        raise SystemExit("--profile-steps needs --bench-json")
    if a.profile_time and not a.profile_steps:
        raise SystemExit("--profile-time needs --profile-steps")
    if a.hepem:
        import ctypes
        lib = ctypes.CDLL("libGeant5HepEm.so", mode=ctypes.RTLD_GLOBAL)
        lib.g5_hepem_verbose(a.hepem_verbose)
        lib.g5_hepem_particles(int(a.hepem_particles != "gamma"), int(a.hepem_particles != "electrons"))
        lib.g5_hepem_multiple_steps(int(not a.hepem_no_multiple_steps))
        for region in a.hepem_region:
            lib.g5_hepem_region(region.encode())
        for region in a.woodcock:
            lib.g5_hepem_woodcock_region(region.encode())
        if a.woodcock_energy_limit is not None:
            lib.g5_hepem_woodcock_energy_limit(ctypes.c_double(a.woodcock_energy_limit))

        def setup_hepem(kernel):
            from DDG4 import PhysicsList
            ph = PhysicsList(kernel, "Geant4PhysicsList/G5HepEm")
            ph.addPhysicsConstructor(str("G5HepEmTrackingPhysics"))
            kernel.physicsList().adopt(ph)

        sim.physics.setupUserPhysics(setup_hepem)
        if a.hepem_region:
            # Suspends a Geant4-tracked e-, e+ or gamma that enters a G4HepEm region (bench/hepem).
            sim.action.step = ("G5HepEmRegionAction/G5HepEmRegion", {})
    elif a.hepem_region or a.hepem_particles != "all" or a.hepem_no_multiple_steps:
        raise SystemExit("--hepem-region, --hepem-particles and --hepem-no-multiple-steps need --hepem")
    prerun = [c.replace("~", " ") for c in a.ui_prerun]
    if a.events_per_file < 0:
        raise SystemExit("--events-per-file needs a positive number")
    if a.events_per_file:
        if not a.output.endswith(".root"):
            raise SystemExit("--events-per-file needs EDM4hep output (.root)")
        # The UI directories of an action are per thread, so the property is set where DDSim makes the writer. In MT the writer is shared
        # and its wrapper passes the property on.
        import DDG4
        setup = DDG4.Geant4.setupEDM4hepOutput

        def setup_in_chunks(self, name, output, n=a.events_per_file):
            act = setup(self, name, output)
            act.EventsPerFile = n
            print("G5_CHUNK events_per_file=%d" % n, flush=True)
            return act
        DDG4.Geant4.setupEDM4hepOutput = setup_in_chunks
    if prerun:
        sim.ui.commandsPreRun = prerun

    if a.slab_walk and (a.hepem or a.suspend_test):
        raise SystemExit("--slab-walk is not tested with --hepem or --suspend-test")
    if (a.bench_json or a.kill_calo or a.suspend_test or a.slab_trace or a.step_dump or a.late_limit > 0 or a.late_observe > 0
            or a.slab_walk or a.em_settings or a.range_census or a.electron_manager or a.zero_field or a.slab_check or a.constant_field or a.zero_field_study
            or a.readout_window > 0 or a.time_output or a.hit_record
            or a.census or a.invisible_census or a.kill_shadow or a.null_field is not None or a.uniform_field is not None):
        # Load the plugin library here, in the main thread. Left to the plugin service, the
        # first load happens inside the worker threads and the run can hang before the
        # first event.
        import ctypes
        benchlib = ctypes.CDLL("libGeant5Bench.so", mode=ctypes.RTLD_GLOBAL)
        if a.profile_time:
            benchlib.g5_bench_time_profile(1)
    if (a.slab_walk_mode != "walk" or a.slab_walk_log or a.slab_walk_profile) and not a.slab_walk:
        raise SystemExit("--slab-walk-mode, --slab-walk-log and --slab-walk-profile need --slab-walk")
    if a.slab_walk_jump and (not a.slab_walk or a.slab_walk_mode != "walk" or a.slab_walk_profile or a.slab_walk_log):
        raise SystemExit("--slab-walk-jump needs --slab-walk in mode walk, without --slab-walk-profile or --slab-walk-log")
    if a.slab_walk_profile and a.slab_walk_mode != "walk":
        raise SystemExit("--slab-walk-profile needs --slab-walk-mode walk")
    if a.slab_walk:
        if a.late_defer:
            raise SystemExit("--slab-walk stops the walk at the window; --late-defer is not supported with it")
        if a.slab_walk_log:
            os.makedirs(a.slab_walk_log, exist_ok=True)
        if (a.slab_walk_jump or a.slab_walk_profile) and not hasattr(benchlib, "g5_slab_walk_jump"):
            raise SystemExit("--slab-walk-jump and --slab-walk-profile are not in this plugin (docs/benchmarks/slab_jump.md); "
                             "the measured code is at the tag stop/slab-jump")
        if a.slab_walk_jump:
            benchlib.g5_slab_walk_jump(1)
        if a.slab_walk_profile:
            benchlib.g5_slab_walk_profile(["time", "exact"].index(a.slab_walk_profile) + 1)
        benchlib.g5_slab_walk(int(a.slab_walk != "neutron"), int(a.slab_walk != "gamma"), ctypes.c_double(a.late_limit),
                              ["off", "walk", "shadow", "nudge"].index(a.slab_walk_mode), a.slab_walk_log.encode() if a.slab_walk_log else None)

        def setup_slab_walk(kernel):
            from DDG4 import PhysicsList
            ph = PhysicsList(kernel, "Geant4PhysicsList/G5SlabWalk")
            ph.addPhysicsConstructor(str("G5SlabWalkPhysics"))
            kernel.physicsList().adopt(ph)

        sim.physics.setupUserPhysics(setup_slab_walk)
    if a.electron_trace and not a.electron_manager:
        raise SystemExit("--electron-trace needs --electron-manager")
    if a.electron_programmes and a.electron_manager != "census":
        raise SystemExit("--electron-programmes needs --electron-manager census")
    if a.electron_manager:
        if a.hepem:
            raise SystemExit("--electron-manager and --hepem both replace the tracking of e- and e+")
        if a.electron_trace:
            os.makedirs(a.electron_trace, exist_ok=True)
        if a.electron_programmes:
            os.makedirs(a.electron_programmes, exist_ok=True)
            benchlib.g5_electron_programmes(os.path.abspath(a.electron_programmes).encode())
        benchlib.g5_electron_manager({"stock": 0, "lean": 1, "shadow": 2, "census": 3, "direct": 4}[a.electron_manager], a.electron_trace.encode() if a.electron_trace else None)

        def setup_electron_manager(kernel):
            from DDG4 import PhysicsList
            ph = PhysicsList(kernel, "Geant4PhysicsList/G5ElectronManager")
            ph.addPhysicsConstructor(str("G5ElectronManagerPhysics"))
            kernel.physicsList().adopt(ph)

        sim.physics.setupUserPhysics(setup_electron_manager)
    if a.em_settings and a.slab_check:
        raise SystemExit("--em-settings and --slab-check both need the run action")
    if a.em_settings:
        em, drop, chosen = em_settings(a.em_settings)
        if a.em_settings != "print":
            if a.hepem:
                raise SystemExit("--em-settings was not tested with --hepem")
            if em["cut"] > 0:
                from g4units import mm
                sim.physics.rangecut = em["cut"] * mm
                for key in ("ecal_cut", "hcal_cut"):
                    if key not in a.em_settings:
                        em[key] = em["cut"]
            benchlib.g5_em_settings(em["apply"], ctypes.c_double(em["ecal_cut"]), ctypes.c_double(em["hcal_cut"]), em["msc_type"],
                                    ctypes.c_double(em["msc_factor"]), ctypes.c_double(em["emin"]), em["born"])
            if chosen:
                benchlib.g5_em_drop((ctypes.c_double * 4)(*(drop["born_" + c] for c in ("eb", "ee", "hb", "he"))),
                                    (ctypes.c_double * 4)(*(drop["deep_" + c] for c in ("eb", "ee", "hb", "he"))), ctypes.c_double(drop["factor"]))

            def setup_em_settings(kernel):
                from DDG4 import PhysicsList
                ph = PhysicsList(kernel, "Geant4PhysicsList/G5EmSettings")
                ph.addPhysicsConstructor(str("G5EmSettingsPhysics"))
                kernel.physicsList().adopt(ph)

            sim.physics.setupUserPhysics(setup_em_settings)
        sim.action.run = ("G5EmSettingsRunAction/G5EmSettingsRun", {})
        if em["born"] or chosen:
            sim.action.stack = ("G5EmSettingsStackAction/G5EmSettingsStack", {})
    if a.slab_check:
        sim.action.run = ("G5SlabCheckRunAction/G5SlabCheck", {"Prefix": a.slab_check})
    if (a.zero_field or a.constant_field) and a.zero_field_study:
        raise SystemExit("--zero-field, --constant-field and --zero-field-study replace the integration driver")
    if a.cascade:
        parts = a.cascade.split(",")
        c = {"Dir": parts[0], "RunSeed": a.seed}
        for kv in parts[1:]:
            k, v = kv.split("=", 1)
            if k == "record":
                c["Record"], c["Threshold"] = 1, float(v)
            elif k == "classes":
                c["ClassThresholds"] = v
            elif k == "contig":
                c["ContigSeed"], c["ContigEvents"] = (int(x) for x in v.split(":"))
            else:
                raise SystemExit("--cascade: unknown key " + k)
        os.makedirs(parts[0], exist_ok=True)
        sim.action.run = ("G5CascadeRunAction/G5Cascade", c)
    if a.msc_capture:
        parts = a.msc_capture.split(",")
        c = {"Dir": parts[0], "RunSeed": a.seed}
        for kv in parts[1:]:
            k, v = kv.split("=", 1)
            if k == "record":
                c["Fraction"] = float(v)
            elif k == "window":
                c["Window"] = int(v)
            elif k == "max":
                c["MaxRecords"] = int(v)
            else:
                raise SystemExit("--msc-capture: unknown key " + k)
        os.makedirs(parts[0], exist_ok=True)
        sim.action.run = ("G5MscRunAction/G5Msc", c)
    if a.zero_field or a.constant_field:
        sim.action.run = ("G5ZeroFieldRunAction/G5ZeroField",
                          {"Zero": int(a.zero_field is not None), "Check": int(a.zero_field == "check"),
                           "Constant": {None: 0, "on": 1, "check": 2}[a.constant_field]})
    if a.zero_field_study:
        every, most = (int(v) for v in a.zero_field_study.split(","))
        sim.action.run = ("G5ZeroFieldStudyRunAction/G5ZeroFieldStudy", {"RecordEvery": every, "RecordMax": most})
    if a.kill_calo:
        # First in the stepping sequence. Setting sim.action.step again appends.
        sim.action.step = ("G5KillCaloAction/G5KillCalo", {})
    if a.hit_record:
        # Before the action of --late-limit, which changes the status of the track.
        finish = {None: 0, "visit": 1, "hit": 2}
        for rule in ([None, "visit", "hit"] if a.hit_record_rules else [a.late_finish]):
            out = os.path.abspath(a.hit_record) + ("_" + rule if a.hit_record_rules and rule else "")
            os.makedirs(out, exist_ok=True)
            sim.action.step = ("G5HitRecordAction/G5HitRecord%d" % finish[rule], {"Limit": a.late_limit or 25.5, "OutDir": out, "Finish": finish[rule],
                                **dict(zip(("TraceEvent", "TraceTrack"), (int(v) for v in a.hit_record_trace.split(",")) if a.hit_record_trace else ()))})
    if a.late_limit > 0:
        # The property is in the units of Geant4, in which 1 ns is 1.
        late = {"Limit": a.late_limit, "Defer": int(a.late_defer)}
        sim.action.step = ("G5WindowStepAction/G5WindowStep", dict(late, Finish={None: 0, "visit": 1, "hit": 2}[a.late_finish]))
        sim.action.stack = ("G5WindowStackAction/G5WindowStack", late)
    if a.readout_window > 0 and 0 < a.late_limit < a.readout_window:
        raise SystemExit("--late-limit must not be below --readout-window")
    if (a.invisible_census or a.kill_shadow) and not hasattr(benchlib, "g5_invisible_census_built"):
        raise SystemExit("--invisible-census and --kill-shadow need src/Geant5InvisibleCensus.cpp, which this plugin does not build "
                         "(docs/benchmarks/invisible_subtrees.md); the measured code is at the tag stop/invisible-subtrees")
    if a.kill_shadow:
        # Before the readout window: the particles still have their Geant4 track ids. The marking applies the same window.
        if not a.kill_shadow_out:
            raise SystemExit("--kill-shadow needs --kill-shadow-out")
        os.makedirs(a.kill_shadow_out, exist_ok=True)
        sim.action.stack = ("G5KillShadowStackAction/G5KillShadowStack", {"Table": os.path.abspath(a.kill_shadow), "KillRank": a.kill_shadow_kill_rank})
        sim.action.event = ("G5KillShadowEventAction/G5KillShadowEvent", {"OutDir": os.path.abspath(a.kill_shadow_out), "Mark": a.kill_shadow_mark,
                                                                          "Window": a.readout_window or 25.0})
        sim.action.run = ("G5KillShadowRunAction/G5KillShadowRun", {})
    if a.readout_window > 0 or a.time_output:
        # DDSim adds its output action after these, so it sees the event with the late items removed.
        sim.action.event = ("G5ReadoutAction/G5Readout", {"Window": a.readout_window})
    if a.drop_census:
        # After the readout window, so that the cells are those of the output file.
        if not a.em_settings or a.em_settings == "print":
            raise SystemExit("--drop-census needs --em-settings with the plate regions, for example ecal_cut=0.7")
        out = os.path.abspath(a.drop_census)
        os.makedirs(out, exist_ok=True)
        sim.action.stack = ("G5DropCensusStackAction/G5DropCensusStack", {"EMax": a.drop_census_emax})
        sim.action.track = ("G5DropCensusTrackAction/G5DropCensusTrack", {})
        sim.action.event = ("G5DropCensusEventAction/G5DropCensusEvent", {"OutDir": out})
        sim.action.run = ("G5DropCensusRunAction/G5DropCensusRun", {"OutDir": out})
    if a.invisible_census_dump and not a.invisible_census:
        raise SystemExit("--invisible-census-dump needs --invisible-census")
    if a.invisible_census:
        out = os.path.abspath(a.invisible_census)
        os.makedirs(out, exist_ok=True)
        sim.action.track = ("G5InvisibleTrackAction/G5InvisibleTrack", {"EnergyThreshold": sim.part.minimalKineticEnergy})
        sim.action.step = ("G5InvisibleStepAction/G5InvisibleStep", {})
        sim.action.event = ("G5InvisibleEventAction/G5InvisibleEvent", {})
        sim.action.run = ("G5InvisibleRunAction/G5InvisibleRun", {"OutDir": out, "Dump": int(a.invisible_census_dump),
                                                                   "Window": a.readout_window or 25.0})
    if a.range_census:
        os.makedirs(a.range_census, exist_ok=True)
        sim.action.step = ("G5RangeCensusAction/G5RangeCensus",
                           {"OutDir": os.path.abspath(a.range_census), "RngSampleEvery": a.range_census_rng_every})
    if a.late_observe > 0:
        sim.action.step = ("G5WindowObserveAction/G5WindowObserve", {"Limit": a.late_observe})
    if a.slab_trace:
        os.makedirs(a.slab_trace, exist_ok=True)
        sim.action.step = ("G5SlabTraceAction/G5SlabTrace", {"OutDir": os.path.abspath(a.slab_trace), "SampleEvery": a.slab_trace_every})
    if a.suspend_test:
        sim.action.step = ("G5SuspendTestAction/G5SuspendTest", {"Every": a.suspend_test})
    if a.bench_json:
        sim.action.run = ("G5BenchRunAction/G5Run", {"OutputJson": a.bench_json})
        sim.action.event = ("G5BenchEventAction/G5Event", {})
        if a.profile_steps:
            sim.action.track = ("G5BenchTrackAction/G5Track", {})
            sim.action.step = ("G5BenchStepAction/G5Step", {})
    if a.null_field is not None:
        sim.action.run = ("G5NullFieldRunAction/G5NullField", {"Prefixes": volume_prefixes("--null-field", a.null_field)})
    if a.uniform_field is not None:
        stepper, _, prefixes = a.uniform_field.partition(":")
        if stepper not in ("rk4", "helix", "dopri"):
            raise SystemExit("--uniform-field needs STEPPER:PREFIXES with the stepper rk4, helix or dopri, not " + a.uniform_field)
        sim.action.run = ("G5UniformFieldRunAction/G5UniformField",
                          {"Stepper": stepper, "Prefixes": volume_prefixes("--uniform-field", prefixes),
                           "MinStep": float(sim.field.min_chord_step), "DeltaChord": float(sim.field.delta_chord)})
    if a.census:
        sim.action.run = ("G5CensusRunAction/G5CensusRun", {"OutputJson": os.path.abspath(a.census)})
        sim.action.event = ("G5CensusEventAction/G5CensusEvent", {})
        sim.action.step = ("G5CensusStepAction/G5CensusStep", {})
    if a.tag_log:
        if not a.bench_json:
            raise SystemExit("--tag-log needs --bench-json (the event loop time stamps come from there)")
        os.makedirs(a.tag_log, exist_ok=True)
        tag_dir = os.path.abspath(a.tag_log)
        sim.action.event = [("G5BenchEventAction/G5Event", {}), ("G5TagEventAction/G5TagEvent", {"LogDir": tag_dir})]
        track = [("G5TagTrackAction/G5TagTrack", {})]
        step = [("G5TagStepAction/G5TagStep", {})]
        if a.profile_steps:
            track.insert(0, ("G5BenchTrackAction/G5Track", {}))
            step.insert(0, ("G5BenchStepAction/G5Step", {}))
        # DDSim appends (without duplicates) on every assignment, so the actions set above stay first.
        sim.action.track = track
        sim.action.step = step
    if a.step_dump:
        sim.action.step = ("G5StepDumpAction/G5StepDump", {"Prefix": a.step_dump})
    if a.step_record:
        # --em-settings moves the absorber plates into regions of their own (Geant5EmSettings.cpp): those are calorimeter too
        props = {"Prefix": a.step_record, "Regions": ["ECalBarrelRegion", "ECalEndcapRegion", "HCalBarrelRegion", "HCalEndcapRegion",
                                                      "G5AbsorberECal", "G5AbsorberHCal"]}
        sim.action.track = ("G5StepRecordTrackAction/G5StepRecordTrack", props)
        sim.action.step = ("G5StepRecordStepAction/G5StepRecordStep", props)
    if a.em_stop:
        import ctypes
        ctypes.CDLL("libGeant5Bench.so", mode=ctypes.RTLD_GLOBAL)
        props = {"RetardedTime": a.em_retarded_time,
                 "BankDir": os.path.dirname(os.path.abspath(a.bench_json)) if a.em_bank else ""}
        if a.em_stop == "calo":
            props["Regions"] = calo_regions(a.em_settings)
        sim.action.step = ("G5EmBankStepAction/G5EmBankStep", props)
        sim.action.stack = ("G5EmBankStackAction/G5EmBankStack", props)
    if a.em_source:
        import ctypes
        ctypes.CDLL("libGeant5Bench.so", mode=ctypes.RTLD_GLOBAL)
        sim.action.stack = ("G5EmBankSourceAction/G5EmBankSource",
                            {"File": a.em_source, "PerEvent": a.em_source_per_event, "FirstEvent": a.em_source_first,
                             "OwnerTruth": a.em_owner_truth})
    if a.celeritas:
        import ctypes
        ctypes.CDLL("libCelerPhysics.so", mode=ctypes.RTLD_GLOBAL)

        def setup_celeritas(kernel):
            from DDG4 import PhysicsList
            ph = PhysicsList(kernel, str("CelerPhysics"))
            ph.MaxNumTracks = a.celer_max_tracks
            ph.InitCapacity = a.celer_init_capacity
            ph.IgnoreProcesses = a.celer_ignore if a.celer_ignore is not None else ["CoulombScat"]
            if a.celer_field_map:
                ph.FieldMapFile = a.celer_field_map
                ph.FieldMapType = a.celer_field_type
            if a.celer_region:
                from DDG4 import DetectorConstruction
                ph.Regions = list(a.celer_region)
                dc = DetectorConstruction(kernel, str("CelerRegions/CelerRegions"))
                dc.Regions = list(a.celer_region)
                kernel.detectorConstruction().add(dc)
            kernel.physicsList().adopt(ph)

        sim.physics.setupUserPhysics(setup_celeritas)
        if a.celer_region:
            sim.action.run = ("CelerRegionRun/CelerRegionRun", {})
    return sim


def loaded_libraries():
    """Shared objects mapped into this process, from /proc/self/maps."""
    libs = set()
    with open("/proc/self/maps") as f:
        for line in f:
            parts = line.split()
            if len(parts) >= 6 and parts[5].startswith("/") and ".so" in parts[5]:
                libs.add(parts[5])
    return sorted(libs)


def main(argv=None):
    a = parse_args(argv)
    os.makedirs(os.path.dirname(os.path.abspath(a.output)), exist_ok=True)
    t0 = time.monotonic()
    sim = build(a)
    rc = sim.run()
    wall = time.monotonic() - t0
    libs = loaded_libraries()
    if a.dump_maps:
        with open(a.dump_maps, "w") as f:
            f.write("\n".join(libs) + "\n")
    g4 = sorted({os.path.dirname(p) for p in libs if os.path.basename(p).startswith("libG4processes")})
    dd = sorted({os.path.dirname(p) for p in libs if os.path.basename(p).startswith("libDDG4.so")})
    print("G5_LIBS geant4=%s dd4hep=%s" % (",".join(g4), ",".join(dd)), flush=True)
    if a.em_settings and a.em_settings != "print":
        import ctypes
        ctypes.CDLL("libGeant5Bench.so").g5_em_settings_report()
    # Every log states whether the limit on late tracks acted (bench/window/limit_check.py).
    if a.late_limit > 0:
        import ctypes
        ctypes.CDLL("libGeant5Bench.so").g5_window_report()
    else:
        print("G5_WINDOW off", flush=True)
    if a.readout_window > 0 or a.time_output:
        import ctypes
        ctypes.CDLL("libGeant5Bench.so").g5_readout_report()
    if a.hit_record:
        import ctypes
        ctypes.CDLL("libGeant5Bench.so").g5_hit_record_report()
    if a.late_observe > 0:
        import ctypes
        ctypes.CDLL("libGeant5Bench.so").g5_window_observe_report()
    u = os.times()
    print("G5_DDSIM_DONE rc=%s wall_s=%.3f user_s=%.3f sys_s=%.3f events=%d threads=%d"
          % (rc, wall, u.user, u.system, a.events, a.threads), flush=True)
    return int(rc or 0)


if __name__ == "__main__":
    sys.exit(main())
