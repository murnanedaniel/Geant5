#!/usr/bin/env bash
# Second grid step of a finished process for several folding settings, side by side, inside the pinned image.
#
#   gen_fold_grids.sh <process tarball with grids> <work dir> <out dir> <cores per arm> <name>:<xi>,<y>,<phi>:<req_acc> ...
#
# Every arm is a copy of the process with its own `folding` and `req_acc` in the run card. The first grid step is the same for
# all settings (MadGraph makes it without folding), so it is kept. The second step starts from the grids of the process: the
# file mint_grids of a finished process also holds the envelope (lines MAX), which the second step does not read, so these lines are
# removed. gen_resume_grids.py then runs the channels without a result of the second step.
# Result per arm: <out dir>/grids_<name>.tgz, to be unpacked over the same process (cards, grids, channel results, job status), and
# <name>.json with the cross-sections and the CPU time of the step.
# G5_FOLD_DONE="<tgz> ...": finished channels of earlier runs of the same setting (one setting per call), these are not run again.
# G5_FOLD_ONLY="P0_x/GF1.0 ..." limits the step to these channels (test).
set -uo pipefail
src="${1:?process tarball}"; work="${2:?work dir}"; out="${3:?out dir}"; cores="${4:?cores per arm}"; shift 4
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
sp=/spack/opt/spack/linux-x86_64
mkdir -p "$work" "$out"

arm() {
    local v name="${1%%:*}" fold acc w t0 t1 rc n
    fold="$(echo "$1" | cut -d: -f2)"; acc="$(echo "$1" | cut -d: -f3)"
    w="$(mktemp -d "$work/$name.XXXXXX")" && cd "$w" && tar --no-same-owner -xzf "$src" || return 1
    export HOME="$w"
    local proc="$w/madgraph_process" c cfg
    c="$proc/Cards/run_card.dat"; cfg="$proc/Cards/amcatnlo_configuration.txt"
    sed -i -E "s/^ *[0-9]+, *[0-9]+, *[0-9]+ = folding/ ${fold//,/, } = folding/; s/^ *\S+ = req_acc / $acc = req_acc /; s/^\s*\S+\s*=\s*nevents\b/ 0 = nevents/" "$c"
    grep -qE "^ ${fold//,/, } = folding" "$c" && grep -qE "^ $acc = req_acc " "$c" || { echo "$name: run card not set" >&2; return 1; }
    for k in "mg5_path $(ls -d $sp/madgraph5amc-* | head -1)" "pythia8_path $(ls -d $sp/pythia8-* | head -1)" "fastjet $(ls $sp/fastjet-*/bin/fastjet-config | head -1)"; do
        sed -i -E "/^\s*#?\s*${k%% *}\s*=/d" "$cfg"; echo "${k%% *} = ${k#* }" >> "$cfg"
    done
    # The channels come from the lists of the process (first line of P*/channels.txt). All of them need finished grids in the source.
    for p in "$proc"/SubProcesses/P*/; do
        [ -s "$p/channels.txt" ] || { echo "$name: $p has no channel list" >&2; return 1; }
        for c in $(head -1 "$p/channels.txt"); do echo "$(basename "$p")/GF$c"; done
    done | sort > "$w/manifest.txt" || return 1
    [ -s "$w/manifest.txt" ] && cmp -s "$w/manifest.txt" <(cd "$proc/SubProcesses" && ls -d P*/GF* | sort) || { echo "$name: channel lists and channel directories differ" >&2; return 1; }
    for n in ${G5_FOLD_ONLY:-}; do grep -qxF "$n" "$w/manifest.txt" || { echo "$name: $n is no channel of the process" >&2; return 1; }; done
    for n in $(cat "$w/manifest.txt"); do
        d="$proc/SubProcesses/$n"
        [ -s "$d/res_1.dat" ] && [ -s "$d/mint_grids" ] || { echo "$name $n: no finished grids in the source" >&2; return 1; }
        echo "$n $(md5sum < "$d/mint_grids")" >> "$w/source_sums.txt"
        [ -z "${G5_FOLD_ONLY:-}" ] || [[ " $G5_FOLD_ONLY " == *" $n "* ]] || continue
        rm -f "$d/res_1.dat" "$d/res_1" "$d/log_MINT1.txt" "$d/log.txt"
        sed -i '/^ *MAX/d' "$d/mint_grids"
        # The step starts the bound of the virtual part from the fifth number of SUM and may only double it, so a zero stays zero. A finished
        # process has a zero there when the first iteration of its second step had no virtual evaluation. Every virtual trial would
        # then be accepted (docs/benchmarks/generation_folding.md). The value of the first grid step takes its place, as in a normal run.
        if awk '$1 == "SUM" {exit !($6 == 0)}' "$d/mint_grids"; then
            v="$(sed -n 's/^accumulated results ABS virtual *= *\([^ ]*\) .*/\1/p' "$d/log_MINT0.txt" | tail -1)"
            awk -v v="${v:-0}" 'BEGIN {exit !(v > 0)}' || { echo "$name $n: no virtual cross-section of the first step" >&2; return 1; }
            awk -v v="$v" '$1 == "SUM" {$6 = v} {print}' "$d/mint_grids" > "$d/mint_grids.new" && mv "$d/mint_grids.new" "$d/mint_grids"
            echo "$name $n: start of the virtual bound set to $v" | tee -a "$out/$name.virtual_start.txt"
        fi
        echo "$n" >> "$w/channels.txt"
    done
    [ -s "$w/channels.txt" ] || { echo "$name: no channel to run" >&2; return 1; }
    [ -n "${G5_FOLD_ONLY:-}" ] || cmp -s "$w/channels.txt" "$w/manifest.txt" || { echo "$name: not all channels are in the list" >&2; return 1; }
    # Finished channels of earlier runs of this setting (the run card in the file has to name the same folding; its req_acc is written down); a later file of the list does not replace a channel of an earlier one.
    for f in ${G5_FOLD_DONE:-}; do
        tar -xzOf "$f" madgraph_process/Cards/run_card.dat > "$w/card.txt" 2>/dev/null && grep -qE "^ ${fold//,/, } = folding" "$w/card.txt" \
            || { echo "$name: $f has no run card with folding $fold" >&2; return 1; }
        acc_done="$(sed -n -E 's/^ *(\S+) = req_acc .*/\1/p' "$w/card.txt")"
        tar -tzf "$f" | sed -n 's#.*SubProcesses/\(P[^/]*/GF[^/]*\)/res_1.dat$#\1#p' | while read -r n; do
            [ -f "$proc/SubProcesses/$n/res_1.dat" ] || echo "madgraph_process/SubProcesses/$n"
        done > "$w/take.txt"
        echo "$name: $(wc -l < "$w/take.txt") channels from $(basename "$f")"
        [ ! -s "$w/take.txt" ] || tar --no-same-owner -xzf "$f" -C "$w" --wildcards -T <(sed 's#$#/*#' "$w/take.txt") || return 1
        # Grids equal to those of the source were never run for this setting.
        while read -r n; do n="${n#madgraph_process/SubProcesses/}"
            ! grep -qxF "$n $(md5sum < "$proc/SubProcesses/$n/mint_grids")" "$w/source_sums.txt" || { echo "$name $n: $f holds the grids of the source" >&2; return 1; }
        done < "$w/take.txt"
        # MadGraph copies the log of every channel into one file. Where the log was not saved, a note takes its place.
        while read -r n; do [ -f "$w/$n/log_MINT1.txt" ] || echo "log not kept, see $(basename "$f")" > "$w/$n/log_MINT1.txt"; done < "$w/take.txt"
        sed "s#^madgraph_process/SubProcesses/##; s#\$# $(basename "$f" .tgz) req_acc $acc_done#" "$w/take.txt" >> "$out/$name.sources.txt"
    done
    rm -f "$proc/RunWeb" "$proc/SubProcesses/job_status.pkl"
    t0=$(date +%s)
    python3 "$here/gen_resume_grids.py" "$proc" --nb-core "$cores" > "$out/$name.log" 2>&1
    rc=$?; t1=$(date +%s)
    [ "$rc" = 0 ] && [ -f "$proc/SubProcesses/job_status.pkl" ] || { echo "$name: grid step failed, rc $rc" >&2; return 1; }
    python3 - "$w" "$name" "$fold" "$acc" "$((t1 - t0))" > "$out/$name.json" <<'PY' || return 1
import json, re, sys
w, name, fold, acc, wall = sys.argv[1:]
sp = w + "/madgraph_process/SubProcesses/"
cpu, longest, missing, tasks = 0.0, 0.0, [], {}
ch = open(w + "/channels.txt").read().split()
for c in ch:
    try:
        t = open(sp + c + "/log_MINT1.txt", errors="replace").read()
        v = float(open(sp + c + "/res_1.dat").read().split()[6])   # the same number as "Time spent in Total" of the log
    except (OSError, IndexError):
        missing.append(c)
        continue
    cpu += v
    longest = max(longest, v)
    for k, x in re.findall(r"Time spent in (\w+)\s*:?\s*([\d.Ee+-]+)", t):
        tasks[k] = tasks.get(k, 0) + float(x)
tab = open(sp + "res_1.txt").read()
a, n = re.search(r"Total ABS and\s*Total:\s*(\S+) \+- *(\S+).*\s+(\S+) \+- *(\S+)", tab).groups()[::2]
ea, en = re.search(r"Total ABS and\s*Total:\s*(\S+) \+- *(\S+).*\s+(\S+) \+- *(\S+)", tab).groups()[1::2]
a, n, ea, en = map(float, (a, n, ea, en))
print(json.dumps({"arm": name, "folding": fold, "req_acc": float(acc), "channels": len(ch), "channels_without_log": missing,
                  "abs_pb": a, "abs_err_pb": ea, "xs_pb": n, "xs_err_pb": en, "f_parton": (1 - n / a) / 2,
                  "cpu_s": cpu, "longest_channel_s": longest, "wall_s": int(wall), "cpu_s_by_task": tasks}, indent=1))
sys.exit(1 if missing else 0)
PY
    # Every channel needs a finite positive bound for the virtual part.
    for n in $(cat "$w/channels.txt"); do
        awk '$1 == "MAX" && NF == 2 {v = $2} END {exit !(v > 0 && v < 1e30)}' "$proc/SubProcesses/$n/mint_grids" || { echo "$name $n: no positive bound for the virtual part" >&2; return 1; }
    done
    # Only the channels of this run go into the file. gen_fold_process.sh refuses a file without all channels.
    ( cd "$w" && for n in $(cat channels.txt); do ls madgraph_process/SubProcesses/$n/{mint_grids,grid.MC_integer,res_1.dat} && ls madgraph_process/SubProcesses/$n/{res_0*,res_1,results.dat,input_app.txt} 2>/dev/null
        [ -s "madgraph_process/SubProcesses/$n/mint_grids" ] && [ -s "madgraph_process/SubProcesses/$n/res_1.dat" ] || exit 1; done > files.txt ) || { echo "$name: files of a channel are missing" >&2; return 1; }
    cd "$w" && tar -czf "$out/grids_$name.tgz.part" madgraph_process/Cards madgraph_process/Events madgraph_process/SubProcesses/job_status.pkl madgraph_process/SubProcesses/res_1.txt \
        -T files.txt && mv "$out/grids_$name.tgz.part" "$out/grids_$name.tgz" || return 1
    cd / && rm -rf "$w"
    echo "$(date -u +%T) UTC $name done"
}

[ "$(printf '%s\n' "$@" | cut -d: -f1 | sort | uniq -d | wc -l)" = 0 ] || { echo "two arms with the same name" >&2; exit 2; }
for a in "$@"; do [[ "$a" =~ ^[A-Za-z0-9_]+:[1248],[1248],[1248]:[0-9.]+$ ]] || { echo "arm $a: wrong format" >&2; exit 2; }; done
pids=(); fail=0
for a in "$@"; do arm "$a" & pids+=($!); done
for p in "${pids[@]}"; do wait "$p" || fail=1; done
exit $fail
