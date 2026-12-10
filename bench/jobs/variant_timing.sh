#!/usr/bin/env bash
# Paired timing of up to three variants of buildopt_variants.sh that share one build, one node, nothing on scratch.
#   sbatch ... bench/jobs/variant_timing.sh <result dir> <reference variant> <variant> [<variant>]
# One pool of 32 one-thread processes x 8 golden events per variant, all pools at the same time on interleaved
# cores, with the same layout for two or three variants. Event files are written to /tmp and end with the job;
# kept in <result dir>: the per-event times, the pool records, the paired ratios and the logs (gzip).
# Dry run on a login node: G5_VT_PROCS=1 G5_VT_EVENTS=2.
# Environment: G5_REPO_DIR, G5_BUILD_CACHE, G5_WINDOW_BUILD_KEY (as bench/jobs/window_gate_node.sh), G5_INPUT.
#SBATCH -J g5-vtiming
#SBATCH -o vtiming-%j.out
set -uo pipefail
res="${1:?result dir}"; shift
procs="${G5_VT_PROCS:-32}"   # fewer only for a dry run
[ $# -ge 2 ] && [ $# -le 3 ] || { echo "two or three variants"; exit 2; }
: "${G5_REPO_DIR:?}" "${G5_BUILD_CACHE:?}" "${G5_WINDOW_BUILD_KEY:?}" "${G5_INPUT:?}"
[ -s "$G5_INPUT" ] || { echo "missing $G5_INPUT"; exit 2; }
source "$G5_REPO_DIR/bench/jobs/buildopt_variants.sh"
b=""
for v in "$@"; do
    variant "$v" || exit 2
    [ -z "$b" ] || [ "$b" = "${V_BUILD_OF:-$v}" ] || { echo "the variants use different builds"; exit 2; }
    b="${V_BUILD_OF:-$v}"
done
tars="$G5_BUILD_CACHE/$b-$G5_WINDOW_BUILD_KEY.tar $G5_BUILD_CACHE/$b-$G5_WINDOW_BUILD_KEY-mt.tar"
for t in $tars; do [ -s "$t" ] || { echo "missing $t"; exit 2; }; done
[ "${G5_CHECK_ONLY:-0}" = 1 ] && { echo "checks passed"; exit 0; }
source "$G5_REPO_DIR/bench/jobs/node_setup.sh"
scr="/tmp/g5vtiming_${SLURM_JOB_ID:-$$}"; mkdir -p "$res" "$scr" /tmp/g5install
for t in $tars; do tar -xf "$t" -C /tmp/g5install || exit 3; done
# Built against the image: the libraries of the initial-exec builds load only when preloaded, so the plugin
# check at the end of a build against them fails. The same plugin library runs on every build.
export G5_PLUGIN_PATH="$scr/plugin"; mkdir -p "$G5_PLUGIN_PATH"
inimage bash "$G5_REPO_DIR/bench/plugin/build.sh" "$G5_PLUGIN_PATH" > "$res/build_plugin.log" 2>&1 || { tail "$res/build_plugin.log"; exit 3; }
export G5_G4_PREFIX="/tmp/g5install/bo-$b-g4" G5_DD4HEP_PREFIX="/tmp/g5install/bo-$b-dd4hepmt"
stamp "build $b ready, commit $G5_GIT_COMMIT"
cd "$scr"; k=0
for v in "$@"; do
    variant "$v"
    [ -z "$V_PRELOAD_G4" ] || V_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:)${V_PRELOAD:+:$V_PRELOAD}"
    opt=(); [ -z "$V_LATE" ] || opt+=(--late-limit "$V_LATE"); [ -z "$V_WALK" ] || opt+=(--slab-walk "$V_WALK")
    [ -z "$V_READOUT" ] || opt+=(--readout-window "$V_READOUT")
    [ -z "$V_NULL" ] || opt+=(--null-field "$V_NULL"); [ -z "$V_UNIFORM" ] || opt+=(--uniform-field "$V_UNIFORM")
    cl="$(for c in $(seq 0 47) $(seq 64 111); do [ $((c % 3)) = $k ] && printf "%s," "$c"; done)"; cl="${cl%,}"
    G5_PRELOAD="$V_PRELOAD" G5_RUN_ENV="$V_RUN_ENV" bench throughput --input "$G5_INPUT" --result "$res/pool_$k.json" --out-dir "$scr/$k" \
        --procs "$procs" --threads 1 --events-per-proc "${G5_VT_EVENTS:-8}" --seed 1001 --pin compact --core-list "$cl" ${opt[@]+"${opt[@]}"} \
        --label "$v" > "$res/pool_$k.log" 2>&1 &
    k=$((k + 1))
done
wait
k=0; bad=0
for v in "$@"; do
    variant "$v"; mkdir -p "$res/plugin_$k"
    for d in "$scr/$k"/w*/; do w="$(basename "$d")"; cp "$d/bench.json" "$res/plugin_$k/$w.json"; done
    tar -czf "$res/logs_$k.tar.gz" -C "$scr/$k" $(cd "$scr/$k" && ls -d w*/log.txt)
    n=$(grep -l "G5_DDSIM_DONE rc=0" "$scr/$k"/w*/log.txt | wc -l)
    f=$(grep -l "G5_NULLFIELD set ECalBarrel" "$scr/$k"/w*/log.txt | wc -l); u=$(grep -lE "G5_UNIFORM set [1-9]" "$scr/$k"/w*/log.txt | wc -l)
    l=$(grep -l "G5_WINDOW limit_ns=" "$scr/$k"/w*/log.txt | wc -l)
    echo "arm $k $v: $n of $procs workers ended well; limit in $l logs, null field in $f, uniform field in $u"
    [ "$n" = "$procs" ] && [ "$f" = "$([ -n "$V_NULL" ] && echo "$procs" || echo 0)" ] \
        && [ "$u" = "$([ -n "$V_UNIFORM" ] && echo "$procs" || echo 0)" ] && [ "$l" = "$([ -n "$V_LATE" ] && echo "$procs" || echo 0)" ] || bad=1
    k=$((k + 1))
done
[ $bad = 0 ] || { echo "an arm is not what its variant says: no timing"; exit 4; }
for pair in "0 1" "0 2" "1 2"; do
    set -- $pair; [ -d "$res/plugin_$2" ] || continue
    inimage python3 "$G5_REPO_DIR/bench/paired_timing.py" "$res/plugin_$1" "$res/plugin_$2" --json "$res/paired_$1_$2.json" > "$res/paired_$1_$2.txt" 2>&1
    stamp "timing arm $2 against arm $1"; grep -E "ratio_of_sums|mean_log|stderr" "$res/paired_$1_$2.txt"
done
stamp "ended"
