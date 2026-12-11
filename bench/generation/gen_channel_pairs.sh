#!/usr/bin/env bash
# The same channel jobs with two builds of the process, side by side on one node: CPU per task of
# event generation, and checksums of the events, the integration grids and the cross-sections.
#
#   stack/run_in_image.sh bash gen_channel_pairs.sh <work dir> <build a.tgz> <build b.tgz> <task file> [<seconds per grid step>]
#
# Task file, one line per pair; "wait" lets the tasks before it end first:
#   events <P directory> <channel> <events> <repeat>   step 2 from the stored grids; the repeat number shifts the seed
#   grid   <P directory> <channel> <0|01> [<n>x<m>]    step 0, or steps 0 and 1, from nothing, with the settings of the
#                                                      process or with n points and m iterations
# The last number of a res file is the time of the job and is left out of its checksum.
# Every job has one physical core; the two builds swap neighbouring cores from one task to the next. Output: one
# line per job on stdout, the logs stay in the work directory.
set -uo pipefail
w="${1:?work dir}"; a="${2:?build a}"; b="${3:?build b}"; tasks="$(realpath "${4:?task file}")"; lim="${5:-900}"
mkdir -p "$w" && cd "$w" || exit 2
w="$PWD"
rm -f failed
export HOME="$w"
for v in a b; do
    [ -d $v ] && continue
    mkdir $v && tar -xzf "${!v}" -C $v || exit 1
    for p in $v/madgraph_process/SubProcesses/P0_*; do
        echo "r=81000003" > "$p/randinit"
        ( cd "$p" && tr -d '\r' < ajob1 > ajob_t && { [ -d MadLoop5_resources ] || tar -xzf MadLoop5_resources.tar.gz; } )
    done
done
sum() { [ -f "$1" ] && sha256sum < "$1" | cut -c1-16 || echo none; }
timers() { grep "Time spent in" log.txt | tr ':' ' ' | awk '{printf "%s=%.2f ", $4, $5}'; }
one() {  # one job: build core kind P channel x y
    local v=$1 core=$2 kind=$3 p=$4 c=$5 x=$6 k=${7:-0} d rc t0 f s
    cd "$w/$v/madgraph_process/SubProcesses/$p" || { echo "$p $c $x $k $v no directory" >> "$w/failed"; return 1; }
    if [ "$kind" = events ]; then
        d=GF${c}_$k; rm -rf "$d"; mkdir "$d"
        for f in grid.MC_integer mint_grids res_1; do ln -s "$PWD/GF$c/$f" "$d/"; done
        sed "s/^0\.[0-9]* /0.03 /; s/^1          ! MINT/2          ! MINT/" "GF$c/input_app.txt" > "$d/input_app.txt"
        echo "$x" > "$d/nevts"
        taskset -c "$core" bash ajob_t "$c" F "$k" 2 > /dev/null 2>&1; rc=$?
        cd "$d" || { echo "$p $c $x $k $v no directory" >> "$w/failed"; return 1; }
        [ "$rc" = 0 ] && [ -s events.lhe ] || echo "$p $c $x $k $v" >> "$w/failed"
        echo "events $p $c $x $k $v rc=$rc n=$(grep -c '<event' events.lhe) events.lhe=$(sum events.lhe) $(timers)"
    else
        d=GF${c}_9000; rm -rf "$d"; mkdir "$d"
        for s in $(sed 's/./& /g' <<< "$x"); do
            if [ "$s" = 0 ]; then sed "s/^0\.[0-9]* /0.03 /; s/^1          ! MINT/0          ! MINT/" "GF$c/input_app.txt" > "$d/input_app.txt"
            else cp "GF$c/input_app.txt" "$d/input_app.txt"; fi
            # a fixed number of points and iterations, for channels whose full grid step is too long
            [ "$k" = 0 ] || sed -i "1s/.*/${k/x/ }      ! points, iterations/" "$d/input_app.txt"
            t0=$(date +%s)
            timeout "$lim" taskset -c "$core" bash ajob_t "$c" F 9000 "$s" > /dev/null 2>&1; rc=$?
            ( cd "$d" && echo "grid $p $c step$s - $v rc=$rc s=$(( $(date +%s) - t0 )) mint_grids=$(sum mint_grids) MC_integer=$(sum grid.MC_integer) results=$(awk '{NF--; print}' "res_$s.dat" 2>/dev/null | sha256sum | cut -c1-16) abs=$(awk '{print $1; exit}' "res_$s.dat" 2>/dev/null) xsec=$(awk '{print $3; exit}' "res_$s.dat" 2>/dev/null) $(timers)" )
            [ "$rc" = 0 ] && [ -s "$d/res_$s.dat" ] || { echo "$p $c step$s $v" >> "$w/failed"; break; }
        done
    fi
}
mapfile -t cpus < <(python3 -c 'import os; print(*sorted(os.sched_getaffinity(0))[:128], sep="\n")')
i=0
while read -r kind p c x k; do
    case "$kind" in
    wait) wait; continue ;;
    events|grid) ;;
    *) continue ;;
    esac
    n=$(( 2 * i % (${#cpus[@]} - 1) ))
    if [ $(( (i / 6 + i) % 2 )) = 0 ]; then ca=$n; cb=$((n + 1)); else ca=$((n + 1)); cb=$n; fi
    ( one a "${cpus[$ca]}" "$kind" "$p" "$c" "$x" "${k:-0}" < /dev/null ) &
    ( one b "${cpus[$cb]}" "$kind" "$p" "$c" "$x" "${k:-0}" < /dev/null ) &
    i=$((i + 1))
done < "$tasks"
wait
[ ! -s "$w/failed" ] || { echo "failed tasks:"; cat "$w/failed"; exit 1; }
echo "all tasks ended"
