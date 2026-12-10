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
Time limit for the readout window of decision 0010 (off by default):
  --late-limit NS       stop every track past this retarded time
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
    ap.add_argument("--late-limit", type=float, default=0.0, metavar="NS",
                    help="stop every track whose retarded time t - |x|/c is past this (G5WindowStepAction and "
                         "G5WindowStackAction of bench/plugin; docs/benchmarks/readout_window.md)")
    ap.add_argument("--slab-walk", choices=["gamma", "neutron", "both"], default=None,
                    help="photons and/or neutrons cross the ECal slabs without a Geant4 step per plane "
                         "(G5SlabWalkPhysics of bench/plugin; docs/benchmarks/integrate_out.md)")
    ap.add_argument("--slab-walk-mode", choices=["walk", "off", "shadow", "nudge", "nudge-flight"], default="walk",
                    help="tests of --slab-walk with the same tracking manager and stock transport: no walk (off), every walk "
                         "predicted and compared with the stock run (shadow), track starts shifted by a rounding error (nudge), every flight shifted by 8 of them (nudge-flight)")
    ap.add_argument("--slab-walk-log", default=None, metavar="DIR",
                    help="test of --slab-walk: write every interaction point and the state of the random engine")
    ap.add_argument("--range-census", default=None, metavar="DIR",
                    help="shadow census of electron range rejection and of random numbers at neutral boundary steps "
                         "(G5RangeCensusAction of bench/plugin)")
    ap.add_argument("--range-census-rng-every", type=int, default=16, metavar="N",
                    help="with --range-census: check the random engine for every N-th neutral track id")
    ap.add_argument("--late-defer", action="store_true",
                    help="test mode of --late-limit: track those tracks after all others instead of stopping them")
    ap.add_argument("--suspend-test", type=int, default=0, metavar="N",
                    help="test of truth bookkeeping: suspend every N-th secondary track once with fSuspendAndWait "
                         "(G5SuspendTestAction of bench/plugin); not a physics run")
    ap.add_argument("--gun", default=None, help="particle name, for example e-, gamma, pi+, neutron, mu-, geantino")
    ap.add_argument("--gun-energy", type=float, default=10.0, help="GeV")
    ap.add_argument("--gun-eta", type=float, nargs=2, default=[-3.0, 3.0], metavar=("MIN", "MAX"))
    ap.add_argument("--gun-multiplicity", type=int, default=1)
    ap.add_argument("--dump-maps", default=None, help="write the list of loaded shared objects to this file")
    ap.add_argument("--ui", action="append", default=[], help="extra Geant4 UI command at configure time")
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

    if a.late_defer and not a.late_limit > 0:
        raise SystemExit("--late-defer needs --late-limit")
    if a.bench_json or a.kill_calo or a.suspend_test or a.late_limit > 0 or a.slab_walk or a.range_census:
        # Load the plugin library here, in the main thread. Left to the plugin service, the
        # first load happens inside the worker threads and the run can hang before the
        # first event.
        import ctypes
        benchlib = ctypes.CDLL("libGeant5Bench.so", mode=ctypes.RTLD_GLOBAL)
    if (a.slab_walk_mode != "walk" or a.slab_walk_log) and not a.slab_walk:
        raise SystemExit("--slab-walk-mode and --slab-walk-log need --slab-walk")
    if a.slab_walk:
        if a.late_defer:
            raise SystemExit("--slab-walk stops the walk at the window; --late-defer is not supported with it")
        if a.slab_walk_log:
            os.makedirs(a.slab_walk_log, exist_ok=True)
        benchlib.g5_slab_walk(int(a.slab_walk != "neutron"), int(a.slab_walk != "gamma"), ctypes.c_double(a.late_limit),
                              ["off", "walk", "shadow", "nudge", "nudge-flight"].index(a.slab_walk_mode), a.slab_walk_log.encode() if a.slab_walk_log else None)

        def setup_slab_walk(kernel):
            from DDG4 import PhysicsList
            ph = PhysicsList(kernel, "Geant4PhysicsList/G5SlabWalk")
            ph.addPhysicsConstructor(str("G5SlabWalkPhysics"))
            kernel.physicsList().adopt(ph)

        sim.physics.setupUserPhysics(setup_slab_walk)
    if a.kill_calo:
        # First in the stepping sequence. Setting sim.action.step again appends.
        sim.action.step = ("G5KillCaloAction/G5KillCalo", {})
    if a.late_limit > 0:
        # The property is in the units of Geant4, in which 1 ns is 1.
        late = {"Limit": a.late_limit, "Defer": int(a.late_defer)}
        sim.action.step = ("G5WindowStepAction/G5WindowStep", late)
        sim.action.stack = ("G5WindowStackAction/G5WindowStack", late)
    if a.range_census:
        os.makedirs(a.range_census, exist_ok=True)
        sim.action.step = ("G5RangeCensusAction/G5RangeCensus",
                           {"OutDir": os.path.abspath(a.range_census), "RngSampleEvery": a.range_census_rng_every})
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
