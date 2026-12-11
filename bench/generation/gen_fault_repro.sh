#!/usr/bin/env bash
# One event-generation job of a channel exactly as a run starts it (seed, split, number of events, grids of a folding setting), with several builds.
#
#   stack/run_in_image.sh bash gen_fault_repro.sh <work dir> "<build>=<process dir> ..." "<arm>=<grids.tgz> ..." <task> ...
#
# Task: <arm>:<P dir>:<channel>:<split>:<seed>:<events>. Output: one line per job and build with the return code and the checksum of the events.
set -uo pipefail
w="$1"; builds="$2"; arms="$3"; shift 3
export HOME="$w"
for a in $arms; do mkdir -p "$w/arm_${a%%=*}"; [ -e "$w/arm_${a%%=*}/ok" ] || { tar --no-same-owner -xzf "${a#*=}" -C "$w/arm_${a%%=*}" && touch "$w/arm_${a%%=*}/ok"; }; done
one() {
    local b=$1 dir=$2 arm p c k seed nev d g rc s
    IFS=: read -r arm p c k seed nev <<< "$3"
    g="$w/arm_$arm/madgraph_process/SubProcesses/$p/GF$c"; s="$dir/madgraph_process/SubProcesses/$p"
    [ -x "$s/madevent_mintMC" ] || { echo "$b $3 no executable"; return; }
    # an own copy of the subprocess directory for every job: the seed file is shared otherwise
    d="$w/jobs/${b}_${arm}_${p}_${c}_${k}_${seed}/SubProcesses"; rm -rf "${d%/*}"; mkdir -p "$d"
    for f in "$dir"/madgraph_process/*; do [ "$(basename "$f")" = SubProcesses ] || ln -s "$f" "${d%/*}/"; done
    for f in "$dir"/madgraph_process/SubProcesses/*; do case "$(basename "$f")" in P*_*|randinit) ;; *) ln -s "$f" "$d/";; esac; done
    mkdir "$d/$p"; for f in "$s"/*; do case "$(basename "$f")" in G[FB]*|randinit|ajob*) ;; *) cp -a "$f" "$d/$p/";; esac; done
    echo "r=$seed" > "$d/randinit"; rm -f "$d/$p/randinit"; ln -s ../randinit "$d/$p/randinit"
    cd "$d/$p" && tr -d '\r' < "$s/ajob1" > ajob1
    mkdir "GF$c"; cp "$g"/{grid.MC_integer,mint_grids,res_1,input_app.txt} "GF$c/"
    local j="GF$c"; [ "$k" = 0 ] || { j="GF${c}_$k"; mkdir "$j"; for f in grid.MC_integer mint_grids res_1; do ln -s "../GF$c/$f" "$j/"; done; }
    sed "s/^1          ! MINT/2          ! MINT/" "$g/input_app.txt" > "$j/input_app.txt"
    echo "$nev" > "$j/nevts"
    bash ajob1 "$c" F "$k" 2 > job.out 2>&1; rc=$?
    echo "$b $3 rc=$rc events=$(grep -c '<event' "$j/events.lhe") lhe=$(sha256sum < "$j/events.lhe" | cut -c1-12) $(grep -h "Time spent in Total" "$j"/log*.txt | tr -s ' ') log=$d/$p/$j/log.txt"
}
for t in "$@"; do for b in $builds; do one "${b%%=*}" "${b#*=}" "$t" & done; done
wait
