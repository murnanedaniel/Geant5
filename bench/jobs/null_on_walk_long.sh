#!/usr/bin/env bash
# Long run: the slab walk without and with the null field, no time limit, one after the other on one node, at the
# run length of job 62943469 (16 processes x 16 threads, 1,024 events per process, seed 3001, start-up included).
#   null_on_walk_long.sh <result dir>
# Event files go to /tmp and are removed by bench.py after each pool. Dry run: G5_LR_PROCS, G5_LR_THREADS, G5_LR_EVENTS.
#SBATCH -J g5-wp9-nwlong
#SBATCH -o nwlong-%j.out
set -uo pipefail
res="${1:?result dir}"
: "${G5_REPO_DIR:?}" "${G5_BUILD_CACHE:?}" "${G5_WINDOW_BUILD_KEY:?}" "${G5_INPUT:?}" "${G5_NULL_FIELD:?}"
tar="$G5_BUILD_CACHE/pgo-tls-name-$G5_WINDOW_BUILD_KEY.tar"
for f in "$tar" "$G5_INPUT"; do [ -s "$f" ] || { echo "missing $f"; exit 2; }; done
[ "${G5_CHECK_ONLY:-0}" = 1 ] && { echo "checks passed"; exit 0; }
source "$G5_REPO_DIR/bench/jobs/node_setup.sh"
scr="/tmp/g5nwlong_${SLURM_JOB_ID:-$$}"; mkdir -p "$res" "$scr/plugin" /tmp/g5install
tar -xf "$tar" -C /tmp/g5install || exit 3
export G5_PLUGIN_PATH="$scr/plugin"
inimage bash "$G5_REPO_DIR/bench/plugin/build.sh" "$G5_PLUGIN_PATH" > "$res/build_plugin.log" 2>&1 || { tail "$res/build_plugin.log"; exit 3; }
b=/tmp/g5install/bo-pgo-tls-name
export G5_G4_PREFIX=$b-g4 G5_DD4HEP_PREFIX=$b-dd4hep
export G5_PRELOAD="$(ls $b-g4/lib/libG4*.so | paste -sd:):/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2"
cd "$scr"; p="${G5_LR_PROCS:-16}"; t="${G5_LR_THREADS:-16}"; bad=0
for v in walk walknull; do
    opt=(--slab-walk both); want=0; [ $v = walk ] || { opt+=(--null-field "$G5_NULL_FIELD"); want=$((p * t)); }
    stamp "pool $v"
    bench throughput --input "$G5_INPUT" --result "$res/long_$v.json" --out-dir "$scr/$v" --procs "$p" --threads "$t" \
        --events-per-proc "${G5_LR_EVENTS:-1024}" --same-events --seed 3001 "${opt[@]}" --label "null field on the walk: $v" > "$res/long_$v.log" 2>&1
    ok=$(grep -l "G5_DDSIM_DONE rc=0" "$scr/$v"/w*/log.txt | wc -l); n=$(cat "$scr/$v"/w*/log.txt | grep -c "G5_NULLFIELD set ECalBarrel")
    wg=$(grep -lE "^G5_SLAB_WALK gamma .*walks=[1-9]" "$scr/$v"/w*/log.txt | wc -l); wn=$(grep -lE "^G5_SLAB_WALK neutron .*walks=[1-9]" "$scr/$v"/w*/log.txt | wc -l)
    gzip -c "$scr/$v/w000/log.txt" > "$res/log_$v.w000.txt.gz"
    echo "$v: $ok of $p processes ended well, null field in $n threads (want $want), photon walks in $wg process logs, neutron walks in $wn"
    [ "$ok" = "$p" ] && [ "$n" = "$want" ] && [ "$wg" = "$p" ] && [ "$wn" = "$p" ] || bad=1
done
for v in walk walknull; do
    python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["pool"]; print(sys.argv[2], "all_ok", d["all_ok"], "events", d["total_events"], "node-ms per event with start-up %.1f" % (3.6e6 / d["events_per_node_hour_outer"]), "steady", d.get("node_ms_per_event_steady"))' "$res/long_$v.json" $v
done
stamp "ended, bad=$bad"; exit $bad
