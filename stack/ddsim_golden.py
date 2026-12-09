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
  --profile-steps       also attach the stepping and tracking profiler (slows the run)
  --tag-log DIR         write the step context log for the call-graph profile (bench/telemetry)
  --kill-calo           kill test (issue 1): stop every track entering the ECal or HCal envelope
  --suspend-test N      suspend every N-th secondary track once (test of the truth handler with resumed tracks)
Other test modes:
  --gun PARTICLE        particle gun in place of the HepMC3 input (single-particle battery)
"""
import argparse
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
    ap.add_argument("--tag-log", default=None, help="directory for the step context log of bench/telemetry")
    ap.add_argument("--kill-calo", action="store_true",
                    help="stop every track that enters a calorimeter envelope (G5KillCaloAction of bench/plugin)")
    ap.add_argument("--suspend-test", type=int, default=0, metavar="N",
                    help="test of truth bookkeeping: suspend every N-th secondary track once with fSuspendAndWait "
                         "(G5SuspendTestAction of bench/plugin); not a physics run")
    ap.add_argument("--gun", default=None, help="particle name, for example e-, gamma, pi+, neutron, mu-, geantino")
    ap.add_argument("--gun-energy", type=float, default=10.0, help="GeV")
    ap.add_argument("--gun-eta", type=float, nargs=2, default=[-3.0, 3.0], metavar=("MIN", "MAX"))
    ap.add_argument("--gun-multiplicity", type=int, default=1)
    ap.add_argument("--dump-maps", default=None, help="write the list of loaded shared objects to this file")
    ap.add_argument("--ui", action="append", default=[], help="extra Geant4 UI command at configure time")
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
    return ap.parse_args(argv)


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

    sim.printLevel = a.print_level
    sim.ui.commandsConfigure = ["/run/verbose 0", "/event/verbose 0", "/tracking/verbose 0"] + list(a.ui)

    if a.bench_json or a.kill_calo or a.suspend_test:
        # Load the plugin library here, in the main thread. Left to the plugin service, the
        # first load happens inside the worker threads and the run can hang before the
        # first event.
        import ctypes
        ctypes.CDLL("libGeant5Bench.so", mode=ctypes.RTLD_GLOBAL)
    if a.kill_calo:
        # First in the stepping sequence. Setting sim.action.step again appends.
        sim.action.step = ("G5KillCaloAction/G5KillCalo", {})
    if a.suspend_test:
        sim.action.step = ("G5SuspendTestAction/G5SuspendTest", {"Every": a.suspend_test})
    if a.bench_json:
        sim.action.run = ("G5BenchRunAction/G5Run", {"OutputJson": a.bench_json})
        sim.action.event = ("G5BenchEventAction/G5Event", {})
        if a.profile_steps:
            sim.action.track = ("G5BenchTrackAction/G5Track", {})
            sim.action.step = ("G5BenchStepAction/G5Step", {})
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
    if a.em_stop:
        import ctypes
        ctypes.CDLL("libGeant5Bench.so", mode=ctypes.RTLD_GLOBAL)
        props = {"RetardedTime": a.em_retarded_time,
                 "BankDir": os.path.dirname(os.path.abspath(a.bench_json)) if a.em_bank else ""}
        if a.em_stop == "calo":
            props["Regions"] = ["ECalBarrelRegion", "ECalEndcapRegion", "HCalBarrelRegion", "HCalEndcapRegion"]
        sim.action.step = ("G5EmBankStepAction/G5EmBankStep", props)
        sim.action.stack = ("G5EmBankStackAction/G5EmBankStack", props)
    if a.em_source:
        import ctypes
        ctypes.CDLL("libGeant5Bench.so", mode=ctypes.RTLD_GLOBAL)
        sim.action.stack = ("G5EmBankSourceAction/G5EmBankSource",
                            {"File": a.em_source, "PerEvent": a.em_source_per_event, "FirstEvent": a.em_source_first})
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
    u = os.times()
    print("G5_DDSIM_DONE rc=%s wall_s=%.3f user_s=%.3f sys_s=%.3f events=%d threads=%d"
          % (rc, wall, u.user, u.system, a.events, a.threads), flush=True)
    return int(rc or 0)


if __name__ == "__main__":
    sys.exit(main())
