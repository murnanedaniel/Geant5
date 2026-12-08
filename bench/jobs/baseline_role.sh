#!/usr/bin/env bash
# One node of the baseline job. Usage: baseline_role.sh <role> <result dir>
# Roles: throughput, threads, packing, costmap. Each role fills one node for about an hour.
role="${1:?role}"
res="${2:?result dir}"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
scr="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/$role"
mkdir -p "$res" "$scr"
cd "$scr"
stamp "role $role, results in $res, scratch $scr, commit $G5_GIT_COMMIT"
gate="$G5_REPO_DIR/bench/gate"

# Fingerprint and gate sample for every EDM4hep file of a finished pool, then drop the files.
digest_pool() {
    local work="$1" tag="$2"
    inimage bash -c '
        ls "$0"/*/edm4hep.root | xargs -P 16 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json >/dev/null"
        python3 - "$0" "$2" "$3" <<PY
import glob, json, sys
work, tag, res = sys.argv[1:4]
ev, coll, dup, mism = {}, {}, 0, {}
for p in sorted(glob.glob(work + "/*/edm4hep.root.fp.json")):
    d = json.load(open(p))
    ev.update(d["events"]); coll.update(d["collections"]); dup += d["duplicate_entries"]
    for k, v in d["duplicate_copies_differing_by_collection"].items(): mism[k] = mism.get(k, 0) + v
json.dump({"schema": "geant5-fingerprint/1", "source": work, "entries": len(ev) + dup, "duplicate_entries": dup,
           "duplicate_copies_differing_by_collection": mism, "collections": coll, "events": ev},
          open("%s/fingerprint_%s.json" % (res, tag), "w"))
print("fingerprint", tag, len(ev), "events")
PY
        python3 $1/equivalence.py extract "$0"/*/edm4hep.root -o "$3/gate_sample_$2.json"
    ' "$work" "$gate" "$tag" "$res"
}

case "$role" in
throughput)
    # Three repeats of the production layout with one seed, one run with another seed for
    # the statistical floor, one pinned run. 16 processes x 8 threads x 64 events.
    for rep in 1 2 3; do
        stamp "throughput repeat $rep"
        bench throughput --input "$G5_INPUT" --result "$res/throughput_16x8_rep$rep.json" --out-dir "$scr/rep$rep" \
            --procs 16 --threads 8 --events-per-proc 64 --seed 1001 --keep-output --label "stock 16x8 repeat $rep"
        if [ "$rep" = 1 ]; then
            inimage python3 "$G5_REPO_DIR/bench/output_size.py" "$scr/rep1"/*/edm4hep.root --result "$res/output_size.json" | tail -40
        fi
        digest_pool "$scr/rep$rep" "rep$rep"
        rm -f "$scr/rep$rep"/*/edm4hep.root
    done
    inimage python3 "$gate/bitwise.py" compare "$res/fingerprint_rep1.json" "$res/fingerprint_rep2.json" --json "$res/bitwise_rep1_vs_rep2.json" | tail -1
    inimage python3 "$gate/bitwise.py" compare "$res/fingerprint_rep1.json" "$res/fingerprint_rep3.json" --json "$res/bitwise_rep1_vs_rep3.json" | tail -1
    stamp "throughput other seed"
    bench throughput --input "$G5_INPUT" --result "$res/throughput_16x8_seed2002.json" --out-dir "$scr/seed2002" \
        --procs 16 --threads 8 --events-per-proc 64 --seed 2002 --keep-output --label "stock 16x8 seed 2002"
    digest_pool "$scr/seed2002" "seed2002"
    rm -f "$scr/seed2002"/*/edm4hep.root
    inimage python3 "$gate/equivalence.py" report --reference "$res/gate_sample_rep1.json" \
        --candidate "$res/gate_sample_seed2002.json" --paired --json "$res/equivalence_seed1001_vs_seed2002.json" \
        --md "$res/equivalence_seed1001_vs_seed2002.md" --title "Stock against stock, seed 1001 against seed 2002" | tail -3
    stamp "throughput pinned"
    bench throughput --input "$G5_INPUT" --result "$res/throughput_16x8_pinned.json" --out-dir "$scr/pinned" \
        --procs 16 --threads 8 --events-per-proc 64 --seed 1001 --pin compact --label "stock 16x8 pinned"
    ;;
threads)
    stamp "thread scaling"
    bench thread-scaling --input "$G5_INPUT" --result "$res/thread_scaling.json" --out-dir "$scr/threads" \
        --threads 1,2,4,8,16,32,64,128,256
    stamp "memory"
    bench memory --input "$G5_INPUT" --result "$res/memory_16x8.json" --out-dir "$scr/memory" \
        --procs 16 --threads 8 --events-per-proc 32
    ;;
packing)
    stamp "packing"
    bench packing --input "$G5_INPUT" --result "$res/packing.json" --out-dir "$scr/packing" \
        --layouts "${G5_PACKING_LAYOUTS:-16x16,32x8,64x4,128x2,4x64,1x256,32x4,64x2,128x1}" --total-events 1024
    ;;
costmap)
    # First alone on the node: the single-thread figure. Then, side by side on separate
    # cores: cost map, reproducibility, single particles, geantinos.
    stamp "single thread on an idle node"
    bench single-thread --input "$G5_INPUT" --result "$res/single_thread.json" --out-dir "$scr/t1" --events 32
    stamp "cost map, reproducibility, single particles, geantinos"
    bench costmap --input "$G5_INPUT" --result "$res/costmap.json" --out-dir "$scr/costmap" \
        --procs 16 --events-per-proc 8 --core-offset 0 > "$res/costmap.log" 2>&1 &
    bench reproducibility --input "$G5_INPUT" --result "$res/reproducibility.json" --out-dir "$scr/repro" \
        --events 16 --threads 8 --core-offset 32 > "$res/reproducibility.log" 2>&1 &
    bench single-particle --result "$res/single_particle.json" --out-dir "$scr/sp" --core-offset 52 \
        > "$res/single_particle.log" 2>&1 &
    bench geantino --result "$res/geantino.json" --out-dir "$scr/geantino" --core-offset 68 \
        > "$res/geantino.log" 2>&1 &
    wait
    tail -n 30 "$res/costmap.log" "$res/reproducibility.log" "$res/single_particle.log" "$res/geantino.log"
    ;;
*)
    echo "unknown role $role" >&2
    exit 2
    ;;
esac
stamp "role $role done"
