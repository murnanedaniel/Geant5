#!/usr/bin/env bash
# Tracking in the packed layout of the chain with two ACTS particle writers: 64 runs of 1,024 events, 4 threads each.
#   particle_writer_role.sh <result dir>      (a role of bench/jobs/wp8_job.sh)
# Arms: base (the writer of the image) and direct (G5_WRITER_LIB preloaded, from r01_writer_build.sh); with _sys Arrow
# allocates with the system allocator and not with mimalloc. By default every node runs all four, in reverse order on
# node 1. Job 62949502 ran base and direct only. Inputs are read from G5_GOLDEN_RUNS, with their cached pages dropped before
# every arm. Outputs go to the node's /tmp; the result dir gets timings, logs and fingerprints.
# P_N (runs), P_EV (events per run), P_ARMS: smaller values for a test on a login node.
res="${1:?result dir}"; export G5_NO_G4DATA=1; mkdir -p "/tmp/g5_g4data_$USER" "$res"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
: "${G5_CML_NEW:?}" "${G5_EVENT_IO:?}" "${G5_GOLDEN_RUNS:?}" "${G5_WRITER_LIB:?}"
export G5_CML_REPO="$G5_CML_NEW" PYTHONWARNINGS=ignore
here="$G5_REPO_DIR/bench/chain"; N="${P_N:-64}"; EV="${P_EV:-1024}"
default=("direct_sys base_sys direct base" "base direct base_sys direct_sys"); arms="${P_ARMS:-${default[${SLURM_PROCID:-0}]}}"
res="$res/node${SLURM_PROCID:-0}"; mkdir -p "$res"
T="$(mktemp -d /tmp/g5wp8pw.XXXXXX)"; trap 'rm -rf "$T"' EXIT     # only what this job made
die() { stamp "FAILED: $*"; exit 1; }
mkdir -p "$T/event_io"; cp -r "$G5_EVENT_IO/." "$T/event_io/" || die "event_io"
cp "$G5_WRITER_LIB" "$T/writer.so" || die "writer library"
export G5_MOUNTS="$G5_MOUNTS:$G5_CML_MOUNTS"
{ git -C "$G5_CML_NEW" rev-parse HEAD; sha256sum "$G5_WRITER_LIB"; echo "runs=$N events=$EV arms=$arms"; df -h /tmp | tail -1; } | tee "$res/code.txt"
for i in $(seq 0 $((N - 1))); do
    f="$G5_GOLDEN_RUNS/$i/edm4hep.root"; [ -s "$f" ] || die "no input $f"
    mkdir -p "$T/in/$i"; ln -s "$(readlink -f "$f")" "$T/in/$i/edm4hep.root"
done
# page faults, and interrupts that tell other cores to drop address translations, for the whole node
counters() { grep -E "^(pgfault|pgfree|nr_tlb_remote_flush|numa_pages_migrated|numa_hint_faults) " /proc/vmstat
    awk '$1 == "TLB:" || $1 == "CAL:" {s = 0; for (i = 2; i <= NF && $i ~ /^[0-9]+$/; i++) s += $i; print $1, s}' /proc/interrupts; }
for a in $arms; do
    d="$T/runs"; rm -rf "$d"; bash "$here/link_runs.sh" "$T/in" "$d" "$N" || die "links"
    python3 "$here/make_config.py" digi --runs-dir "$d" --events-per-run "$EV" --runs "$N" --out "$res/cfg_$a.yaml" --set threads=4 \
        --set output_sim_with_tracks=false --set output_event_tracks=true --set "event_io_dir=$T/event_io" > /dev/null || die "config"
    python3 "$here/page_cache.py" drop "$T/in" | tee -a "$res/page_cache.txt"
    x=""; [ "${a%_sys}" = base ] || x="-e LD_PRELOAD=$T/writer.so"
    [ "${a%_sys}" = "$a" ] || x="$x -e ARROW_DEFAULT_MEMORY_POOL=system"
    stamp "arm $a"; counters > "$T/count0"
    python3 "$here/stage.py" digi --runs-dir "$d" --config "$res/cfg_$a.yaml" --units "0-$((N - 1))" --concurrency "$N" --events-per-unit "$EV" \
        --work "$T/work_$a" --result "$res/$a.json" --label "$a" --mounts "$G5_CML_MOUNTS:/tmp" --podman-extra "$x" > "$T/$a.out" 2>&1
    rc=$?; counters | paste -d' ' - "$T/count0" | awk '{printf "%s %.0f\n", $1, $2 - $4}' > "$res/counters_$a.txt"
    cp "$T/work_$a/units/0.log" "$res/log_$a.txt" 2>/dev/null
    [ $rc = 0 ] || { tail -5 "$T/$a.out"; tail -n 5 "$T/work_$a"/units/*.log | tail -40; die "arm $a"; }
    python3 -c "
import json, sys
r = json.load(open(sys.argv[1]))
print({k: r[k] for k in ('units_ok', 'node_ms_per_event_outer', 'node_ms_per_event_in_process', 'cpu_node_ms_per_event', 'peak_node_used_gib')})" "$res/$a.json"
    stamp "outputs: $(cat "$d"/*/particles.root | wc -c) bytes of particles.root, /tmp $(df -h --output=used /tmp | tail -1)"
    cp "$d/0/timing.csv" "$res/timing_$a.csv" 2>/dev/null
    inimage python3 "$here/fingerprint.py" make "$d" --root "$d" -o "$res/fp_$a.json.gz" --workers 64 2>&1 | tail -3
    [ -s "$res/fp_$a.json.gz" ] || die "fingerprint $a"
done
set -- $arms
for a in "${@:2}"; do echo "$1 and $a:"; inimage python3 "$here/fingerprint.py" compare "$res/fp_$1.json.gz" "$res/fp_$a.json.gz" --json "$res/cmp_$a.json" 2>&1 | tail -3; done
stamp "job done"
