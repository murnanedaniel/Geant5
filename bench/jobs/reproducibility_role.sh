#!/usr/bin/env bash
# Thread-layout reproducibility of one build (issue #10). Usage:
#   reproducibility_role.sh <role> <tag> <result dir>
# The build is the one the environment selects (G5_DD4HEP_PREFIX for a from-source DD4hep).
#   layouts   the same 256 events (16 workers x 16 events, worker w: its own slice and seed
#             1001 + w) as 16x1, 16x8 twice and 16x16, plus one worker of 64 events as 1x1
#             and 1x8; the layouts are compared bit by bit (bench/gate/layouts.py)
#   longrun   the 16x8 long-run throughput layout of the baseline (1,024 events per worker)
role="${1:?role}"
tag="${2:?tag}"
res="${3:?result dir}"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
scr="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/${role}_$tag"
mkdir -p "$res" "$scr"
res="$(cd "$res" && pwd)"
# The result directory need not be under G5_WORK; the container must see it.
export G5_MOUNTS="$G5_MOUNTS:$res"
cd "$scr"
stamp "role $role, build $tag (dd4hep ${G5_DD4HEP_PREFIX:-image}), results in $res, commit $G5_GIT_COMMIT"
gate="$G5_REPO_DIR/bench/gate"

case "$role" in
layouts)
    # The two 64-event runs take about half an hour; they run next to the 16x1 layout,
    # which uses 16 more cores. The other layouts follow one at a time.
    bench throughput --input "$G5_INPUT" --result "$res/${tag}_1x1_64.json" --out-dir "$scr/1x1_64" \
        --procs 1 --threads 1 --events-per-proc 64 --seed 1001 --keep-output --label "$tag 1x1 64 events" &
    bench throughput --input "$G5_INPUT" --result "$res/${tag}_1x8_64.json" --out-dir "$scr/1x8_64" \
        --procs 1 --threads 8 --events-per-proc 64 --seed 1001 --keep-output --label "$tag 1x8 64 events" &
    bench throughput --input "$G5_INPUT" --result "$res/${tag}_16x1.json" --out-dir "$scr/16x1" \
        --procs 16 --threads 1 --events-per-proc 16 --seed 1001 --keep-output --label "$tag 16x1"
    wait
    for l in 16x8_a 16x8_b 16x16; do
        t="${l#16x}"; t="${t%_*}"
        bench throughput --input "$G5_INPUT" --result "$res/${tag}_$l.json" --out-dir "$scr/$l" \
            --procs 16 --threads "$t" --events-per-proc 16 --seed 1001 --keep-output --label "$tag $l"
    done
    for l in 1x1_64 1x8_64 16x1 16x8_a 16x8_b 16x16; do
        fps=()
        for d in "$scr/$l"/w*/; do
            w="$(basename "$d")"
            inimage python3 "$gate/bitwise.py" fingerprint "$d/edm4hep.root" -o "$scr/$l/$w.fp.json" > /dev/null
            fps+=("$scr/$l/$w.fp.json")
        done
        inimage python3 "$gate/bitwise.py" merge "${fps[@]}" -o "$res/fingerprint_${tag}_$l.json"
    done
    inimage python3 "$gate/layouts.py" --tag "$tag" --dir "$res" --result "$res/bitwise_layouts_$tag.json" \
        --pair 16x1 16x8_a --pair 16x8_a 16x8_b --pair 16x1 16x16 --pair 16x8_a 16x16 --pair 1x1_64 1x8_64
    rm -f "$scr"/*/w*/edm4hep.root
    ;;
longrun)
    bench throughput --input "$G5_INPUT" --result "$res/throughput_16x8_longrun_$tag.json" --out-dir "$scr/longrun" \
        --procs 16 --threads 8 --events-per-proc 1024 --same-events --seed 3001 --label "$tag 16x8 long run"
    ;;
*)
    echo "unknown role $role" >&2; exit 2 ;;
esac
stamp "role $role done"
