#!/usr/bin/env bash
# One node: cost of the EM settings of docs/benchmarks/em_settings.md, and their first physics numbers.
#   em_screen_node.sh <result dir>        with G5_SCREEN_TAR, G5_INPUT and the site environment set
# Four groups of the reference and three arms. The four arms of a group run at the same time on interleaved cores, 32 one-thread processes x 8 golden
# events each, then again x 4 events with the step table. Event files stay in G5_SCRATCH, which should be in the node's /tmp.
# Dry run on a login node: G5_SCREEN_PROCS=1 G5_SCREEN_EVENTS=1 G5_SCREEN_GROUPS=0, with a small G5_SCRATCH; G5_PLUGIN_PATH skips the build.
res="${1:?result dir}"; here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; mkdir -p "$res" "${G5_SCRATCH:?}"
procs="${G5_SCREEN_PROCS:-32}" nev="${G5_SCREEN_EVENTS:-8}"; [ -s "${G5_INPUT:?}" ] || exit 2
source "$here/bench/jobs/node_setup.sh"
[ -z "${G5_SCREEN_G4DATA:-}" ] || export G5_G4DATA="$G5_SCREEN_G4DATA"   # dry run: with G5_NO_G4DATA=1, no copy to /tmp
declare -A arm=(
    [ref]="print" [split]="ecal_cut=0.7" [own_msc]="msc_type=1,msc_factor=0.04"
    [apply]="apply=1" [apply_small]="apply=1,cut=0.1" [apply_cut1]="apply=1,ecal_cut=1,hcal_cut=3"
    [cut1]="ecal_cut=1,hcal_cut=3" [cut2]="ecal_cut=2,hcal_cut=10" [msc1]="msc_type=1,msc_factor=0.2" [msc2]="msc_type=0"
    [floor1]="emin=0.1" [floor2]="emin=0.3" [strong]="apply=1,ecal_cut=2,hcal_cut=10,msc_type=0,emin=0.3")
groups=("apply apply_cut1 apply_small" "cut1 cut2 split" "msc1 msc2 own_msc" "floor1 floor2 strong")
exact=(--late-limit 25.5 --readout-window 25 --slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on)
if [ -z "${G5_PLUGIN_PATH:-}" ]; then   # built against the image, as for every build of Geant4
    export G5_PLUGIN_PATH="$G5_SCRATCH/plugin"; mkdir -p "$G5_PLUGIN_PATH"
    inimage bash "$here/bench/plugin/build.sh" "$G5_PLUGIN_PATH" > "$res/build_plugin.log" 2>&1 || { tail "$res/build_plugin.log"; exit 3; }
fi
preload=""
if [ -n "${G5_SCREEN_TAR:-}" ]; then
    b="$(tar -tf "$G5_SCREEN_TAR" | cut -d/ -f1 | sort -u | sed -n 's/-g4$//p')"
    # The builds carry their path: they have to be in /tmp/g5install.
    mkdir -p /tmp/g5install; [ -d "/tmp/g5install/$b-g4" ] || tar -xf "$G5_SCREEN_TAR" -C /tmp/g5install || exit 3
    export G5_G4_PREFIX="/tmp/g5install/$b-g4" G5_DD4HEP_PREFIX="/tmp/g5install/$b-dd4hep"
    preload="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2"
fi
{ git -C "$here" rev-parse HEAD; git -C "$here" status --short; sha256sum "$G5_PLUGIN_PATH"/*.so "$G5_INPUT" ${G5_SCREEN_TAR:+"$G5_SCREEN_TAR"}; } > "$res/code.txt"

pool() {  # pool <group> <arm> <slot> <timing|steps> <events>
    local g="$1" a="$2" k="$3" kind="$4" n="$5" cl s=(); cl="$(seq -s, "$k" 4 "${G5_SCREEN_LAST_CORE:-127}")"; [ "$kind" = timing ] || s=(--steering-arg=--profile-steps)
    G5_PRELOAD="$preload" bench throughput --input "$G5_INPUT" --result "$res/pool_$g.$a.$kind.json" --out-dir "$G5_SCRATCH/$g.$a.$kind" --procs "$procs" --threads 1 \
        --events-per-proc "$n" --seed 1001 --pin compact --core-list "$cl" --keep-output "${exact[@]}" "${s[@]}" \
        --steering-arg=--em-settings --steering-arg="${arm[$a]}" --label "$a" > "$res/pool_$g.$a.$kind.log" 2>&1
}
bad=0
for g in ${G5_SCREEN_GROUPS:-0 1 2 3}; do
    read -r -a list <<< "ref ${groups[$g]}"; d="$res/group$g"; mkdir -p "$d"
    for kind in timing steps; do
        n="$nev"; [ "$kind" = timing ] || n=$(((nev + 1) / 2))
        for k in 0 1 2 3; do pool "$g" "${list[$k]}" "$k" "$kind" "$n" & done; wait
        for a in "${list[@]}"; do
            o="$G5_SCRATCH/$g.$a.$kind"; to="$d/$([ "$kind" = timing ] && echo plugin || echo steps)_$a"; mkdir -p "$to"
            for w in "$o"/w*/; do cp "$w/bench.json" "$to/$(basename "$w").json"; done
            (cd "$o" && grep -HE "G5_(WINDOW|READOUT|SLAB_WALK [gn].*tracks|ELECTRON_MANAGER|ZERO_FIELD|EM_SETTINGS|LIBS|DDSIM_DONE)" w*/log.txt) | cut -c1-300 > "$d/logs_$a.$kind.txt"
            grep -hE "G5_EM" "$o"/w*/log.txt | sort | uniq -c > "$d/settings_$a.$kind.txt"
            ok="$(grep -c "G5_DDSIM_DONE rc=0" "$d/logs_$a.$kind.txt")"; [ "$ok" = "$procs" ] || { bad=1; stamp "$g $a $kind: $ok of $procs ended well"; tail -3 "$res/pool_$g.$a.$kind.log"; }
        done
        stamp "group $g $kind done"; [ $bad = 0 ] || { stamp "stopped: a pool failed"; exit 1; }
    done
    for a in "${list[@]}"; do inimage python3 "$here/bench/em_screen.py" extract "$G5_SCRATCH/$g.$a.timing" "$d/events_$a.csv" || bad=1; done
    inimage python3 "$here/bench/em_screen.py" report "$d" "${list[@]}" --json "$d/report.json" > "$d/report.txt" 2>&1 || bad=1
    cat "$d/report.txt"
    case " ${list[*]} " in *" split "*)
        for a in ref split; do inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep.root | xargs -P 32 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
            && python3 $1/bitwise.py merge "$0"/*/edm4hep.root.fp.json -o "$2"' "$G5_SCRATCH/$g.$a.timing" "$here/bench/gate" "$G5_SCRATCH/fp_$a.json" || bad=1; done
        inimage python3 "$here/bench/gate/bitwise.py" compare "$G5_SCRATCH/fp_ref.json" "$G5_SCRATCH/fp_split.json" --json "$d/bitwise_split.json" > "$d/bitwise_split.txt" 2>&1 || bad=1
        stamp "split against ref: $(tail -1 "$d/bitwise_split.txt")" ;;
    esac
done
stamp "ended, bad=$bad, scratch $(du -sh "$G5_SCRATCH" | cut -f1)"; exit $bad
