#!/usr/bin/env bash
# One node: which functions hold the CPU of a fully packed generation node. User-space cycles, flat (no call stacks).
#   generation_profile_job.sh <process tarball> <result dir> [FFLAGS, "" = profile the tarball as it is]
# With FFLAGS the process is first recompiled with them and with the symbols of madevent_mintMC kept.
# PROF_SLOTS, PROF_CORES, PROF_EVENTS, PROF_SEED, PROF_FREQ: layout and sampling rate per hardware thread.
# PROF_PERIOD=<cycles>: a fixed sampling period instead of a frequency, so that samples are proportional to cycles.
# PROF_STACKS=1: call stacks by frame pointer (the process needs -fno-omit-frame-pointer); the stacks of madevent_mintMC
# in the window are folded into stacks.tsv.gz (bench/generation/gen_fold_stacks.py).
# The perf data stay in /tmp. The HepMC files go to $PROF_OUT and
# are replaced by per-event summaries at the end. The run is not a timing row: perf is running.
set -uo pipefail
tarball="${1:?process tarball}"; res="${2:?result dir}"; ff="${3:-}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"; gen="$repo/bench/generation"
slots="${PROF_SLOTS:-16}"; cores="${PROF_CORES:-16}"; events="${PROF_EVENTS:-17500}"; seed="${PROF_SEED:-84000003}"; freq="${PROF_FREQ:-5}"
[ ! -e "$res/runs" ] || { echo "$res holds an earlier profile" >&2; exit 2; }
scr="$(mktemp -d /tmp/g5genprof.XXXXXX)"; out="${PROF_OUT:?dir for the run outputs}"; mkdir -p "$res" "$out" "$scr/g4" "$scr/symfs" "$scr/tpl"
trap 'rm -rf "$scr"' EXIT
export G5_G4DATA="$scr/g4"
stamp() { echo "$(date +%T) $(hostname) $*"; }
cd "$scr" || exit 1
tar --no-same-owner -xzf "$tarball" -C "$scr/tpl" || exit 1
if [ -n "$ff" ]; then
    stamp "compile $ff"
    G5_MOUNTS="$scr" "$repo/stack/run_in_image.sh" env G5_NOSTRIP=1 bash "$gen/gen_build_process.sh" flags "$scr/tpl" "$scr/prof.tgz" "$ff" > "$res/compile.log" 2>&1 \
        || { stamp "compile failed"; tail -5 "$res/compile.log"; exit 1; }
    tarball="$scr/prof.tgz"; rm -rf "$scr/tpl" "$scr/tpl_prof"; mkdir "$scr/tpl"; tar --no-same-owner -xzf "$tarball" -C "$scr/tpl" || exit 1
fi
exe="$(ls "$scr"/tpl/*/SubProcesses/P0_gg_ttx*/madevent_mintMC | head -1)"
stamp "symbols in $(basename "$(dirname "$exe")"): $(nm "$exe" 2>/dev/null | wc -l)"
[ -z "$ff" ] || [ "$(nm "$exe" 2>/dev/null | wc -l)" -gt 1000 ] || { stamp "no symbols"; exit 1; }
for mm in 256 128 64 32 16; do perf record -e cycles:u -F "$freq" -m $mm -o "$scr/try.data" -- true > "$scr/try.log" 2>&1 && break; mm=0; done
[ $mm != 0 ] || { cat "$scr/try.log"; stamp "perf does not work here"; exit 1; }
off="$(python3 -c 'import time; print("%.6f" % (time.time() - time.monotonic()))')"   # perf clock to the run marks
stamp "pack $slots x $cores x $events, $freq Hz, $mm buffer pages"
rate=(-F "$freq"); [ -z "${PROF_PERIOD:-}" ] || rate=(-c "$PROF_PERIOD")
cg=(); [ "${PROF_STACKS:-0}" != 1 ] || cg=(-g)
stamp "perf ${rate[*]} ${cg[*]}"
# PROF_KEEP_LOGS=1: the runs keep their channel logs (MadGraph's task timers), copied to $res/runs.
[ "${PROF_KEEP_LOGS:-0}" != 1 ] || { mkdir -p "$out/pack" && touch "$out/pack/KEEP_LOGS"; } || exit 1
perf record -e cycles:u "${rate[@]}" "${cg[@]}" -k CLOCK_MONOTONIC -m $mm -o "$scr/perf.data" -- \
    bash "$gen/gen_node.sh" profile "$res/pack.json" "$tarball" "$out/pack" "$slots" "$cores" "$events" "$seed" 60 50 1 "$slots" > "$res/perf_record.log" 2>&1
rc=$?; stamp "pack rc=$rc, perf data $(stat -c %s "$scr/perf.data") bytes"
[ "$rc" = 0 ] && python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(d["runs_failed"]!=[] or d["runs_ok"]!=int(sys.argv[2]))' "$res/pack.json" "$slots" || { stamp "pack incomplete, no profile"; exit 1; }
for k in "$out"/pack/run_*; do mkdir -p "$res/runs/$(basename "$k")"; cp "$k"/{run.json,time.txt} "$res/runs/$(basename "$k")/" || exit 1
    [ "${PROF_KEEP_LOGS:-0}" != 1 ] || cp "$k/channel_logs.tgz" "$res/runs/$(basename "$k")/" || exit 1; done
cp "$out/pack/node_samples.txt" "$out/pack/node.json" "$res/" || exit 1
# Objects by path: the process executables from the template, everything else from the image.
perf script -i "$scr/perf.data" --show-mmap-events -F comm,time,ip 2>/dev/null | grep -o ' r-xp .*\| --xp .*' | sed 's/^ ..xp //; s/^ --xp //' | sort -u > "$scr/dsos.txt" || { stamp "no list of mapped files"; exit 1; }
grep "/SubProcesses/" "$scr/dsos.txt" | while read -r d; do
    s="$(ls -d "$scr"/tpl/*/SubProcesses)/${d#*/SubProcesses/}"; [ -f "$s" ] && mkdir -p "$scr/symfs$(dirname "$d")" && ln -sf "$s" "$scr/symfs$d"; done
[ "$(find "$scr/symfs" -name madevent_mintMC | wc -l)" -ge 1 ] && ! grep "/SubProcesses/.*madevent_mintMC" "$scr/dsos.txt" | while read -r d; do [ -e "$scr/symfs$d" ] || echo "$d"; done | grep . \
    || { stamp "channel programs without symbols"; exit 1; }
grep "^/" "$scr/dsos.txt" | grep -v "/SubProcesses/" > "$scr/libs.txt"
G5_MOUNTS="$scr" "$repo/stack/run_in_image.sh" bash "$repo/bench/telemetry/make_symfs.sh" "$scr/libs.txt" "$scr/symfs" || { stamp "no symbols of the image"; exit 1; }
read -r lo hi < <(python3 - "$res/runs" "$off" "$slots" <<'P'
import json, sys
o = float(sys.argv[2]); m = []
for k in range(int(sys.argv[3])):
    r = json.load(open("%s/run_%d/run.json" % (sys.argv[1], k))); x = r["marks"]; m.append(x)
    if r["rc"] or not r["events_out"] > 0 or not 0 < x["me_start"] < x["me_end"] < x["shower_start"] < x["run_complete"] < float("inf"): sys.exit("run %d not complete" % k)
lo, hi = max(x["me_start"] for x in m) - o, min(x["me_end"] for x in m) - o
if lo < hi: print(lo, hi)
P
)
[ -n "${hi:-}" ] || { stamp "no window in which every run generates events"; exit 1; }
stamp "window $lo $hi"
if [ "${PROF_STACKS:-0}" = 1 ]; then
    perf script -i "$scr/perf.data" --symfs "$scr/symfs" --ns -F comm,time,ip,sym,dso 2> "$res/perf_script.err" | python3 "$gen/gen_fold_stacks.py" --lo "$lo" --hi "$hi" --out "$res/stacks.tsv" || { stamp "stacks not folded"; exit 1; }
    gzip -f "$res/stacks.tsv" || exit 1
else
perf script -i "$scr/perf.data" --symfs "$scr/symfs" --ns -F comm,time,ip,sym,dso 2> "$res/perf_script.err" | python3 "$gen/gen_fold_perf.py" --lo "$lo" --hi "$hi" --out "$res/counts.tsv" || { stamp "profile not folded"; exit 1; }
fi
perf report -i "$scr/perf.data" --stats > "$res/perf_stats.txt" 2>/dev/null || { stamp "perf report failed"; exit 1; }   # lost samples and their total
grep -qi "SAMPLE events" "$res/perf_stats.txt" || { stamp "no sample statistics"; exit 1; }
gzip -f "$res/perf_script.err" || exit 1; [ ! -f "$res/counts.tsv" ] || gzip -f "$res/counts.tsv" || exit 1
# Per-event summaries, then the HepMC file of a run is dropped. A run whose summary is not complete keeps its file.
bash "$gen/gen_summarise.sh" "$out/pack" "$res/summaries" "${PROF_ID:-0}" > "$res/summaries.log" 2>&1 < /dev/null || { stamp "summaries incomplete"; exit 1; }
stamp "job done"
