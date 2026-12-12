#!/usr/bin/env bash
# One node: tests of the step-by-step replay of e- and e+ (--electron-trace, bench/telemetry/compare_steps.py), before a specialised
# step is compared with it (docs/benchmarks/step_parts.md).
#   trace_tests_node.sh <result dir>
# T_EVENTS golden events, one event per one-thread process, the official options, five arms:
#   a, b     the lean step twice (b adds T_B_OPTS, for example --electron-manager direct): every record has to be equal
#   energy   G5_TRACE_FAULT=energy:<T_FAULT_STEP>: the kinetic energy one ulp up after that e- step (or the first after it where possible)
#   random   one extra random number at that step
#   lambda   the interaction lengths left of a discrete process one ulp up at that step
# Each fault has to print that it took place, and the replay has to refuse it at exactly that step of the e- file. The e+ file is
# not checked in the fault arms: what changes in one particle shifts the steps of the other.
# The coverage of arm a (G5_TRACE_COVERAGE) counts the cases a replay has to reach.
# G5_G4_PREFIX, G5_DD4HEP_PREFIX, G5_PRELOAD, G5_PLUGIN_PATH: the build and plugin. Traces stay in /tmp.
res="${1:?result dir}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res"
export G5_REPO_DIR="$here"; source "$here/bench/jobs/node_setup.sh"
: "${G5_PLUGIN_PATH:?}" "${G5_G4_PREFIX:?}" "${G5_DD4HEP_PREFIX:?}" "${G5_PRELOAD:?}" "${G5_INPUT:?}"
scr="$(mktemp -d "$G5_SCRATCH/trace.XXXXXX")"; N="${T_EVENTS:-24}"; K="${T_FAULT_STEP:-20000}"
opts=(--slab-walk both --electron-manager lean --zero-field on --constant-field on --late-limit 25.5 --readout-window 25 --late-finish hit
      --em-settings deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3)
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; sha256sum "$G5_PLUGIN_PATH"/*.so; echo "events=$N fault_step=$K options=${opts[*]} arm_b_adds=${T_B_OPTS:-}"; } > "$res/code.txt"
python3 - "$scr" "$G5_INPUT" "$N" "$here/bench" <<'P' || exit 1
import sys
sys.path.insert(0, sys.argv[4])
import bench
bench.slice_inputs([{"input": sys.argv[2], "skip": i, "events": 1, "tag": "in_%d" % i} for i in range(int(sys.argv[3]))], sys.argv[1])
P
[ -e "$scr/in_0" ] || { mkdir -p "$scr/in_0"; ln -s "$G5_INPUT" "$scr/in_0/input.hepmc3"; }   # slice_inputs leaves out the first
cat > "$scr/run.sh" <<'R'
D=$1; N=$2; K=$3; read -r -a B <<< "$4"; shift 4
go() { local i=$1 arm=$2 f=$3; shift 3; G5_TRACE_FAULT=$f python3 $G5_REPO/stack/ddsim_golden.py --input $D/in_$i/input.hepmc3 --output $D/${arm}_$i.root \
    --events 1 --threads 1 --seed $((1001 + i)) --electron-trace $D/trace_${arm}_$i "$@" > $D/${arm}_$i.log 2>&1; rm -f $D/${arm}_$i.root; }
for i in $(seq 0 $((N - 1))); do
    go $i a "" "$@" & go $i b "" "$@" "${B[@]}" & go $i energy energy:$K "$@" & go $i random random:$K "$@" & go $i lambda lambda:$K "$@" &
done; wait
for i in $(seq 0 $((N - 1))); do for arm in b energy random lambda; do
    python3 $G5_REPO/bench/telemetry/compare_steps.py $D/trace_a_$i $D/trace_${arm}_$i --json $D/cmp_${arm}_$i.json > /dev/null 2>&1 &
done; done; wait
R
stamp "traces: $N events, five arms"
inimage bash "$scr/run.sh" "$scr" "$N" "$K" "${T_B_OPTS:-}" "${opts[@]}"
grep -H "G5_ELECTRON_MANAGER\|G5_TRACE\|G5_DDSIM_DONE\|G5_EM_DROP\|G5_CONSTANT_FIELD mode\|G5_SLAB_WALK [gn]" "$scr"/*.log | sed "s#$scr/##" > "$res/logs.txt"
for f in "$scr"/a_0.log "$scr"/energy_0.log; do echo "== $f"; tail -15 "$f"; done > "$res/log_tails.txt" 2>&1
python3 - "$scr" "$N" "$K" "$res/trace_tests.json" <<'P'
import json, os, re, sys
d, n, k, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
r = {"events": n, "fault_step": k, "arms": {}, "coverage": {}, "problems": []}
for i in range(n):
    log = open("%s/a_%d.log" % (d, i)).read()
    if "G5_DDSIM_DONE rc=0" not in log: r["problems"].append("arm a event %d did not finish" % i)
    for m in re.finditer(r"G5_TRACE_COVERAGE (.*)", log):
        for kv in m.group(1).split():
            a, b = kv.split("="); r["coverage"][a] = r["coverage"].get(a, 0) + int(b)
for arm in ("b", "energy", "random", "lambda"):
    s = r["arms"][arm] = {"equal": 0, "refused_at_fault": 0, "refused_elsewhere": 0, "faults_printed": 0, "fault_had_effect": 0, "no_fault_possible": 0,
                          "events_without_fault": 0, "missing": 0}
    for i in range(n):
        log = open("%s/%s_%d.log" % (d, arm, i)).read()
        if "G5_DDSIM_DONE rc=0" not in log: r["problems"].append("arm %s event %d did not finish" % (arm, i))
        s["no_fault_possible"] += len(re.findall(r"G5_TRACE_FAULT \w+ step=\d+ particle=\S+ none", log))
        f = [x for x in re.findall(r"G5_TRACE_FAULT (\w+) step=(\d+) particle=(\S+) (.*)", log) if not x[3].startswith("none")]
        s["faults_printed"] += len(f)
        faulted = {}
        for kind, st, part, rest in f:
            if kind != arm or int(st) < k or (kind != "lambda" and int(st) != k): r["problems"].append("arm %s event %d: fault %s at step %s" % (arm, i, kind, st))
            v = dict(x.split("=") for x in rest.split() if "=" in x)
            s["fault_had_effect"] += (v["before"] != v["after"]) if kind in ("energy", "lambda") else v.get("engine_changed") == "1"
            if part == "e-": faulted["electron_0.bin"] = int(st)
        if arm != "b" and not faulted: s["events_without_fault"] += 1
        p = "%s/cmp_%s_%d.json" % (d, arm, i)
        if not os.path.exists(p): s["missing"] += 1; continue
        c = json.load(open(p))
        if arm == "b":   # every step of both runs is in the traces, and arm b ran the step it was asked to
            la = open("%s/a_%d.log" % (d, i)).read()
            for part, pre in (("e-", "electron_"), ("e+", "positron_")):
                want = [int(re.search(r"G5_ELECTRON_MANAGER %s mode=\w+ .*?steps=(\d+)" % re.escape(part), x).group(1)) for x in (la, log)]
                got = [sum(e["steps"][j] for nm, e in c["files"].items() if nm.startswith(pre)) for j in (0, 1)]
                if got != want: r["problems"].append("event %d %s: %s steps in the traces, %s in the logs" % (i, part, got, want))
            if "direct" in os.environ.get("T_B_OPTS", "") and not re.search(r"direct_steps=[1-9]", log): r["problems"].append("event %d: no direct step" % i)
        if c["equal"] and not faulted: s["equal"] += 1; continue
        # the e- file of the faulted thread has to differ first at the step of the fault; the e+ file may differ anywhere after it,
        # because a random number or a secondary of the changed step shifts what follows, and the two files have no common order
        good = bool(faulted)
        for name, st in faulted.items():
            e = c["files"].get(name, {})
            good &= "first" in e and e["first"]["index"] == st - 1
        s["refused_at_fault" if good else "refused_elsewhere"] += 1
ok = not r["problems"]
ok &= r["arms"]["b"]["equal"] == n
for arm in ("energy", "random", "lambda"):
    s = r["arms"][arm]
    ok &= s["refused_at_fault"] == n and s["events_without_fault"] == 0 and s["fault_had_effect"] == s["faults_printed"]
need = ["positron", "at_rest", "annihilation", "crossed_100MeV", "boundary", "eBrem", "eIoni", "msc", "with_secondaries"]
r["not_reached"] = [c for c in need + ["world_exit", "user_limits"] if r["coverage"].get(c, 0) == 0]
ok &= not [c for c in need if r["coverage"].get(c, 0) == 0]
r["passed"] = bool(ok)
json.dump(r, open(out, "w"), indent=1)
print(json.dumps(r["arms"]), json.dumps(r["coverage"]), "not reached:", r["not_reached"], "problems:", r["problems"][:5])
print("TRACE TESTS PASSED" if ok else "TRACE TESTS FAILED")
sys.exit(0 if ok else 1)
P
rc=$?; stamp "trace tests rc=$rc"; exit $rc
