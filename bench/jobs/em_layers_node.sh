#!/usr/bin/env bash
# One node: layer numbers and single particles for arms of docs/benchmarks/em_settings.md (bench/em_layers.py).
#   em_layers_node.sh <result dir> "<arm> <arm> ..."       environment as em_physics_node.sh, with G5_INPUT the golden file
# First the 256 golden events of the cost screen (the same seeds), then electrons and pions of two energies in the barrel and in the endcap.
res="${1:?result dir}"; arms="ref ${2:?arms}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"
procs="${G5_SCREEN_PROCS:-32}" nev="${G5_SCREEN_EVENTS:-8}" slices="${G5_GUN_SLICES:-16}" ngun="${G5_GUN_EVENTS:-500}" jobs="${G5_GUN_JOBS:-128}"
source "$here/bench/jobs/node_setup.sh"
[ -z "${G5_SCREEN_G4DATA:-}" ] || export G5_G4DATA="$G5_SCREEN_G4DATA"
source "$here/bench/jobs/em_screen_arms.sh"; source "$here/bench/jobs/em_screen_build.sh" "$res"
k=0
for a in $arms; do   # up to four arms at a time, on interleaved cores
    G5_PRELOAD="$preload" bench throughput --input "$G5_INPUT" --result "$res/pool_$a.json" --out-dir "$G5_SCRATCH/golden.$a" --procs "$procs" --threads 1 --events-per-proc "$nev" \
        --seed 1001 --pin compact --core-list "$(seq -s, $((k % 4)) 4 "${G5_SCREEN_LAST_CORE:-127}")" --keep-output "${exact[@]}" --steering-arg=--em-settings --steering-arg="${arm[$a]}" --label "$a" > "$res/pool_$a.log" 2>&1 &
    k=$((k + 1)); [ $((k % 4)) != 0 ] || wait
done; wait
for a in $arms; do
    (cd "$G5_SCRATCH/golden.$a" && grep -HE "G5_(WINDOW|READOUT|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|EM_SETTINGS|DDSIM_DONE)" w*/log.txt) | cut -c1-300 > "$res/logs_$a.txt"
    [ "$(grep -c "G5_DDSIM_DONE rc=0" "$res/logs_$a.txt")" = "$procs" ] || { stamp "golden $a failed"; tail -3 "$res/pool_$a.log"; exit 1; }
    inimage python3 "$here/bench/em_layers.py" extract "$G5_SCRATCH/golden.$a" "$res/golden.$a.npz" || exit 1
done
stamp "golden events done"
for a in $arms; do   # the list of runs of one arm: slice, particle, energy, side, eta range
    for s in $(seq 1 "$slices"); do for p in "e- 5" "e- 50" "pi+ 10" "pi+ 50"; do for e in "b -0.9 0.9" "e 1.7 2.5"; do echo "$s $p $e"; done; done; done > "$res/gun_list.txt"
    GUN_TOP="$G5_SCRATCH/gun.$a"
    G5_PRELOAD="$preload" inimage bash -c 'xargs -P "$1" -L 1 bash "$2" "$3" "$4" "$5" < "$0"' "$res/gun_list.txt" "$jobs" "$here/bench/jobs/em_gun.sh" "$GUN_TOP" "$ngun" "${arm[$a]}"
    want="$(wc -l < "$res/gun_list.txt")"; ok="$(grep -l "G5_DDSIM_DONE rc=0" "$GUN_TOP"/*/*/log.txt | wc -l)"
    [ "$ok" = "$want" ] || { stamp "gun $a: $ok of $want runs ended well"; tail -qn 3 "$(ls "$GUN_TOP"/*/*/log.txt | head -1)"; exit 1; }
    for g in "$GUN_TOP"/gun_*; do inimage python3 "$here/bench/em_layers.py" extract "$g" "$res/$(basename "$g").$a.npz" || exit 1; done
    stamp "gun $a done: $ok runs of $ngun particles"
done
for a in ${arms#ref }; do
    inimage python3 "$here/bench/em_layers.py" compare "$res/golden.ref.npz" "$res/golden.$a.npz" --json "$res/compare_$a.json" > "$res/compare_$a.txt" || exit 1
done
inimage python3 "$here/bench/em_layers.py" response "$res" ref ${arms#ref } --json "$res/response.json" > "$res/response.txt" || exit 1
stamp "node done, scratch $(du -sh "$G5_SCRATCH" | cut -f1)"
