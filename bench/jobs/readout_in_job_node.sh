#!/usr/bin/env bash
# One node of the test of the readout window inside the Geant4 job (docs/benchmarks/readout_window.md).
#   bench/jobs/readout_in_job_node.sh <result dir> <steps> [ab|ba]     steps: limit, nolimit, long, separated by commas
#
# limit, nolimit   golden events 0 to 255 with and without the 25.5 ns limit. The run without the window is followed by
#        bench/window/readout_window, and the result has to be bit-identical to the run that applies the window itself
#        (bench/gate/bitwise.py: every stored field, the order of hits and contributions included). Once with
#        one-thread processes and once with 16 processes of 16 threads on the seeding patch. Then the tool runs on the
#        windowed file: nothing may change.
# long   the long run of the ledger convention at 16 x 16 with the limit and the slab walk, without (a) and with (b)
#        the window, one after the other in the order given. The time in the output action is in counts_longrun_*.txt.
# G5_IN_JOB_STACK=pgo-tlsp-name-tracks: the same on the DD4hep with the track arrays of idea X19.
# Geant4 output stays in /tmp of the node. G5_WINDOW_BIN is the readout_window binary. It and G5_PLUGIN_PATH have to lie
# below a directory of G5_EXTRA_MOUNTS, because G5_SCRATCH is set to /tmp here.
set -uo pipefail
res="${1:?result dir}"; steps="${2:?limit, nolimit or long}"; order="${3:-ab}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
: "${G5_WINDOW_BIN:?path of the readout_window binary}"
export G5_SCRATCH="/tmp/g5readout"; mkdir -p "$G5_SCRATCH" "$res"
out="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}"
stack="${G5_IN_JOB_STACK:-pgo-tlsp-name}"
a=$stack-tbbmalloc-w25-walk
source "$here/node_setup.sh"

failed=0
bad() { stamp "FAILED: $*"; failed=1; }

same() {  # same <reference pool> <in-job pool> <label> <limit, 0 for none> <result dir of the runs>: the pools hold one directory per worker
    local t="$out/tool_$3"
    [ -e "$t" ] && { bad "$t exists"; return; }
    mkdir -p "$t"; rm -f "$res/$3"_{tool,twice,job}.json
    inimage bash -c '
        set -euo pipefail
        ls "$0" | grep "^w" > $2/workers; ls "$1" | grep "^w" | cmp - $2/workers
        xargs -P 32 -I{} sh -c "
            mkdir -p $2/{} && $3 $0/{}/edm4hep.root $2/{}/edm4hep.root --stats $2/{}/stats.json > /dev/null &&
            $3 $1/{}/edm4hep.root $2/{}/twice.root > /dev/null &&
            python3 $4/bitwise.py fingerprint $2/{}/edm4hep.root -o $2/{}/tool.json > /dev/null &&
            python3 $4/bitwise.py fingerprint $2/{}/twice.root -o $2/{}/twice.json > /dev/null &&
            python3 $4/bitwise.py fingerprint $1/{}/edm4hep.root -o $2/{}/job.json > /dev/null" < $2/workers
        for k in tool twice job; do python3 $4/bitwise.py merge $(sed "s|.*|$2/&/$k.json|" $2/workers) -o $5_$k.json; done
        rc=0
        echo "== $6: Geant4 and the tool against the window in the job"; python3 $4/bitwise.py compare $5_tool.json $5_job.json --json $5_tool_vs_job.json || rc=1
        echo "== $6: the tool once more on the file of the job"; python3 $4/bitwise.py compare $5_job.json $5_twice.json || rc=1
        exit $rc' "$1" "$2" "$t" "$G5_WINDOW_BIN" "$G5_REPO_DIR/bench/gate" "$res/$3" "$3" > "$res/same_$3.txt" 2>&1 || bad "$3 is not bit-identical, see same_$3.txt"
    cat "$res/same_$3.txt"
    # All 256 events have to be there, and every worker has to have run with the window and the limit of its label.
    python3 - "$res/$3" "$5/counts_$(basename "$1").txt" "$5/counts_$(basename "$2").txt" "$4" <<'PY' || bad "$3: events or settings"
import json, re, sys
res, ref, cand, limit = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
prints = [json.load(open("%s_%s.json" % (res, k))) for k in ("tool", "job", "twice")]
for p in prints:
    assert sorted(int(e.split(":")[1]) for e in p["events"]) == list(range(256)), "not events 0 to 255"
    assert p["collections"].keys() == prints[0]["collections"].keys(), "other collections"
    assert not any(p["duplicate_copies_differing_by_collection"].values()), "two copies of an event differ"
for counts, window in ((ref, None), (cand, "25")):
    text = open(counts).read()
    workers = set(re.findall(r"^(w[0-9]+)/", text, re.M))
    limits = re.findall(r"^(w[0-9]+)/\S*:G5_WINDOW (?:limit_ns=([0-9.]+)|off)", text, re.M)
    windows = re.findall(r"^(w[0-9]+)/\S*:G5_READOUT window_ns=([0-9.]+)", text, re.M)
    assert len(workers) == len(limits) in (16, 32) and all(float(v or 0) == limit for _, v in limits), "limit in " + counts
    assert len(windows) == (len(workers) if window else 0) and all(v == window for _, v in windows), "window in " + counts
print("settings as labelled, events 0 to 255, %d collections" % len(prints[0]["collections"]))
PY
    cat "$t"/*/stats.json > "$res/$3_tool_stats.jsonl"
    stat -c '%s %n' "$1"/*/edm4hep.root "$2"/*/edm4hep.root "$t"/*/edm4hep.root > "$res/$3_bytes.txt"
}

for lab in limit nolimit; do
    [[ ",$steps," == *,$lab,* ]] || continue
    pair="$a"; [ "$lab" = limit ] || pair=$stack-tbbmalloc-walk
    G5_MT_GATE=1 G5_MT_THREADS=16 G5_KEEP_GATE_OUTPUT=1 G5_RES_SUFFIX="gate_$lab" \
        "$here/buildopt_role.sh" "build:$pair,$pair-in25" "$res" > "$res/gate_$lab.log" 2>&1
    rc=$?; stamp "gate $lab rc=$rc"; [ $rc = 0 ] || bad "gate $lab"
    for m in gate mt; do same "$out/build-gate_$lab/${m}_$pair" "$out/build-gate_$lab/${m}_$pair-in25" "${lab}_$m" "$([ "$lab" = limit ] && echo 25.5 || echo 0)" "$res/build-gate_$lab"; done
done
if [[ ",$steps," == *,long,* ]]; then
    [ "$order" = ba ] && list="$a-in25 $a" || list="$a $a-in25"
    for v in $list; do
        G5_LONGRUN_OF="$v" G5_LAYOUT=16x16 G5_TIME_OUTPUT=1 G5_RES_SUFFIX="long_$v" "$here/buildopt_role.sh" "build:$v" "$res" > "$res/long_$v.log" 2>&1
        rc=$?; stamp "long run $v rc=$rc"; [ $rc = 0 ] || bad "long run $v"
    done
fi
stamp "node done, failed=$failed"
exit $failed
