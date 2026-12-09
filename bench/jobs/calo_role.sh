#!/usr/bin/env bash
# One node of the calorimeter stepping study (docs/benchmarks/calo_steps.md).
#   calo_role.sh <role>[+<role>...] <result dir>
# Roles, run in the order given after the stack is built (bench/jobs/calo_stack.sh):
#   long:<config>              the long run of the ledger convention (16 x 8, 1,024 events per process, seed 3001)
#   screen:<a>,<b>,<c>         three pools side by side on interleaved cores, each 32 one-thread processes x 8
#                              golden events (seeds 1001 + worker), and the paired CPU time of b and c against a
#   profile:<a>,<b>            two such pools with the step profiler and its time table
# Configurations:
#   stock      the image build
#   combined   Geant4 and DD4hep rebuilt with all patches of stack/patches
#   hepem      combined, e-, e+ and gamma on the G4HepEm tracking manager
#   hepem_wdt  hepem with Woodcock tracking of photons in ECalBarrelRegion and ECalEndcapRegion
#   gg         combined with /process/em/UseGeneralProcess true
#   twm        combined with /process/em/transportationWithMsc Enabled
roles="${1:?roles}"
res="${2:?result dir}"
here="$(dirname "${BASH_SOURCE[0]}")"
source "$here/node_setup.sh"
P=/tmp/g5install/wp4
bash "$here/calo_stack.sh" "$res/stack" || exit 1
export G5_PLUGIN_PATH="$P/benchplugin:$P/plugin:$P/g4hepem/lib"
scr="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/$(hostname)"
mkdir -p "$res" "$scr"; cd "$scr"

config() {  # sets the build variables and the array `extra` for a configuration
    extra=()
    if [ "$1" = stock ]; then export G5_G4_PREFIX= G5_DD4HEP_PREFIX=
    else export G5_G4_PREFIX="$P/geant4" G5_DD4HEP_PREFIX="$P/dd4hep"; fi
    case "$1" in
    stock|combined) ;;
    hepem) extra=(--steering-arg=--hepem) ;;
    hepem_wdt) extra=(--steering-arg=--hepem --steering-arg=--woodcock --steering-arg=ECalBarrelRegion
                      --steering-arg=--woodcock --steering-arg=ECalEndcapRegion) ;;
    gg) extra=(--steering-arg=--ui "--steering-arg=/process/em/UseGeneralProcess true") ;;
    twm) extra=(--steering-arg=--ui "--steering-arg=/process/em/transportationWithMsc Enabled") ;;
    *) echo "unknown configuration $1" >&2; exit 2 ;;
    esac
}

pools() {  # pools <name> <extra bench option or ''> <config>...: side by side on interleaved cores
    local name="$1" opt="$2"; shift 2
    local n=$# k=0
    for c in "$@"; do
        cl="$(for x in $(seq 0 47) $(seq 64 111); do [ $((x % n)) = $k ] && printf "%s," $x; done)"; cl="${cl%,}"
        ( config "$c"
          bench throughput --input "$G5_INPUT" --result "$res/${name}_pool_$c.json" --out-dir "$scr/${name}_$c" \
              --procs 32 --threads 1 --events-per-proc 8 --seed 1001 --pin compact --core-list "$cl" $opt "${extra[@]}" \
              --label "$name pool $c" > "$res/${name}_pool_$c.log" 2>&1 ) &
        k=$((k + 1))
    done
    wait
    for c in "$@"; do
        mkdir -p "$res/plugin_${name}_$c"
        for d in "$scr/${name}_$c"/*/; do cp "$d/bench.json" "$res/plugin_${name}_$c/$(basename "$d").json" 2>/dev/null; done
        grep -h "G5_LIBS" "$scr/${name}_$c/w000/log.txt" | head -1 > "$res/libs_${name}_$c.txt"
    done
}

IFS='+' read -r -a list <<< "$roles"
si=0
for role in "${list[@]}"; do
    kind="${role%%:*}"; arg="${role#*:}"
    case "$kind" in
    long)
        stamp "long run $arg"
        ( config "$arg"
          bench throughput --input "$G5_INPUT" --result "$res/throughput_16x8_longrun_$arg.json" --out-dir "$scr/longrun_$arg" \
              --procs 16 --threads 8 --events-per-proc 1024 --same-events --seed 3001 "${extra[@]}" --label "$arg 16x8 long run" )
        mkdir -p "$res/plugin_longrun_$arg"
        for d in "$scr/longrun_$arg"/*/; do cp "$d/bench.json" "$res/plugin_longrun_$arg/$(basename "$d").json"; done
        grep -h "G5_LIBS" "$scr/longrun_$arg/w000/log.txt" | head -1 > "$res/libs_longrun_$arg.txt" ;;
    screen)
        si=$((si + 1)); name="screen$si"
        IFS=',' read -r -a cs <<< "$arg"
        stamp "$name: ${cs[*]}"
        pools "$name" "" "${cs[@]}"
        for c in "${cs[@]:1}"; do
            python3 "$G5_REPO_DIR/bench/paired_timing.py" "$res/plugin_${name}_${cs[0]}" "$res/plugin_${name}_$c" \
                --json "$res/paired_${name}_${c}_vs_${cs[0]}.json" | sed "s/^/$name $c vs ${cs[0]}: /" | tee -a "$res/screen_summary.txt"
        done ;;
    profile)
        IFS=',' read -r -a cs <<< "$arg"
        stamp "profile: ${cs[*]}"
        pools profile "--steering-arg=--profile-steps --steering-arg=--profile-time" "${cs[@]}" ;;
    *) echo "unknown role $role" >&2; exit 2 ;;
    esac
done
stamp "roles $roles done"
