#!/usr/bin/env bash
# One node: the physics screen of docs/benchmarks/em_settings.md for some arms on some input files.
#   em_physics_node.sh <result dir> "<arm> <arm> ..." <run id>...       (the reference runs first for each file)
# One pool of 16 processes x 16 threads x 80 events per arm and file. Event files stay in G5_SCRATCH (the node's /tmp) until the job ends;
# kept in <result dir>/run_<id>/: a table with one row per event, the sums by layer, the records and the marker lines.
# Environment: G5_PLUGIN_PATH (or it is built), G5_SCREEN_TAR (production build), G5_REF_INPUT (directory with <run id>.hepmc) and the site file.
res="${1:?result dir}"; arms="${2:?arms}"; shift 2; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"
: "${G5_REF_INPUT:?}"; procs="${G5_SCREEN_PROCS:-16}" thr="${G5_SCREEN_THREADS:-16}" nev="${G5_SCREEN_EVENTS:-80}"
source "$here/bench/jobs/node_setup.sh"
[ -z "${G5_SCREEN_G4DATA:-}" ] || export G5_G4DATA="$G5_SCREEN_G4DATA"
source "$here/bench/jobs/em_screen_arms.sh"; source "$here/bench/jobs/em_screen_build.sh" "$res/build_$(hostname)"
for r in "$@"; do
    d="$res/run_$r"; mkdir -p "$d"; ln -sfn "$G5_REF_INPUT/$r.hepmc" "$G5_SCRATCH/$r.hepmc3"; [ -s "$G5_SCRATCH/$r.hepmc3" ] || { echo "no input $r"; exit 2; }
    for a in ref $arms; do
        o="$G5_SCRATCH/$r.$a"
        G5_PRELOAD="$preload" bench throughput --input "$G5_SCRATCH/$r.hepmc3" --result "$d/pool_$a.json" --out-dir "$o" --procs "$procs" --threads "$thr" \
            --events-per-proc "$nev" --seed $((r * 100 + 1)) --pin compact --keep-output "${exact[@]}" --steering-arg=--em-settings --steering-arg="${arm[$a]}" --label "$a" > "$d/pool_$a.log" 2>&1
        (cd "$o" && grep -HE "G5_(WINDOW|READOUT|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|EM_SETTINGS|EM_COUPLE|LIBS|DDSIM_DONE)" w*/log.txt) | cut -c1-300 | gzip > "$d/logs_$a.txt.gz"
        ok="$(zgrep -c "G5_DDSIM_DONE rc=0" "$d/logs_$a.txt.gz")"; [ "$ok" = "$procs" ] || { stamp "$r $a: $ok of $procs ended well"; tail -3 "$d/pool_$a.log"; exit 1; }
        inimage python3 "$here/bench/em_screen.py" extract "$o" "$d/events_$a.csv" || exit 1
        inimage python3 "$here/bench/em_layers.py" extract "$o" "$d/layers_$a.npz" || exit 1
        n="$(($(wc -l < "$d/events_$a.csv") - 1))"; [ "$n" = $((procs * nev)) ] || { stamp "$r $a: $n events"; exit 1; }
        stamp "$r $a: $n events"
    done
done
stamp "node done, scratch $(du -sh "$G5_SCRATCH" | cut -f1)"
