#!/usr/bin/env bash
# One node: is the output with --electron-manager lean bit-identical to the same build without it (docs/ideas.md, X25)?
#   electron_identity_node.sh <result dir>
# 1. steps: every e- and e+ step of golden events 0 to 15, one event per process, manager with the stock step against the
#    lean step (--electron-trace, bench/telemetry/compare_steps.py), with the options of the production stack and without
#    any. A single difference ends the job here.
# 2. whole events: 256 golden events without the manager against the lean one, one thread per process, and at 16 x 16 on the
#    DD4hep with a seed per event (bench/gate/bitwise.py).
# G5_PROD_TAR, G5_PROD_MT_TAR: the profile-guided build, and its DD4hep with the seeding patch. Large files stay in /tmp.
res="${1:?result dir}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res"
source "$here/bench/jobs/node_setup.sh"
: "${G5_PLUGIN_PATH:?}"
scr="$(mktemp -d "$G5_SCRATCH/electron.XXXXXX")"; mkdir -p /tmp/g5install
N="${E_EVENTS:-16}"; b=bo-pgo-tls-name; tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
[ -d /tmp/g5install/$b-g4 ] || tar -xf "${G5_PROD_TAR:?}" -C /tmp/g5install || exit 1
[ -d /tmp/g5install/$b-dd4hepmt ] || tar -xf "${G5_PROD_MT_TAR:?}" -C /tmp/g5install || exit 1
ls -d /tmp/g5install/$b-*
export G5_G4_PREFIX=/tmp/g5install/$b-g4 G5_DD4HEP_PREFIX=/tmp/g5install/$b-dd4hep
# Only for the simulation: preloaded into other programs of the image, the Geant4 libraries break them.
preload="$(ls $G5_G4_PREFIX/lib/libG4*.so | paste -sd:):$tbb"
read -r -a opts <<< "${E_OPTIONS:---slab-walk both}"   # of both sides
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; sha256sum "$G5_PLUGIN_PATH"/*.so "$G5_PROD_TAR" "$G5_PROD_MT_TAR"; } | tee "$res/code.txt"

if [ -z "${E_WHOLE_ONLY:-}" ]; then   # E_WHOLE_ONLY=1: the steps of this plugin have been compared by an earlier job
stamp "steps: $N events, two sets of options, two modes"
python3 - "$scr" "$G5_INPUT" "$N" "$here/bench" <<'P' || exit 1
import sys
sys.path.insert(0, sys.argv[4])
import bench
bench.slice_inputs([{"input": sys.argv[2], "skip": i, "events": 1, "tag": "in_%d" % i} for i in range(int(sys.argv[3]))], sys.argv[1])
P
[ -e "$scr/in_0" ] || { mkdir -p "$scr/in_0"; ln -s "$G5_INPUT" "$scr/in_0/input.hepmc3"; }
cat > "$scr/steps.sh" <<'R'
D=$1; N=$2; shift 2
go() { i=$1; tag=$2; shift 2; python3 $G5_REPO/stack/ddsim_golden.py --input $D/in_$i/input.hepmc3 --output $D/${tag}_$i.root --events 1 --threads 1 --seed $((1001 + i)) \
    --electron-trace $D/trace_${tag}_$i "$@" > $D/${tag}_$i.log 2>&1; }
for i in $(seq 0 $((N - 1))); do
    for m in stock lean; do go $i full_$m "$@" --electron-manager $m & go $i plain_$m --electron-manager $m & done
done; wait
for i in $(seq 0 $((N - 1))); do for c in full plain; do
    python3 $G5_REPO/bench/telemetry/compare_steps.py $D/trace_${c}_stock_$i $D/trace_${c}_lean_$i --json $D/steps_${c}_$i.json > /dev/null 2>&1 &
done; done; wait
R
G5_PRELOAD="$preload" inimage bash "$scr/steps.sh" "$scr" "$N" "${opts[@]}"
grep -H "G5_ELECTRON_MANAGER\|G5_ZERO_FIELD\|G5_DDSIM_DONE" "$scr"/*.log | sed "s#$scr/##" > "$res/steps_logs.txt"
python3 - "$scr" "$N" "$res/steps.json" <<'P' || { stamp "STEPS DIFFER OR ARE INCOMPLETE: stop"; grep -h "g5e0\|Traceback" -A4 "$scr"/*.log | head -20; exit 1; }
import json, os, re, sys
d, n, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
tot, ok = {}, True
for c in ("full", "plain"):
    t = tot[c] = {"events": 0, "steps": 0, "differ": {}, "kinds": set()}
    for i in range(n):
        p = "%s/steps_%s_%d.json" % (d, c, i)
        if not os.path.exists(p): ok = False; print("missing", p); continue
        r = json.load(open(p)); ok = ok and r["equal"]; t["events"] += 1
        for f, x in r["files"].items():
            t["steps"] += x["steps"][0]
            if x["steps"][0]: t["kinds"].add(os.path.basename(f).split("_")[0])
            for k, v in x["differ"].items(): t["differ"][k] = t["differ"].get(k, 0) + v
            if "first" in x: print(c, i, f, x["first"])
        for m in ("stock", "lean"):   # the mode that ran is the mode asked for
            log = open("%s/%s_%s_%d.log" % (d, c, m, i)).read()
            if not re.search(r"G5_ELECTRON_MANAGER e- mode=%s " % m, log) or "G5_DDSIM_DONE rc=0" not in log: ok = False; print("not confirmed", c, m, i)
    if t["steps"] == 0 or len(t["kinds"]) != 2: ok = False; print("not both e- and e+ compared", c, sorted(t["kinds"]))
    t["kinds"] = sorted(t["kinds"])
    print(c, json.dumps(t))
json.dump({"equal": ok, "totals": tot}, open(out, "w"), indent=1)
sys.exit(0 if ok else 1)
P
stamp "steps: zero differences"; rm -rf "$scr"/trace_*
[ -z "${E_STEPS_ONLY:-}" ] || exit 0
fi

# E_POOLS: processes and events of the one-thread pools, then processes, threads and events of the others (dry run)
read -r w1 e1 wm tm em <<< "${E_POOLS:-64 4 16 16 16}"
pool() { # pool <tag> <procs> <threads> <events> <bench.py options>
    local t="$1" p="$2" w="$3" n="$4"; shift 4; stamp "pool $t: $p x $w x $n"
    G5_PRELOAD="$preload" bench throughput --input "$G5_INPUT" --result "$res/pool_$t.json" --out-dir "$scr/$t" --procs "$p" --threads "$w" --events-per-proc "$n" \
        --seed 1001 --keep-output "${opts[@]}" "$@" > "$res/pool_$t.log" 2>&1
    (cd "$scr/$t" && grep -H "G5_WINDOW\|G5_NULLFIELD\|G5_SLAB_WALK [gn].*tracks\|G5_ELECTRON_MANAGER\|G5_ZERO_FIELD\|G5_DDSIM_DONE" w*/log.txt) > "$res/logs_$t.txt"
    [ "$(grep -c "G5_DDSIM_DONE rc=0" "$res/logs_$t.txt")" = "$p" ] || { stamp "pool $t: a worker failed"; exit 1; }
    [ "$(grep -c "G5_ELECTRON_MANAGER e- mode=lean" "$res/logs_$t.txt")" = "$([[ "$*" = *electron-manager* ]] && echo "$p" || echo 0)" ] || { stamp "pool $t: manager not as asked"; exit 1; }
    inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep.root | xargs -P 32 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
        && python3 $1/bitwise.py merge "$0"/*/edm4hep.root.fp.json -o "$2"' "$scr/$t" "$here/bench/gate" "$scr/fp_$t.json" \
        && [ -s "$scr/fp_$t.json" ] || { stamp "pool $t: no fingerprint"; exit 1; }
    rm -f "$scr/$t"/*/edm4hep.root
}
lean=(--steering-arg=--electron-manager --steering-arg=lean)
pool one_ref $w1 1 $e1; pool one_lean $w1 1 $e1 "${lean[@]}"
export G5_DD4HEP_PREFIX=/tmp/g5install/$b-dd4hepmt
pool mt_ref $wm $tm $em; pool mt_lean $wm $tm $em "${lean[@]}"
bad=0
for k in one mt; do
    python3 "$here/bench/gate/same_options.py" "$res/logs_${k}_ref.txt" "$res/logs_${k}_lean.txt" --tested electron_manager > "$res/options_$k.txt" 2>&1 \
        || { tail -1 "$res/options_$k.txt"; stamp "$k: NOT COMPARED"; bad=1; continue; }
    inimage python3 "$here/bench/gate/bitwise.py" compare "$scr/fp_${k}_ref.json" "$scr/fp_${k}_lean.json" --json "$res/bitwise_$k.json" > "$res/bitwise_$k.txt" 2>&1 || bad=1
    want=$([ $k = one ] && echo $((w1 * e1)) || echo $((wm * em)))
    python3 -c 'import json,sys; sys.exit(json.load(open(sys.argv[1]))["events_compared"] != int(sys.argv[2]))' "$res/bitwise_$k.json" "$want" || { stamp "$k: not all $want events compared"; bad=1; }
    stamp "$k: events $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["events_compared"])' "$res/bitwise_$k.json") $(tail -1 "$res/bitwise_$k.txt")"
done
stamp "job done"; exit $bad
