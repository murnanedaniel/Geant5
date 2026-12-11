#!/usr/bin/env bash
# One node: tuning of the drop of secondary electrons (docs/benchmarks/em_settings.md).
#   em_tune_node.sh <result dir> census <run id>...             the reference with the census, 16 processes x 16 threads x 80 events per run
#   em_tune_node.sh <result dir> time "<arm> <arm> <arm>" <run id>   CPU time of the reference and three arms at the same time, 32 one-thread processes each
# Environment: G5_PLUGIN_PATH, G5_SCREEN_TAR, G5_TUNE_INPUT (directory with <run id>/events.hepmc, or another name in G5_TUNE_NAME; G5_TUNE_PREFIX goes before the run id in the names of the results) and the site file. Event files stay in the node's /tmp.
res="${1:?result dir}"; kind="${2:?census or time}"; shift 2; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"; : "${G5_TUNE_INPUT:?}"
export G5_SCREEN_FINISH=1; source "$here/bench/jobs/node_setup.sh"; [ -z "${G5_SCREEN_G4DATA:-}" ] || export G5_G4DATA="$G5_SCREEN_G4DATA"
source "$here/bench/jobs/em_screen_arms.sh"; source "$here/bench/jobs/em_screen_build.sh" "$res/build_$(hostname)_$kind"
input() { local f="$G5_TUNE_INPUT/$1/${G5_TUNE_NAME:-events.hepmc}"; [ -s "$f" ] || { echo "no input $f"; exit 2; }; cp "$f" "$G5_SCRATCH/$1.hepmc3"; }
if [ "$kind" = census ]; then
    procs="${G5_TUNE_PROCS:-16}" thr="${G5_TUNE_THREADS:-16}" nev="${G5_TUNE_EVENTS:-80}"
    for r in "$@"; do
        input "$r"; o="$G5_SCRATCH/census_${G5_TUNE_PREFIX:-}$r"
        G5_PRELOAD="$preload" bench throughput --input "$G5_SCRATCH/$r.hepmc3" --result "$res/census_${G5_TUNE_PREFIX:-}$r.json" --out-dir "$o" --procs "$procs" --threads "$thr" --events-per-proc "$nev" --seed $((r * 100 + 1)) \
            --pin compact --keep-output "${exact[@]}" --steering-arg=--em-settings --steering-arg=ecal_cut=0.7 --steering-arg=--drop-census --steering-arg=census --label census > "$res/census_${G5_TUNE_PREFIX:-}$r.log" 2>&1
        ok="$(cat "$o"/w*/log.txt | grep -c "G5_DDSIM_DONE rc=0")"; [ "$ok" = "$procs" ] || { stamp "census $r: $ok of $procs ended well"; tail -3 "$res/census_${G5_TUNE_PREFIX:-}$r.log"; exit 1; }
        (cd "$o" && grep -HE "G5_(WINDOW|READOUT|EM_DROP|DDSIM_DONE)" w*/log.txt) | cut -c1-300 | gzip > "$res/census_${G5_TUNE_PREFIX:-}$r.logs.gz"
        n="$(inimage python3 "$here/bench/drop_census.py" pack "$res/census_${G5_TUNE_PREFIX:-}$r.npz" "$o" | tee "$res/census_${G5_TUNE_PREFIX:-}$r.txt" | cut -d' ' -f1)"; [ "$n" = $((procs * nev)) ] || { stamp "census $r: $n events"; exit 1; }
        stamp "census $r: $(cat "$res/census_${G5_TUNE_PREFIX:-}$r.txt")"; case "$o" in /tmp/*) rm -rf "$o" ;; esac
    done
else
    read -r -a list <<< "ref $1"; r="$2"; [ ${#list[@]} = 4 ] || { echo "three arms are needed"; exit 2; }; input "$r"; d="$res/time_${list[1]}_$r"; mkdir -p "$d"; pids=()
    for k in 0 1 2 3; do a="${list[$k]}"; [ -n "${arm[$a]:-}" ] || { echo "no arm $a"; exit 2; }
        G5_PRELOAD="$preload" bench throughput --input "$G5_SCRATCH/$r.hepmc3" --result "$d/pool_$a.json" --out-dir "$G5_SCRATCH/time_$a" --procs "${G5_TUNE_PROCS:-32}" --threads 1 --events-per-proc "${G5_TUNE_EVENTS:-32}" \
            --seed $((r * 100 + 1)) --pin compact --core-list "$(seq -s, "$k" 4 "${G5_SCREEN_LAST_CORE:-127}")" "${exact[@]}" --steering-arg=--em-settings --steering-arg="${arm[$a]}" --label "$a" > "$d/pool_$a.log" 2>&1 & pids+=($!)
    done; bad=0; for p in "${pids[@]}"; do wait "$p" || bad=1; done
    for a in "${list[@]}"; do mkdir -p "$d/plugin_$a"; for w in "$G5_SCRATCH/time_$a"/w*/; do cp "$w/bench.json" "$d/plugin_$a/$(basename "$w").json" || bad=1; done
        (cd "$G5_SCRATCH/time_$a" && grep -HE "G5_(WINDOW|EM_DROP|EM_SETTINGS stopped|EM_THREAD_END|DDSIM_DONE)" w*/log.txt) | cut -c1-250 > "$d/logs_$a.txt"
        ok="$(grep -c "G5_DDSIM_DONE rc=0" "$d/logs_$a.txt")"; [ "$ok" = "${G5_TUNE_PROCS:-32}" ] || { bad=1; stamp "$a: $ok ended well"; tail -3 "$d/pool_$a.log"; }; done
    [ $bad = 0 ] || exit 1
    for a in "${list[@]:1}"; do inimage python3 "$here/bench/paired_timing.py" "$d/plugin_ref" "$d/plugin_$a" --json "$d/paired_$a.json" > "$d/paired_$a.txt" 2>&1 || bad=1; stamp "$a: $(tail -2 "$d/paired_$a.txt" | tr '\n' ' ')"; done; exit $bad
fi
