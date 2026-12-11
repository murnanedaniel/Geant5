#!/usr/bin/env bash
# window_gate_node.sh with every large file on the memory-backed /tmp of the node: nothing is written to scratch.
#   window_gate_tmp_node.sh <result dir> <variant of buildopt_variants.sh> <run id>...      (6 runs: about 190 GB in /tmp)
# The environment is that of window_gate_node.sh. With G5_WINDOW_REF_SUMMARIES and G5_WINDOW_REF_CHAIN the summaries of
# an existing windowed reference are used; otherwise the reference chain runs here too and needs the same space again.
# Kept in <result dir>: summaries, stage records, checks, node_memory_*.txt, and per run in runs/<id>/ the Geant4 log
# (gzip), its markers, window.json and pandora_slices.json. Everything else is gone after the batch: the Geant4 and
# chain files of the batch are removed from /tmp once all checks have passed, to make room for the next batch on the
# node. If anything fails they stay until the job ends, and the logs are copied.
# bench/gate/check_outputs.py reads every table in full before that.
# G5_GATE_LAYERS=<dir>: also the calorimeter layers (bench/em_layers.py) and the HCal cells (bench/pileup_overlay.py) of every run, of the
# candidate and of the reference after the same window, made again from G5_WINDOW_REF_G4. Files are cleared only if all of these are complete.
res="${1:?result dir}"; v="${2:?variant}"; shift 2
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; h="$(hostname)"; tag="$h-$1"
: "${G5_SCRATCH:?}" "${G5_PLUGIN_PATH:?}" "${G5_ANALYSIS_PYTHON:?}" "${G5_WINDOW_REF_G4:?}" "${G5_CML_MOUNTS:?}"
mkdir -p "$res/runs"
top="/tmp/g5gate_${SLURM_JOB_ID:-$$}_$1"; mkdir -p "$top"
# the plugin and the window program may be on the real scratch: keep it visible in the container
export G5_EXTRA_MOUNTS="${G5_EXTRA_MOUNTS:+$G5_EXTRA_MOUNTS:}$G5_SCRATCH" G5_CML_MOUNTS="$G5_CML_MOUNTS:/tmp" G5_SCRATCH="$top"
need="${G5_TMP_NEED_GB:-$((32 * $#))}"; free="$(df -BG --output=avail /tmp | tail -1 | tr -dc 0-9)"
echo "$(date +%T) /tmp: $free GB free, $need GB needed for $# runs"
[ "$free" -ge "$need" ] || { echo "not enough space in /tmp"; exit 5; }
# time, used memory (with /tmp), part of it in /tmp and other shared memory, free space of /tmp; GB, every 5 s
( while sleep 5; do
    awk -v t="$(date +%s)" -v f="$(df -BM --output=avail /tmp | tail -1 | tr -dc 0-9)" '/^MemTotal/{a=$2} /^MemAvailable/{b=$2} /^Shmem:/{c=$2}
        END{printf "%d %.1f %.1f %.1f\n", t, (a-b)/1048576, c/1048576, f/1024}' /proc/meminfo
done > "$res/node_memory_$tag.txt" ) & mon=$!
trap 'kill $mon 2>/dev/null' EXIT
bash "$here/window_gate_node.sh" "$res" "$v" "$@"; rc=$?
marked=0; [ $rc = 7 ] && { marked=7; rc=0; }   # only a check on the options failed: the later steps still run, and the batch fails at the end
out="$top/window_gate"; lost=0
for r in "$@"; do
    d="$res/runs/$r"; mkdir -p "$d"
    for f in "$out/cand_g4/run_$r"/{run.json,.done} "$out/cand_chain/runs/$((r - 1000))"/{window.json,pandora_slices.json,digi_provenance.json}; do
        [ ! -e "$f" ] || cp "$f" "$d/$(basename "$f" | sed 's/^\.done$/done.txt/')" || lost=1
    done
    [ ! -e "$out/cand_g4/run_$r/ddsim.log" ] || gzip -c "$out/cand_g4/run_$r/ddsim.log" > "$d/ddsim.log.gz" || lost=1
done
if [ $rc = 0 ]; then
    "$G5_ANALYSIS_PYTHON" "$here/../gate/check_outputs.py" --runs "$@" --events "${G5_REF_EVENTS:-1280}" \
        --arm "cand:$out/cand_g4:$out/cand_chain/runs:$res/summaries_cand" --json "$res/check_outputs_$tag.json" > "$res/check_outputs_$tag.txt" 2>&1; rc=$?
    tail -1 "$res/check_outputs_$tag.txt"
fi
if [ $rc = 0 ] && [ -n "${G5_GATE_LAYERS:-}" ]; then
    bash "$here/gate_layers.sh" "$res" "$out/cand_chain/runs" "$G5_GATE_LAYERS" "$@"; rc=$?
fi
kill $mon 2>/dev/null; wait $mon 2>/dev/null
awk '{if($2>m)m=$2; if($3>s)s=$3; if(f==""||$4<f)f=$4} END{printf "peak memory in use %.0f GB, of it up to %.0f GB shared (/tmp), least free space in /tmp %.0f GB, %d samples\n", m, s, f, NR}' \
    "$res/node_memory_$tag.txt" | tee "$res/node_memory_$tag.summary"
[ $lost = 0 ] || { echo "a log or record could not be kept"; rc=6; }
[ $rc = 0 ] && rc=$marked
[ $rc = 0 ] || { echo "$(date +%T) runs $*: failed, rc=$rc, files stay in $top until the job ends"; exit $rc; }
case "$top" in /tmp/g5gate_*) rm -rf "$top";; esac
echo "$(date +%T) runs $*: done, kept in $res"
