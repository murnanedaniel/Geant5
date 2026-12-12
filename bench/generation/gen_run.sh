#!/usr/bin/env bash
# One MadGraph5_aMC@NLO generation run of the golden unit (FxFx ttbar + 0,1,2 jets, Pythia 8
# shower), inside the pinned image. The cards are set as the Release 1 production stage set
# them (bench/generation/gen_ttbar_release1.sh); the only additions are the number of cores
# of this run, the event split of the channels (nevt_job) and the split of the shower.
#
#   gen_run.sh <process dir or tarball> <work dir> <out dir> <events> <seed> <cores> [nevt_job] [shower_jobs]
#
# <process dir or tarball>: the compiled process with its integration grids. A directory is
# copied (compile once, copy per run), a tarball is unpacked. The work directory is deleted at
# the end; the HepMC output, the log and one line of JSON (run.json) go to <out dir>.
set -uo pipefail
src="${1:?process dir or tarball}"
work="${2:?work dir}"
out="${3:?out dir}"
events="${4:?events}"
seed="${5:?seed}"
cores="${6:?cores}"
nevt_job="${7:--1}"
shower_jobs="${8:-1}"
now() { date +%s.%N; }

mkdir -p "$work" "$out"
cd "$work" || exit 2
export HOME="$work"
t_start=$(now)
rm -rf process && mkdir process
if [ -d "$src" ]; then cp -a "$src" process/; else tar --no-same-owner -xzf "$src" -C process; fi
proc="$work/$(dirname "$(dirname "$(ls process/*/bin/generate_events | head -1)")")"
rm -f "$proc/RunWeb" "$proc/RunWeb.lock" "$proc/crashed"
t_staged=$(now)

# Release 1 per-run card settings (same expressions as gen_ttbar_release1.sh).
sed -i -E "s/^\s*\S+\s*=\s*nevents\b/ $events = nevents/; s/^\s*\S+\s*=\s*iseed\b/ $seed = iseed/; s/^\s*\S+\s*=\s*event_norm\b/ sum = event_norm/; s/^\s*\S+\s*=\s*ptj\b/ 20.0 = ptj/" "$proc/Cards/run_card.dat"
sed -i -E "s/^nevents\s*=\s*\S+/nevents      = $events/; s/^rnd_seed\s*=\s*\S+/rnd_seed     = $seed/; s/^Qcut\s*=\s*\S+/Qcut       = 40.0/; s/^time_shower_me_corrections\s*=\s*\S+/time_shower_me_corrections  = F/" "$proc/Cards/shower_card.dat"
# Levers: channel split of the event generation, split of the shower.
sed -i -E "s/^\s*\S+\s*=\s*nevt_job\b/ $nevt_job = nevt_job/" "$proc/Cards/run_card.dat"
sed -i -E "s/^nsplit_jobs\s*=\s*\S+/nsplit_jobs  = $shower_jobs/" "$proc/Cards/shower_card.dat"
# Cores of this run, and the tool paths of this image (the process may have been written by
# another build of the same image line; the compiled code needs FastJet only, see the docs).
cfg="$proc/Cards/amcatnlo_configuration.txt"
sp=/spack/opt/spack/linux-x86_64
setkey() { sed -i -E "/^\s*#?\s*$1\s*=/d" "$cfg"; echo "$1 = $2" >> "$cfg"; }
setkey run_mode 2
setkey nb_core "$cores"
setkey mg5_path "$(ls -d $sp/madgraph5amc-* | head -1)"
setkey pythia8_path "$(ls -d $sp/pythia8-* | head -1)"
setkey fastjet "$(ls $sp/fastjet-*/bin/fastjet-config | head -1)"
setkey ninja "$(ls -d $sp/gosam-contrib-*/lib | head -1)"
setkey collier "$(ls -d $sp/collier-*/lib | head -1)"
# Optional MadLoop settings (loop library order, stability thresholds): lines NAME=VALUE in a file MLPARAMS in
# the directory above the run's out dir. The value goes on the line after "#NAME" of Cards/MadLoopParams.dat.
mlp="$(dirname "$out")/MLPARAMS"
if [ -f "$mlp" ]; then
    # Both the card and the copy the executables read (with -x MadGraph does not rewrite the copy at launch).
    python3 - "$mlp" "$proc/Cards/MadLoopParams.dat" "$proc/SubProcesses/MadLoopParams.dat" <<'PY' || exit 3
import sys
req = dict(l.strip().split("=", 1) for l in open(sys.argv[1]) if "=" in l)
for card in sys.argv[2:]:
    lines = open(card).read().split("\n")
    for k, v in req.items():
        i = lines.index("#" + k)
        lines[i + 1] = v
    open(card, "w").write("\n".join(lines))
PY
fi
{ grep -E "= (nevents|iseed|event_norm|ptj|ickkw|parton_shower|ebeam1|req_acc|nevt_job)\b" "$proc/Cards/run_card.dat"
  grep -E "^(nevents|rnd_seed|Qcut|njmax|nsplit_jobs|time_shower_me_corrections)\b" "$proc/Cards/shower_card.dat"
  grep -E "^(run_mode|nb_core|mg5_path|pythia8_path|fastjet) =" "$cfg"
  [ -f "$mlp" ] && sed 's/^/MadLoop request: /' "$mlp"; } > "$out/cards_used.txt"

t_gen0=$(now)
# MadGraph can wait for ever: when a channel job could not start, and after a channel job failed (it then writes "Stop all computation", ends
# its other jobs and does not exit). A run without a new log line for G5_GEN_STALL seconds (the longest silence of a good run is below
# 10 minutes) is ended, and goes the way of a failed run. With a file END_FAILED in the directory above the run's out dir, a run is
# also ended 30 s after a failed channel job, if it still runs then.
( while sleep 20; do
    [ -f "$out/mg.log" ] || continue
    why=""
    if [ -e "$(dirname "$out")/END_FAILED" ] && grep -q "Stop all computation" "$out/mg.log"; then why="a channel job failed, run ended: $(grep -m 1 -o '[^ ]* [^ ]* [FB] [0-9]* [0-9]* launch ends with.*' "$out/mg.log")"; sleep 30
    elif [ $(( $(date +%s) - $(stat -c %Y "$out/mg.log") )) -gt "${G5_GEN_STALL:-1800}" ]; then why="no log line for ${G5_GEN_STALL:-1800} s, run ended"; fi
    [ -n "$why" ] || continue
    kill -0 -- "-$(cat "$work/pgid")" 2>/dev/null || break
    echo "$why" > "$out/stalled.txt"; kill -KILL -- "-$(cat "$work/pgid")"; break
  done ) &
watch=$!
( cd "$proc" && exec setsid bash -c 'echo $$ > "$1/pgid"; exec /usr/bin/time -v -o "$2/time.txt" ./bin/generate_events -oxf --name run_build' _ "$work" "$out" ) 2>&1 \
    | while IFS= read -r line; do echo "$EPOCHREALTIME $line"; done > "$out/mg.log"
rc=${PIPESTATUS[0]}
kill "$watch" 2>/dev/null
t_gen1=$(now)
# The MadLoop settings in force (SubProcesses/MadLoopParams.dat, read by the executables).
for k in MLReductionLib MLStabThres CTStabThres NRotations_DP NRotations_QP; do
    echo "MadLoop in force: $k = $(sed -n "/^#$k\$/{n;p}" "$proc/SubProcesses/MadLoopParams.dat" 2>/dev/null)"
done >> "$out/cards_used.txt"

ev="$proc/Events/run_build"
n_lhe=$(zcat "$ev"/events.lhe.gz 2>/dev/null | grep -c "<event")
n_out=0
bytes=0
i=0
for f in "$ev"/events_PYTHIA8_0*.hepmc*; do
    [ -f "$f" ] || continue
    n=$(zcat -f "$f" | grep -c "^E ")
    n_out=$((n_out + n))
    bytes=$((bytes + $(stat -c %s "$f")))
    mv "$f" "$out/events_$i.hepmc.gz"
    i=$((i + 1))
done
# Optional: keep the per-channel logs of the run (time per task, loop reduction statistics).
if [ "${G5_GEN_KEEP_LOGS:-0}" = 1 ]; then
    ( cd "$proc" && find SubProcesses -path '*/G*' \( -name '*log*.txt' -o -name nevts \) | tar -czf "$out/channel_logs.tgz" -T - )
fi
# Optional: the event-generation logs only (time per channel job), asked for by a file KEEP_LOGS in the
# directory above the run's out dir.
if [ -e "$(dirname "$out")/KEEP_LOGS" ] && [ ! -e "$out/channel_logs.tgz" ]; then
    ( cd "$proc" && ls SubProcesses/P*/G*/log_MINT2.txt SubProcesses/P*/G*/nevts 2>/dev/null | tar -czf "$out/channel_logs.tgz" -T - )
fi
# Optional: keep the parton-level events (LHE) too, to match events between two runs of the same seed.
# Asked for by G5_GEN_KEEP_LOGS or by a file KEEP_LHE in the directory above the run's out dir.
if [ "${G5_GEN_KEEP_LOGS:-0}" = 1 ] || [ -e "$(dirname "$out")/KEEP_LHE" ]; then
    cp "$ev/events.lhe.gz" "$out/events.lhe.gz" 2>/dev/null
fi
# Optional: the trial points written by the recorder of bench/generation/sampling/record_patch.py, with the sign of the
# weight and the S or H type of each accepted event of the channel, in the order of the events. Asked for by a file
# KEEP_G5REC in the directory above the run's out dir. One tar file per run.
if [ -e "$(dirname "$out")/KEEP_G5REC" ]; then
    ( cd "$proc" && for g in SubProcesses/P*/G*/; do
          [ -f "$g/g5rec.bin" ] || continue
          awk 'e==1 {print ($3<0 ? "-" : "+"); e=0} /^ *<event[ >]/ {e=1} /^#aMCatNLO/ {print "#", $2}' "$g/events.lhe" > "$g/g5rec_events.txt" 2>/dev/null
          echo "$g/g5rec.bin"; echo "$g/g5rec_events.txt"
      done | tar -cf "$out/g5rec.tar" -T - )
fi
# A run without merged events keeps its shower logs, the parton events and the state of the node, and ends with an
# error. MadGraph itself exits with 0 when the shower fails.
failed=0
if [ "$rc" != 0 ] || [ "$n_out" = 0 ]; then
    failed=1; [ "$rc" != 0 ] || rc=4
    mkdir -p "$out/failed"
    for f in "$proc"/*.log "$proc"/MCatNLO/RUN_PYTHIA8_*/{mcatnlo_run*.log,Pythia8.cmd,shower.sh,shower_card.dat}; do
        [ -f "$f" ] && cp "$f" "$out/failed/"
    done
    { df -h "$work"; free -g; ls -laL "$proc"/MCatNLO/RUN_PYTHIA8_* "$ev"; ls /spack/opt/spack/linux-x86_64/lhapdf-*/share/LHAPDF; } > "$out/failed/node_state.txt" 2>&1
    if [ -f "$ev/events.lhe.gz" ]; then cp "$ev/events.lhe.gz" "$out/events.lhe.gz"
    elif [ -f "$ev/events.lhe" ]; then gzip -c "$ev/events.lhe" > "$out/events.lhe.gz"; fi
fi
cd "$out" && rm -rf "$work"
t_end=$(now)

python3 - "$out/run.json" <<PY
import json, re, sys
marks, fxfx, xs = {}, [], None
lines = open("$out/mg.log", errors="replace").read().splitlines()
for k, line in enumerate(lines):
    m = re.match(r"(\d+\.\d+) (.*)", line)
    if not m:
        continue
    t, msg = float(m.group(1)), m.group(2)
    for key, pat in (("me_start", "Generating events"), ("me_end", "Collecting events"),
                     ("shower_start", "Showering events"), ("run_complete", "Run complete")):
        if pat in msg and key not in marks:
            marks[key] = t
    if "FxFx  Cross-Section" in msg:
        for nxt in lines[k + 1:k + 4]:
            mm = re.search(r"\s([-0-9.eE+]+) pb\.", nxt)
            if mm:
                fxfx.append(float(mm.group(1)))
                break
    mm = re.search(r"Total cross section:\s+([-0-9.eE+]+) \+- ([-0-9.eE+]+) pb", msg)
    if mm and "me_end" in marks:
        xs = [float(mm.group(1)), float(mm.group(2))]
tt = {}
try:
    for line in open("$out/time.txt"):
        if "Maximum resident" in line:
            tt["max_rss_kb"] = int(line.split(":")[-1])
        if "User time" in line:
            tt["user_s"] = float(line.split(":")[-1])
        if "System time" in line:
            tt["sys_s"] = float(line.split(":")[-1])
except OSError:
    pass
res = {"seed": $seed, "events_requested": $events, "cores": $cores, "nevt_job": $nevt_job,
       "shower_jobs": $shower_jobs, "rc": $rc, "events_lhe": $n_lhe, "events_out": $n_out,
       "hepmc_bytes": $bytes, "t_start": $t_start, "t_staged": $t_staged, "t_gen0": $t_gen0,
       "t_gen1": $t_gen1, "t_end": $t_end, "marks": marks, "fxfx_xs_pb_as_printed": fxfx,
       "lhe_xs_pb": xs, "time_v": tt, "host": "${G5_HOST:-$(hostname)}"}
json.dump(res, open(sys.argv[1], "w"))
PY
[ "$failed" = 0 ] || { echo "no merged events, logs in $out/failed" >&2; exit 4; }
exit 0
