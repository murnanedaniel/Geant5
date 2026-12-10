#!/usr/bin/env bash
# One node: the truth links of the readout window in the job, on a DD4hep of choice (docs/benchmarks/readout_window.md).
#   bench/jobs/readout_links_node.sh <result dir>
# A narrow window removes most particles, so most links change. Every file with the window has to be bit-identical to the
# file of the same events without it after bench/window/readout_window (bench/gate/bitwise.py: every link included).
#   1. K_SINGLE (default 16) golden events, one per process, one thread, windows K_WINDOWS
#   2. golden events 0 to 255 at 16 x 16 with the window K_WIDE (default 0.02 ns)
# G5_PROD_TAR, G5_PROD_MT_TAR: as in large_identity_node.sh. G5_WINDOW_BIN: the readout_window binary.
# K_OLD_PLUGIN, if set: a plugin directory without the check of particleID(). The same single events run with it at 25 ns, and
# the file counts how many end with a file that differs: such a fault gives no error message.
set -uo pipefail
res="${1:?result dir}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res"
source "$here/bench/jobs/node_setup.sh"; : "${G5_WINDOW_BIN:?}" "${G5_PLUGIN_PATH:?}" "${G5_PROD_TAR:?}" "${G5_PROD_MT_TAR:?}"
b="$(tar -tf "$G5_PROD_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"; mkdir -p /tmp/g5install
unpack() { # unpack <tar> <directory it holds>: a directory left by another tar file of the same name is replaced
    local sum; sum="$(sha256sum "$1" | cut -d' ' -f1)"
    [ "$(cat "/tmp/g5install/$2/.tar_sha256" 2>/dev/null)" = "$sum" ] && return 0
    rm -rf "/tmp/g5install/$2" && tar -xf "$1" -C /tmp/g5install && echo "$sum" > "/tmp/g5install/$2/.tar_sha256"
}
unpack "$G5_PROD_TAR" "$b-g4" && unpack "$G5_PROD_MT_TAR" "$b-dd4hepmt" || exit 1
export G5_G4_PREFIX=/tmp/g5install/$b-g4 G5_DD4HEP_PREFIX=/tmp/g5install/$b-dd4hepmt
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
preload="$(ls $G5_G4_PREFIX/lib/libG4*.so | paste -sd:):$tbb"   # only for the simulation
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; sha256sum "$G5_PLUGIN_PATH"/*.so "$G5_PROD_TAR" "$G5_PROD_MT_TAR" "$G5_WINDOW_BIN"; } > "$res/code.txt"
scr="$(mktemp -d /tmp/g5links.XXXXXX)"; failed=0; single="${K_SINGLE:-16}"; windows="${K_WINDOWS:-0.02 0.1 0.5 2 8 25}"; wide="${K_WIDE:-0.02}"

pool() { # pool <name> <procs> <threads> <events per process> <options>
    local t="$1" p="$2" j="$3" e="$4"; shift 4
    G5_PRELOAD="$preload" bench throughput --input "$G5_INPUT" --result "$res/pool_$t.json" --out-dir "$scr/$t" --procs "$p" --threads "$j" --events-per-proc "$e" \
        --seed 1001 --keep-output "$@" > "$res/pool_$t.log" 2>&1
    (cd "$scr/$t" && grep -H "G5_READOUT\|G5_LIBS\|G5_DDSIM_DONE\|DD4hep links track\|out_of_range\|map::at" w*/log.txt | cut -c1-600) > "$res/logs_$t.txt"
    local ok; ok="$(grep -c "G5_DDSIM_DONE rc=0" "$res/logs_$t.txt")"
    [ "$ok" = "$p" ] || { stamp "pool $t: $ok of $p workers ended well"; tail -qn 3 "$scr/$t"/w*/log.txt | cut -c1-300 | sort | uniq -c | sort -rn | head -5
        for w in "$scr/$t"/w*; do grep -q "G5_DDSIM_DONE rc=0" "$w/log.txt" || tail -c 6000 "$w/log.txt" > "$res/failed_${t}_${w##*/}.txt"; done; }
}
same() { # same <full pool> <window pool> <window>: prints the number of identical, different and missing files
    local w f   # the caller loops over w
    inimage bash -c '
        # A file counts as identical or different only if both simulations and the tool ended well.
        one() { grep -q "G5_DDSIM_DONE rc=0" "$1/log.txt" || { echo FULL-RUN-FAILED; return; }
                local job=ended; grep -q "G5_DDSIM_DONE rc=0" "$2/log.txt" || job=stopped
                "$G" "$1/edm4hep.root" "$2/tool.root" --window "$3" > "$2/tool.txt" 2>&1 && tool=ended || tool=stopped
                if [ "$job" = stopped ] || [ "$tool" = stopped ]; then echo "NOT-COMPARED:job-$job,tool-$tool"; rm -f "$2/tool.root"; return; fi
                python3 "$B" compare "$2/tool.root" "$2/edm4hep.root" > "$2/cmp.txt" 2>&1; rc=$?
                if [ $rc = 0 ] && [ "$(tail -1 "$2/cmp.txt")" = BIT-IDENTICAL ]; then echo BIT-IDENTICAL; else echo DIFFERENT; fi; rm -f "$2/tool.root"; }
        export -f one; export G="$3" B="$4"
        for w in "$0"/w*; do basename "$w"; done | xargs -P 32 -I{} bash -c "echo {} \$(one $0/{} $1/{} $2)" | sort' \
        "$scr/$1" "$scr/$2" "$3" "$G5_WINDOW_BIN" "$here/bench/gate/bitwise.py" > "$res/same_$2.txt"
    # what differs, and what the tool said, for every file that is not identical
    for w in $(grep -v " BIT-IDENTICAL$" "$res/same_$2.txt" | cut -d' ' -f1); do
        for f in cmp tool; do [ -s "$scr/$2/$w/$f.txt" ] && tail -c 4000 "$scr/$2/$w/$f.txt" > "$res/${f}_$2_$w.txt"; done
    done
    echo "window $3 ns, $2: $(cut -d' ' -f2 "$res/same_$2.txt" | sort | uniq -c | tr -s ' \n' ' ')"
}
if [ "$single" != 0 ]; then
stamp "single events"
pool full "$single" 1 1 & for w in $windows; do pool "w$w" "$single" 1 1 --readout-window "$w" & done
[ -z "${K_OLD_PLUGIN:-}" ] || { export G5_EXTRA_MOUNTS="${G5_EXTRA_MOUNTS:+$G5_EXTRA_MOUNTS:}$K_OLD_PLUGIN"; G5_PLUGIN_PATH="$K_OLD_PLUGIN" pool old25 "$single" 1 1 --readout-window 25 & }
wait
for w in $windows; do same full "w$w" "$w"; [ "$(grep -c " BIT-IDENTICAL$" "$res/same_w$w.txt")" = "$single" ] || failed=1; done
[ -z "${K_OLD_PLUGIN:-}" ] || { echo "without the correction:"; same full old25 25; }
fi
stamp "16 x 16, window $wide ns"
pool full16 16 16 16; pool win16 16 16 16 --readout-window "$wide"
same full16 win16 "$wide"; [ "$(grep -c " BIT-IDENTICAL$" "$res/same_win16.txt")" = 16 ] || failed=1
grep -h "G5_READOUT " "$res"/logs_w*.txt 2>/dev/null | grep -o "window_ns=[0-9.]*\|particles_reattached=[1-9][0-9]*\|[a-z_]*relinked=[1-9][0-9]*" | sed 's/=[1-9][0-9]*$/ above 0/' | sort | uniq -c
stamp "node done, failed=$failed"; exit $failed
