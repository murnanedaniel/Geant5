#!/usr/bin/env bash
# One packed node: where the node time of the stages after Geant4 goes, the readout window included.
#   after_geant4_profile_role.sh <result dir>      (a role of bench/jobs/wp8_job.sh)
# All inputs and outputs are in the node's /tmp: 64 runs of P_EV events, cut from 64 distinct Geant4 files that are only
# read. The result dir gets summaries. Layout of every stage: that of the current chain (wp8_chain_role.sh, node 0).
#   pass plain   the window (with and without writing its output), tracking, Pandora, tables, packaging; tables and
#                packaging again with one container for the node
#   pass perf    the same stages under perf, with call stacks from stack copies
#   pass python  tables and packaging under cProfile (after pass plain or perf on the same node)
#   pass full    packaging at full length: 66 chunks of 1,000 events from the tables of an earlier chain (G5_FULL_CHAIN,
#                only read), output in /tmp; with the page cache dropped, filled with other files, and dropped again
# With two nodes, node 0 runs plain, python and full, and node 1 runs perf.
# P_N (runs), P_EV (events per run), P_PASSES, P_PAR (unwinding processes): smaller values for a test on a login node.
res="${1:?result dir}"; export G5_NO_G4DATA=1; mkdir -p "/tmp/g5_g4data_$USER" "$res"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
: "${G5_CML_NEW:?}" "${G5_EVENT_IO:?}" "${G5_GOLDEN_RUNS:?}" "${G5_WINDOW_BIN:?}" "${P_CUT:=$G5_REPO_DIR/bench/chain/cut_events.py}"
export G5_CML_REPO="$G5_CML_NEW" PYTHONWARNINGS=ignore
here="$G5_REPO_DIR/bench/chain"; tel="$G5_REPO_DIR/bench/telemetry"
N="${P_N:-64}"; EV="${P_EV:-128}"; WN="${P_WINDOW_PROCS:-128}"; PAR="${P_PAR:-64}"; default=("plain python full" perf); passes=" ${P_PASSES:-${default[${SLURM_PROCID:-0}]}} "
res="$res/node${SLURM_PROCID:-0}"; mkdir -p "$res"
T="$(mktemp -d /tmp/g5wp8prof.XXXXXX)"; trap 'rm -rf "$T"' EXIT     # only what this job made
export TMPDIR="$T"
die() { stamp "FAILED: $*"; exit 1; }
mkdir -p "$T/event_io"; cp -r "$G5_EVENT_IO/." "$T/event_io/" || die "event_io"
cp "$G5_WINDOW_BIN" "$T/readout_window" || die "window tool"
MNT="$G5_CML_MOUNTS:/tmp"; export G5_MOUNTS="$G5_MOUNTS:$G5_CML_MOUNTS"
for mm in 256 128 64 32 16; do perf record -e cycles:u -F 17 --call-graph dwarf,16384 -m $mm -o "$T/try.data" -- true > "$T/try.log" 2>&1 && break; mm=0; done
[ "$mm" != 0 ] || { cat "$T/try.log"; die "perf does not work here"; }
{ git -C "$G5_CML_NEW" rev-parse HEAD; sha256sum "$G5_WINDOW_BIN"; echo "runs=$N events=$EV buffer_pages=$mm"; df -h /tmp | tail -1; free -g | sed -n 2p; } > "$res/code.txt"
stamp "start, commit $G5_GIT_COMMIT, $(tail -2 "$res/code.txt" | tr '\n' ' ')"

# ---- inputs ----
mkdir -p "$T/in"
inimage bash -c 'n=$1; ev=$2; src=$3; dst=$4; cut=$5; p=()
    for i in $(seq 0 $((n - 1))); do mkdir -p $dst/$i; python3 $cut $src/$i/edm4hep.root $dst/$i/edm4hep.root 0 $ev & p+=($!); done
    rc=0; for q in ${p[@]}; do wait $q || rc=1; done; exit $rc' x "$N" "$EV" "$G5_GOLDEN_RUNS" "$T/in" "$P_CUT" > "$res/cut.log" 2>&1 || { tail -5 "$res/cut.log"; die "inputs"; }
stamp "inputs: $(ls -lL "$T"/in/*/edm4hep.root | awk '{s += $5} END {printf "%d files, %.1f GB", NR, s / 1e9}')"

d="$T/chain/runs"
cfg() { local s="$1"; shift; python3 "$here/make_config.py" "$s" --runs-dir "$d" --events-per-run "$EV" --runs "$N" --out "$res/cfg_$s.yaml" "$@" > /dev/null || die "config $s"; }
fresh() { rm -rf "$T/chain"; bash "$here/link_runs.sh" "$T/in" "$d" "$N" || die "links"; }
retab() { rm -rf "$T/chain/parquet"; [ "$1" = package ] || rm -rf "$d"/*/{calo_cells,calo_clusters,pfos,particles_full,generator_particles}; }
fresh
cfg digi --set threads=4 --set output_sim_with_tracks=false --set output_event_tracks=true --set "event_io_dir=$T/event_io"
cfg pandora --set processes=2 --set merge_slices=false --set "work_root=$T/chain/pwork" --set input_name=edm4hep.root \
    --set event_tracks=true --set "event_io_dir=$T/event_io"
cfg tables
cfg package --set "chunk_size=$EV"
rec=()
stage() {  # stage <tag> <stage> [stage.py options]
    local tag="$1" s="$2" x=""; shift 2
    case "$s" in tables|package) x="-e ARROW_DEFAULT_MEMORY_POOL=system -e OMP_NUM_THREADS=2 -e ARROW_IO_THREADS=2";; esac
    stamp "stage $tag"
    "${rec[@]}" python3 "$here/stage.py" "$s" --runs-dir "$d" --config "$res/cfg_$s.yaml" --units "0-$((N - 1))" --concurrency "$N" \
        --events-per-unit "$EV" --work "$T/work_$tag" --result "$res/$tag.json" --label "$tag" --mounts "$MNT" --podman-extra "$x" "$@" > "$T/$tag.out" 2>&1
    local rc=$?; cp "$T/work_$tag/units/0.log" "$res/log_$tag.txt" 2>/dev/null
    [ $rc = 0 ] || { tail -5 "$T/$tag.out"; tail -n 5 "$T/work_$tag"/units/*.log | tail -40; die "stage $tag"; }
    python3 -c "
import json, sys
r = json.load(open(sys.argv[1]))
print({k: r[k] for k in ('units_ok', 'node_ms_per_event_outer', 'node_ms_per_event_in_process', 'cpu_node_ms_per_event', 'container_overhead_s_mean', 'peak_node_used_gib')})" "$res/$tag.json"; }
window() {  # window <tag> <write|none>: WN processes in one container, every file read by WN / N of them
    local tag="$1" w="$T/window_$1"; mkdir -p "$w"; stamp "window $tag"
    "${rec[@]}" "$G5_REPO_DIR/stack/run_in_image.sh" bash -c 't=$1; mode=$2; n=$3; wn=$4; wrap=$5; w=$6; p=()
        date +%s.%N > $w/begin
        for i in $(seq 0 $((wn - 1))); do o=none; [ $mode = write ] && o=$w/$i.root
            python3 $wrap $w/$i.json $t/readout_window $t/in/$((i % n))/edm4hep.root $o --window 25 > $w/$i.log 2>&1 & p+=($!); done
        rc=0; for q in ${p[@]}; do wait $q || rc=1; done; date +%s.%N > $w/end; exit $rc' \
        x "$T" "$2" "$N" "$WN" "$here/cpu_wrap.py" "$w" > "$T/$tag.out" 2>&1 || { tail -5 "$T/$tag.out" "$w/0.log"; die "window $tag"; }
    python3 - "$w" "$EV" "$res/$tag.json" <<'P' || die "window summary"
import glob, json, sys
u = [json.load(open(p)) for p in glob.glob(sys.argv[1] + "/*.json")]
n = len(u) * int(sys.argv[2]); wall = float(open(sys.argv[1] + "/end").read()) - float(open(sys.argv[1] + "/begin").read())
assert all(x["rc"] == 0 for x in u)
r = {"processes": len(u), "events_total": n, "wall_s": wall, "node_ms_per_event_outer": 1000 * wall / n,
     "cpu_node_ms_per_event": 1000 * sum(x["user_s"] + x["sys_s"] for x in u) / n / 128, "sys_s": sum(x["sys_s"] for x in u),
     "process_wall_s_mean": sum(x["wall_s"] for x in u) / len(u), "peak_rss_gib_per_unit_max": max(x["maxrss_kb"] for x in u) / 2 ** 20, "per_unit": u}
json.dump(r, open(sys.argv[3], "w"), indent=1); print({k: round(v, 3) for k, v in r.items() if k != "per_unit"})
P
    ls -l "$w"/*.root 2>/dev/null | awk '{s += $5} END {printf "window output %.1f GB\n", s / 1e9}'; rm -rf "$w"; }

# ---- plain ----
if [[ $passes = *" plain "* ]]; then
    window plain_window write; window plain_window_none none
    for s in digi pandora tables package; do stage plain_$s $s; done
    for x in "$d/0" "$T/chain/parquet"; do ls -lR "$x"; done > "$res/ls_plain.txt"
    retab tables; stage onecont_tables tables --one-container; stage onecont_package package --one-container
fi

# ---- perf ----
fold() {  # fold <tag> <loop regex> <image: sim, pandora or tables>: copy the libraries, unwind in slices of time
    local tag="$1" rx="$2" f="$T/fold_$1" data="$T/perf_$1.data" i w img p=(); mkdir -p "$f"
    img="$(python3 -c "import sys; sys.path.insert(0, '$here'); import stage; print(stage.IMAGES['$3'])")"
    perf script -i "$data" --show-mmap-events 2>/dev/null | grep -o ' r-xp .*\| [r-][w-]x[ps] .*' | awk '{print $NF}' | grep '^/' | sort -u > "$f/maps.txt"
    podman-hpc run --rm --network host -v /tmp:/tmp $(for m in ${G5_CML_MOUNTS//:/ }; do echo -v $m:$m; done) --entrypoint bash "$img" \
        "$tel/make_symfs.sh" "$f/maps.txt" "$f/symfs" > "$f/symfs.log" 2>&1 || die "symfs $tag"
    w="$(perf script -i "$data" --ns -F time 2>/dev/null | tr -d ' :' | sort -n | python3 -c "
import sys
t = [l.strip() for l in sys.stdin if l.strip()]; n = int(sys.argv[1]); q = [t[len(t) * i // n] for i in range(n)]
print(' '.join('%s,%s' % (q[i], '%.9f' % (float(q[i + 1]) - 1e-9) if i + 1 < n else '') for i in range(n)))" "$PAR")"
    stamp "unwind $tag: $(stat -c %s "$data") bytes, $(cat "$f/symfs.log")"; i=0
    for s in $w; do
        ( set -o pipefail; perf script -f -i "$data" --symfs "$f/symfs" --time "$s" --ns --no-inline -F comm,pid,tid,time,ip,sym,dso 2> "$f/err_$i.txt" |
          python3 "$tel/fold_chain.py" part "$f/part_$i.pkl" > "$f/part_$i.txt" ) & p+=($!); i=$((i + 1))
    done
    for q in "${p[@]}"; do wait "$q" || die "unwind $tag"; done
    python3 "$tel/fold_chain.py" merge "$rx" "$res/stacks_$tag.tsv.gz" "$f"/part_*.pkl || die "merge $tag"
    grep -h "captured\|LOST\|lost" "$T/$tag.out" "$f"/err_*.txt | sort | uniq -c | sort -rn | head -5 > "$res/perf_$tag.txt"
    rm -rf "$f" "$data"; }
record() { rec=(perf record -e cycles:u -F "$2" -k CLOCK_MONOTONIC --call-graph dwarf,16384 -m "$mm" -o "$T/perf_$1.data" --); }
if [[ $passes = *" perf "* ]]; then
    record perf_window 17; window perf_window write; rec=(); fold perf_window '(^|;)apply@|podio::ROOTReader::readEntry|ROOTWriter::writeFrame' sim
    fresh
    record perf_digi 17;    stage perf_digi digi;       rec=(); fold perf_digi '(ActsExamples::[A-Za-z0-9:]*|Acts[A-Za-z0-9:]*)::(execute|internalExecute|read|write|writeT)@' sim
    record perf_pandora 17; stage perf_pandora pandora; rec=(); fold perf_pandora 'nextEvent@|executeEvent@|k4FWCore|PandoraPFAlg|Gaudi::Algorithm::sysExecute' pandora
    record perf_tables 37;  stage perf_tables tables;   rec=(); fold perf_tables '_PyEval_EvalFrameDefault@' tables
    record perf_package 37; stage perf_package package; rec=(); fold perf_package '_PyEval_EvalFrameDefault@' sim
fi

# ---- cProfile ----
if [[ $passes = *" python "* ]]; then
    [ -d "$d/0/reco_parts" ] || die "no Pandora output for the cProfile pass"
    for s in tables package; do
        retab $s; mkdir -p "$T/prof_$s"; export G5_CPROFILE_DIR="$T/prof_$s"; stage prof_$s $s; unset G5_CPROFILE_DIR
        img="$(python3 -c "import sys; sys.path.insert(0, '$here'); import stage; print(stage.IMAGES['$([ $s = tables ] && echo tables || echo sim)'])")"
        podman-hpc run --rm --network host -v /tmp:/tmp -v "$res:$res" --entrypoint python3 "$img" -c "
import glob, pstats
p = sorted(glob.glob('$T/prof_$s/*.prof')); s = pstats.Stats(*p); s.dump_stats('$res/$s.prof'); print(len(p), 'profiles')
s = pstats.Stats(*p, stream=open('$res/prof_$s.txt', 'w'))
for k in ('cumulative', 'tottime'): s.sort_stats(k).print_stats(90)" || die "cProfile report $s"
    done
fi
# ---- full-length packaging ----
if [[ $passes = *" full "* ]]; then
    F="${G5_FULL_CHAIN:?}"; FN="${P_FULL_CHUNKS:-66}"; fill="${P_FULL_FILL:-$G5_GOLDEN_RUNS}"; rm -rf "$T/chain" "$T/in"
    python3 "$here/make_config.py" package --runs-dir "$F/runs" --events-per-run 1024 --runs 64 --out "$res/cfg_full.yaml" \
        --set "parquet_dir=$T/full/parquet" --set "common.output_base_dir=$T/full" > /dev/null || die "config full"
    vm() { grep -h "pgscan_direct \|pgsteal_direct \|allocstall" /proc/vmstat; }
    full() {  # full <tag>
        stamp "full $1"; vm > "$T/vm0"; grep "MemFree\|^Cached\|Shmem:" /proc/meminfo | tr -s ' \n' ' '; echo
        python3 "$here/stage.py" package --runs-dir "$F/runs" --config "$res/cfg_full.yaml" --units "0-$((FN - 1))" --concurrency "$FN" \
            --events-per-unit 1000 --work "$T/work_$1" --result "$res/$1.json" --label "$1" --mounts "$MNT" \
            --podman-extra "-e ARROW_DEFAULT_MEMORY_POOL=system -e OMP_NUM_THREADS=2 -e ARROW_IO_THREADS=2" > "$T/$1.out" 2>&1 ||
            { tail -5 "$T/$1.out"; tail -n 4 "$T/work_$1"/units/*.log | tail -30; die "full $1"; }
        cut -c900-1900 "$T/$1.out"; vm | paste - "$T/vm0" | awk '{print $1, $2 - $4}' | tee "$res/vm_$1.txt"
        cat "$T"/full/parquet/*/*/*.parquet | wc -c | awk '{printf "output %.1f GB\n", $1 / 1e9}'; rm -rf "$T/full"; }
    python3 "$here/page_cache.py" drop "$F/runs"; full full_dropped
    python3 "$here/page_cache.py" drop "$F/runs"; python3 "$here/page_cache.py" fill "$fill"/*/edm4hep.root; full full_filled
    python3 "$here/page_cache.py" drop "$F/runs" "$fill"; full full_dropped2
fi
ls -l "$res" | awk '{s += $5} END {printf "result files: %.1f MB\n", s / 1e6}'
stamp "job done"
