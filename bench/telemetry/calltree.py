#!/usr/bin/env python3
"""Call tree, step phases and step context from a frame-pointer perf profile of ddsim.

  perf script -i perf.data --symfs SYMFS --ns -F tid,time,ip,sym,dso --no-inline \\
      | python3 bench/telemetry/calltree.py --plugin-json bench.json --tags TAGDIR \\
            --g4-source GEANT4_SRC --out calltree.json --folded stacks.folded

Every sample is a call stack. The script

- cuts the samples to the event loop (time stamps of the benchmark plugin),
- re-roots each stack at the event loop of Geant4 (G4RunManager::DoEventLoop or the worker
  equivalent); a stack in which no such frame is found is counted as "unanchored",
- builds the call tree with inclusive (total) and exclusive (self) samples per node and a
  flat table of functions (inclusive counts each function once per sample),
- files every sample under a phase of the step or the track, from the frames on its stack
  (rules in PHASES and COMPONENTS below), and under the category of its leaf function
  (bench/perf_classify.py),
- with --tags, joins each sample to the particle and subdetector of the step it falls in,
  through the step context log of bench/plugin (Geant5Telemetry.cpp), by thread id and time.

Function names are demangled and stripped of their argument lists, so overloads merge.
"""
import argparse
import bisect
import collections
import glob
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import perf_classify  # noqa: E402
import costmap  # noqa: E402

ROOT_RX = re.compile(r"^G4(Worker|MT|Task)?RunManager::DoEventLoop$|^G4RunManager::DoEventLoop$|^G4WorkerTaskRunManager::DoWork$")

# Level 1: the phase. The deepest matching frame on the stack decides.
PHASES = [
    (re.compile(r"^G4SteppingManager::DefinePhysicalStepLength$"), "step: GPIL (step length)"),
    (re.compile(r"^G4SteppingManager::InvokeAlongStepDoItProcs$"), "step: AlongStepDoIt"),
    (re.compile(r"^G4SteppingManager::(InvokePostStepDoItProcs|InvokePSDIP)$"), "step: PostStepDoIt"),
    (re.compile(r"^G4SteppingManager::InvokeAtRestDoItProcs$"), "step: AtRestDoIt"),
    # G4VSensitiveDetector::Hit is inline; the first frame below Stepping is ProcessHits.
    (re.compile(r"^G4VSensitiveDetector::Hit$|::ProcessHits$|^dd4hep::sim::Geant4SensDet"),
     "step: sensitive detector and hits"),
    (re.compile(r"::UserSteppingAction$|^dd4hep::sim::Geant4SteppingActionSequence::operator\(\)$"),
     "step: user stepping action"),
    (re.compile(r"^G4SteppingManager::Stepping$"), "step: other"),
    (re.compile(r"^G4SteppingManager::(SetInitialStep|GetProcessNumber)$|^G4ProcessManager::StartTracking$"),
     "track: set-up"),
    (re.compile(r"^G4ProcessManager::EndTracking$"), "track: end"),
    (re.compile(r"::(Pre|Post)UserTrackingAction$|^dd4hep::sim::Geant4TrackingActionSequence::(begin|end)$"),
     "track: user tracking actions"),
    (re.compile(r"^G4TrackingManager::ProcessOneTrack$"), "track: other"),
    (re.compile(r"^G4EventManager::StackTracks$|^G4StackManager::PushOneTrack$"), "event: secondaries stacking"),
    (re.compile(r"^G4StackManager::PopNextTrack$"), "event: next track"),
    (re.compile(r"^G4PrimaryTransformer::"), "event: primaries"),
    (re.compile(r"::(BeginOfEventAction|EndOfEventAction)$"), "event: user event actions"),
    (re.compile(r"^G4EventManager::(DoProcessing|ProcessOneEvent)$"), "event: other"),
    (re.compile(r"::GenerateEvent$|::GeneratePrimaries$"), "event loop: generation and input"),
    (re.compile(r"^G4(Worker|MT|Task)?RunManager::(TerminateOneEvent|AnalyzeEvent|StackPreviousEvent)$"),
     "event loop: end of event"),
]

# Level 2: the component inside the phase. The deepest match decides, except that inside
# field propagation the navigator calls count as part of the field propagation.
FIELD_RX = re.compile(r"^G4PropagatorInField::")
# Inside a hadronic process: cross sections or final-state models.
HAD_RX = re.compile(r"^G4Hadron[A-Za-z]*Process::|^G4HadronicProcess::")
HAD_XS_RX = re.compile(r"CrossSection|XS::|^G4ComponentGG|^G4BGG")
HAD_MODEL_RX = re.compile(r"ApplyYourself|Cascade|Collider|Nuclei|^G4FTF|^G4Precompound|^G4Evaporation|^G4Fermi|"
                          r"^G4Excitation|^G4TheoFS|^G4Lund|^G4Quasi|^G4Nucleon|^G4Bertini|^G4Inucl|^G4ParticleHP|"
                          r"^G4NeutronRadCapture|^G4HadronElastic|^G4ChipsElastic|^G4DiffuseElastic|Model::")
FIELD_EVAL_RX = re.compile(r"GetFieldValue$|^dd4hep::sim::Geant4Field::|OverlayedField|^dd4hep::.*[Ff]ield.*::")
COMPONENTS = [
    (re.compile(r"^G4(Coupled)?Transportation::"), "transportation"),
    (re.compile(r"^G4Navigator::ComputeStep$|^G4Navigator::CheckNextStep$|^G4(Voxel|Normal|Regular|Param|Replica)Navigation::ComputeStep$"),
     "navigation: ComputeStep"),
    (re.compile(r"^G4Navigator::ComputeSafety$|^G4SafetyHelper::|^G4(Voxel|Normal)Navigation::ComputeSafety$|^G4VoxelSafety::"),
     "navigation: safety"),
    (re.compile(r"^G4Navigator::(LocateGlobalPoint|ResetHierarchyAndLocate)"), "navigation: locate"),
    (re.compile(r"^G4VMultipleScattering::|^G4UrbanMscModel::|^G4WentzelVIModel::|^G4GoudsmitSaunderson"),
     "EM: multiple scattering"),
    (re.compile(r"^G4VEnergyLossProcess::"), "EM: energy loss (ionisation, bremsstrahlung)"),
    (re.compile(r"^G4VEmProcess::|^G4GammaGeneralProcess::"), "EM: discrete processes"),
    (re.compile(r"^G4Hadron[A-Za-z]*Process::|^G4HadronicProcess::"), "hadronic: process"),
    (re.compile(r"^G4Decay::|^G4RadioactiveDecay"), "decay"),
    (re.compile(r"^G4Track::|^G4DynamicParticle::|^G4Step::|^G4StepPoint::|^G4ParticleChange"), "track and step bookkeeping"),
    (re.compile(r"^G4ProcessManager::"), "process management"),
    (re.compile(r"^dd4hep::"), "DD4hep"),
    (re.compile(r"^G5(Bench|Tag)|::G5(Bench|Tag)"), "telemetry plugin"),
]


def strip_args(sym):
    """'ns::A<int>::f(double) const' -> 'ns::A<int>::f'."""
    depth = 0
    for i, c in enumerate(sym):
        if c == "<":
            depth += 1
        elif c == ">":
            depth -= 1
        elif c == "(" and depth <= 0 and i > 0:
            if sym[i - 8:i] == "operator" and sym[i:i + 2] == "()":
                continue
            if sym[i - 1] == ")" and sym[i - 9:i - 1] == "operator":
                return sym[:i]
            return sym[:i]
    return sym


def short_dso(dso):
    return os.path.basename(dso) if dso else "?"


def parse_perf_script(stream):
    """Yield (tid, t_ns, [(symbol, dso), ...] innermost first)."""
    head = re.compile(r"^\s*(\d+)\s+(\d+)\.(\d+):")
    frame = re.compile(r"^\s+([0-9a-f]+)\s+(.*)\s+\((.*)\)\s*$")
    tid = t = None
    frames = []
    for line in stream:
        if not line.strip():
            if tid is not None:
                yield tid, t, frames
            tid, frames = None, []
            continue
        if line[0] not in " \t" or (tid is None and head.match(line)):
            m = head.match(line)
            if m:
                if tid is not None:
                    yield tid, t, frames
                tid = int(m.group(1))
                t = int(m.group(2)) * 1000000000 + int(m.group(3).ljust(9, "0")[:9])
                frames = []
            continue
        m = frame.match(line)
        if m:
            ip = m.group(1)
            if len(ip) == 16 and ip[0] == "f":
                continue  # kernel frame: the profile is of user space
            frames.append((m.group(2), m.group(3)))
    if tid is not None:
        yield tid, t, frames


class Node:
    __slots__ = ("name", "dso", "total", "self_", "children")

    def __init__(self, name, dso):
        self.name = name
        self.dso = dso
        self.total = 0
        self.self_ = 0
        self.children = {}


def load_tags(tag_dir):
    """Per thread id: sorted times (ns) and keys; plus names."""
    import array
    particles, volumes = {}, {}
    for nf in glob.glob(os.path.join(tag_dir, "names_*.txt")):
        pid = int(re.search(r"names_(\d+)", nf).group(1))
        with open(nf) as f:
            for line in f:
                kind, i, name = line.rstrip("\n").split(" ", 2)
                (particles if kind == "P" else volumes)[(pid, int(i))] = name
    logs = {}
    for bf in glob.glob(os.path.join(tag_dir, "tags_*_*.bin")):
        m = re.search(r"tags_(\d+)_(\d+)\.bin", bf)
        pid, tid = int(m.group(1)), int(m.group(2))
        words = array.array("q")
        with open(bf, "rb") as f:
            data = f.read()
        words.frombytes(data[:16 * (len(data) // 16)])
        if sys.byteorder != "little":
            words.byteswap()
        ts = words[0::2]
        keys = words[1::2]  # low 32 bits are the key; masked at lookup
        logs[tid] = (pid, ts, keys)
    return logs, particles, volumes


NUCLEUS = re.compile(r"^[A-Z][a-z]?\d+(\[[0-9.]+\])?$")


def particle_class(name):
    g = costmap.particle_group(name)
    if g == "other" and NUCLEUS.match(name):
        return "ion"
    return g


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", default="-", help="perf script output (default stdin)")
    ap.add_argument("--plugin-json", help="bench.json of the run: cuts the samples to the event loop")
    ap.add_argument("--tags", help="step context log directory (--tag-log of stack/ddsim_golden.py)")
    ap.add_argument("--g4-source", required=True, help="Geant4 source tree, for the categories")
    ap.add_argument("--out", required=True)
    ap.add_argument("--folded", help="write folded stacks (flamegraph.pl format) here")
    ap.add_argument("--min-share", type=float, default=2e-4, help="prune tree nodes below this share")
    ap.add_argument("--label", default="")
    a = ap.parse_args()

    cmap = perf_classify.class_map(a.g4_source)
    t_lo = t_hi = None
    if a.plugin_json:
        with open(a.plugin_json) as f:
            pj = json.load(f)
        t_lo = int(pj["first_begin_monotonic_s"] * 1e9)
        t_hi = int(pj["last_end_monotonic_s"] * 1e9)
    logs, pnames, vnames = (load_tags(a.tags) if a.tags else ({}, {}, {}))
    key_cache = {}

    def context(tid, t):
        lg = logs.get(tid)
        if lg is None:
            return None
        pid, ts, keys = lg
        i = bisect.bisect_right(ts, t) - 1
        if i < 0:
            return ("no track", "no track")
        k = keys[i] & 0xffffffff
        ck = (pid, k)
        c = key_cache.get(ck)
        if c is None:
            if k == 0xffffffff:
                c = ("no track", "no track")
            else:
                p = pnames.get((pid, k >> 16), "unknown")
                v = vnames.get((pid, k & 0xffff), "none")
                c = (particle_class(p), costmap.subdetector(v))
            key_cache[ck] = c
        return c

    root = Node("event loop", "")
    unanchored = Node("[no event-loop frame]", "")
    funcs_incl = collections.Counter()
    funcs_self = collections.Counter()
    func_dso = {}
    cats = collections.Counter()
    phase = collections.Counter()
    phase_comp = collections.Counter()
    by_ctx = collections.Counter()          # (particle, subdetector, phase)
    by_ctx_comp = collections.Counter()     # (particle, subdetector, "phase | component")
    leaf_cat_by_phase = collections.Counter()
    folded = collections.Counter()
    n_all = n_win = n_anch = n_tagged = 0
    threads = collections.Counter()
    sym_cache = {}
    stream = sys.stdin if a.input == "-" else open(a.input, errors="replace")
    for tid, t, frames in parse_perf_script(stream):
        n_all += 1
        if t_lo is not None and not (t_lo <= t <= t_hi):
            continue
        if not frames:
            continue
        n_win += 1
        names = []
        for sym, dso in frames:
            k = (sym, dso)
            v = sym_cache.get(k)
            if v is None:
                v = (strip_args(sym) if sym != "[unknown]" else "[unknown " + short_dso(dso) + "]", short_dso(dso))
                sym_cache[k] = v
            names.append(v)
        names.reverse()  # outermost first
        r = None
        for i, (nm, _d) in enumerate(names):
            if ROOT_RX.match(nm):
                r = i
                break
        leaf_sym, leaf_dso = frames[0]
        cat = perf_classify.classify(leaf_dso, leaf_sym, cmap)
        cats[cat] += 1
        if r is None:
            node = unanchored
            node.total += 1
            nm, d = names[-1]
            c = node.children.get(nm)
            if c is None:
                c = node.children[nm] = Node(nm, d)
            c.total += 1
            c.self_ += 1
            phase["unanchored"] += 1
            phase_comp[("unanchored", cat)] += 1
            continue
        n_anch += 1
        threads[tid] += 1
        stack = names[r + 1:]
        node = root
        node.total += 1
        seen = set()
        for nm, d in stack:
            c = node.children.get(nm)
            if c is None:
                c = node.children[nm] = Node(nm, d)
            c.total += 1
            node = c
            if nm not in seen:
                funcs_incl[nm] += 1
                seen.add(nm)
                func_dso.setdefault(nm, d)
        node.self_ += 1
        leaf = stack[-1][0] if stack else "event loop"
        funcs_self[leaf] += 1
        if a.folded:
            folded[";".join(n for n, _ in stack) or "event loop"] += 1
        # phase: deepest level-1 match
        ph = "event loop: other"
        pi = -1
        for i in range(len(stack) - 1, -1, -1):
            nm = stack[i][0]
            hit = None
            for rx, lab in PHASES:
                if rx.search(nm):
                    hit = lab
                    break
            if hit:
                ph, pi = hit, i
                break
        comp = None
        in_field = in_had = False
        for nm, _d in stack[pi + 1:]:
            if in_had:
                # once inside a final-state model, cross sections it computes belong to the model;
                # a cross-section class (for example G4NucleonNuclearCrossSection) is never a model
                if HAD_MODEL_RX.search(nm) and not HAD_XS_RX.search(nm):
                    comp = "hadronic: final-state models"
                elif HAD_XS_RX.search(nm) and comp != "hadronic: final-state models":
                    comp = "hadronic: cross sections"
                continue
            if HAD_RX.match(nm):
                in_had = True
                comp = "hadronic: process"
                continue
            if FIELD_RX.match(nm):
                in_field = True
                comp = "field propagation: integration"
                continue
            if in_field:
                if FIELD_EVAL_RX.search(nm):
                    comp = "field propagation: field evaluation"
                elif nm.startswith("G4Navigator::") or "Navigation::" in nm:
                    comp = "field propagation: navigation"
                continue
            for rx, lab in COMPONENTS:
                if rx.search(nm):
                    comp = lab
                    break
        if comp is None or comp == "transportation":
            comp = (comp + ": other" if comp else "other: " + cat)
        phase[ph] += 1
        phase_comp[(ph, comp)] += 1
        leaf_cat_by_phase[(ph, cat)] += 1
        ctx = context(tid, t) if logs else None
        if ctx is not None:
            n_tagged += 1
            by_ctx[(ctx[0], ctx[1], ph)] += 1
            by_ctx_comp[(ctx[0], ctx[1], ph + " | " + comp)] += 1

    def prune(node, total, depth=0):
        out = {"name": node.name, "dso": node.dso, "value": node.total, "self": node.self_,
               "category": perf_classify.classify(node.dso, node.name, cmap) if node.dso else ""}
        kids = sorted(node.children.values(), key=lambda c: -c.total)
        keep = [c for c in kids if c.total >= a.min_share * total]
        rest = sum(c.total for c in kids if c.total < a.min_share * total)
        ch = [prune(c, total, depth + 1) for c in keep]
        if rest:
            ch.append({"name": "[smaller]", "dso": "", "value": rest, "self": rest, "category": "", "children": []})
        out["children"] = ch
        return out

    tot = max(1, n_win)
    anch = max(1, n_anch)

    def share(c, d):
        return round(c / d, 6)

    def agg(keyf, ncomp=12):
        acc = collections.defaultdict(collections.Counter)
        accc = collections.defaultdict(collections.Counter)
        for (p, s, ph), c in by_ctx.items():
            acc[keyf(p, s)][ph] += c
        for (p, s, pc), c in by_ctx_comp.items():
            accc[keyf(p, s)][pc] += c
        rows = []
        for k, phs in acc.items():
            n = sum(phs.values())
            rows.append({"key": k, "samples": n, "share": share(n, max(1, n_tagged)),
                         "phases": {ph: share(c, n) for ph, c in phs.most_common()},
                         "components": {pc: share(c, n) for pc, c in accc[k].most_common(ncomp)}})
        return sorted(rows, key=lambda r: -r["samples"])

    res = {
        "schema": "geant5-calltree/1",
        "label": a.label,
        "samples_read": n_all,
        "samples_in_event_loop": n_win,
        "samples_anchored": n_anch,
        "anchored_share": share(n_anch, tot),
        "samples_with_context": n_tagged,
        "threads": len(threads),
        "event_loop_window_ns": [t_lo, t_hi],
        "tree": prune(root, anch),
        "unanchored": prune(unanchored, tot),
        "functions": [{"function": f, "dso": func_dso.get(f, ""), "inclusive": share(c, anch),
                       "exclusive": share(funcs_self.get(f, 0), anch)}
                      for f, c in funcs_incl.most_common(400)],
        "functions_by_exclusive": [{"function": f, "dso": func_dso.get(f, ""), "exclusive": share(c, anch)}
                                   for f, c in funcs_self.most_common(200)],
        "leaf_categories": [{"category": k, "share": share(v, tot)} for k, v in cats.most_common()],
        "phases": [{"phase": k, "share": share(v, tot)} for k, v in phase.most_common()],
        "phase_components": [{"phase": k[0], "component": k[1], "share": share(v, tot)}
                             for k, v in phase_comp.most_common()],
        "phase_leaf_categories": [{"phase": k[0], "category": k[1], "share": share(v, tot)}
                                  for k, v in leaf_cat_by_phase.most_common(300)],
    }
    if logs:
        res["by_particle"] = agg(lambda p, s: p)
        res["by_subdetector"] = agg(lambda p, s: s)
        res["by_particle_subdetector"] = agg(lambda p, s: p + " | " + s)[:60]
        res["context_note"] = ("shares of the samples that were joined to a step context; phases inside each row "
                               "are shares of that row")
    with open(a.out, "w") as f:
        json.dump(res, f, indent=1)
    if a.folded:
        with open(a.folded, "w") as f:
            for k, v in folded.most_common():
                f.write("%s %d\n" % (k, v))
    print("samples %d, in loop %d, anchored %.1f%%, with context %d" % (n_all, n_win, 100 * n_anch / tot, n_tagged))
    for r in res["phases"]:
        print("%6.2f%%  %s" % (100 * r["share"], r["phase"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
