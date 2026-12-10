#!/usr/bin/env bash
# One node: cells of the HCal for the pileup overlay of docs/benchmarks/em_settings.md (bench/pileup_overlay.py).
#   em_pileup_node.sh <result dir> "<arm> ..." <signal|pileup> <events per file> <name>:<HepMC3 file>...
# One pool of 16 processes x 16 threads per arm and file. The arms read the same events with the same seeds, so also with the same vertices.
# refb is the reference with other seeds: it gives the noise of a comparison. Geant4 files stay in the node's /tmp and are removed, each
# after its cells were extracted and counted, to make room for the next one. Kept: cells_<name>_<arm>.npz, pool record, marker lines.
res="${1:?result dir}"; arms="${2:?arms}"; kind="${3:?kind}"; total="${4:?events}"; shift 4; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"
procs="${G5_SCREEN_PROCS:-16}" thr="${G5_SCREEN_THREADS:-16}"; nev=$((total / procs)); [ $((nev * procs)) = "$total" ] || { echo "$total events do not fit $procs processes"; exit 2; }
: "${G5_SCREEN_TAR_MT?needed, or the arms have other vertices}"
source "$here/bench/jobs/node_setup.sh"; [ -z "${G5_SCREEN_G4DATA:-}" ] || export G5_G4DATA="$G5_SCREEN_G4DATA"
source "$here/bench/jobs/em_screen_arms.sh"; source "$here/bench/jobs/em_screen_build.sh" "$res/build_$(hostname)"
for x in "$@"; do
    name="${x%%:*}" file="${x#*:}"; ln -sfn "$file" "$G5_SCRATCH/$name.hepmc3"; [ -s "$G5_SCRATCH/$name.hepmc3" ] || { echo "no input $file"; exit 2; }
    seed=$(($(printf %s "$kind$name" | cksum | cut -d' ' -f1) % 1000000 * 1000 + 1))
    for a in $arms; do
        o="$G5_SCRATCH/$name.$a" k="$res/${kind}_${name}_$a"; s=$seed; [ "$a" != refb ] || s=$((seed + 500))
        [ ! -e "$k.ok" ] || { stamp "$kind $name $a was done before"; continue; }
        t0=$(date +%s)
        G5_PRELOAD="$preload" bench throughput --input "$G5_SCRATCH/$name.hepmc3" --result "$k.json" --out-dir "$o" --procs "$procs" --threads "$thr" --events-per-proc "$nev" \
            --seed "$s" --pin compact --keep-output "${exact[@]}" --steering-arg=--em-settings --steering-arg="${arm[$a]}" --label "$a" > "$k.log" 2>&1 || { stamp "$name $a: the pool failed"; tail -3 "$k.log"; exit 1; }
        (cd "$o" && grep -HE "G5_(WINDOW|READOUT|EM_SETTINGS|EM_THREAD_END|DDSIM_DONE)" w*/log.txt) | cut -c1-200 | gzip > "$k.logs.gz"
        ok="$(zgrep -c "G5_DDSIM_DONE rc=0" "$k.logs.gz")"; [ "$ok" = "$procs" ] || { stamp "$name $a: $ok of $procs ended well"; tail -3 "$k.log"; exit 1; }
        t1=$(date +%s)
        inimage python3 "$here/bench/pileup_overlay.py" extract "$o" "$k.npz" || exit 1
        n="$(inimage python3 -c 'import numpy, sys; print(len(numpy.load(sys.argv[1])["number"]))' "$k.npz" | tail -1)"; [ "$n" = "$total" ] || { stamp "$name $a: $n events, not $total"; exit 1; }
        stamp "$kind $name $a: $n events, Geant4 $((t1 - t0)) s, cells $(($(date +%s) - t1)) s, $(stat -c %s "$k.npz") bytes, Geant4 files $(du -sm "$o" | cut -f1) MB"
        case "$o" in /tmp/*) rm -rf "$o" ;; esac
        date > "$k.ok"
    done
done
