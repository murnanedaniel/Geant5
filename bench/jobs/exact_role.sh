#!/usr/bin/env bash
# One node of the exact-speedup job. Usage: exact_role.sh <role> <result dir>
#
#   stock               long run (16 x 8, 1,024 events per process, seed 3001) on the image build
#   <kind>:<patch>      a candidate patch, kind dd4hep or geant4, patch relative to stack/patches:
#     1. builds the unpatched control and the patched candidate from source, on node-local disk
#     2. physics gate and paired timing: three pools side by side on separate cores, each
#        32 one-thread processes x 8 golden events (256 events, seeds 1001 + worker):
#        image build, unpatched control, candidate. Fingerprints of all collections are
#        compared event by event (bench/gate/bitwise.py)
#     3. only if the candidate is bit-identical to its control: the long run of the
#        ledger convention on the candidate build
#   DD4hep is built with the patches of stack/patches/dd4hep other than the candidate on both
#   sides (control and candidate), applied here and not by stack/build_dd4hep.sh, so that
#   the control never receives the candidate patch.
# G5_MT_GATE=1 adds a threaded gate: control and candidate, each 16 processes x 8 threads x 16
# golden events (the per-worker input slices of bench.py, seed 1001 + worker), both on DD4hep
# with the per-event seeding patch of issue 10 (a Geant4 candidate gets a DD4hep built against
# each Geant4).
# G5_MALLOC_LIB adds step 4, an allocation count of control and candidate.
# G5_GATE=0 skips step 2 and takes the gate result from G5_GATE_FROM/<patch name>/ (an
# earlier job); G5_LONGRUN=0 skips step 3.
role="${1:?role}"
res="${2:?result dir}"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
gate="$G5_REPO_DIR/bench/gate"
src="${G5_SOURCES:?set G5_SOURCES to the directory of stack/fetch_sources.sh}"

longrun() {  # longrun <tag>
    stamp "long run $1"
    bench throughput --input "$G5_INPUT" --result "$res/throughput_16x8_longrun_$1.json" --out-dir "$scr/longrun_$1" \
        --procs 16 --threads 8 --events-per-proc 1024 --same-events --seed 3001 --label "$1 16x8 long run"
    mkdir -p "$res/plugin_longrun_$1" && for d in "$scr/longrun_$1"/*/; do cp "$d/bench.json" "$res/plugin_longrun_$1/$(basename "$d").json"; done
}

digest_pool() {  # digest_pool <pool dir> <tag>
    inimage bash -c '
        set -e
        ls "$0"/*/edm4hep.root | xargs -P 32 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json >/dev/null"
        python3 $1/bitwise.py merge $(ls "$0"/*/edm4hep.root.fp.json | sort) -o "$3/fingerprint_$2.json"
    ' "$1" "$gate" "$2" "$res"
    mkdir -p "$res/plugin_gate_$2" && for d in "$1"/*/; do cp "$d/bench.json" "$res/plugin_gate_$2/$(basename "$d").json"; done
    rm -f "$1"/*/edm4hep.root
}

if [ "$role" = stock ]; then
    scr="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/stock"
    mkdir -p "$res" "$scr"; cd "$scr"
    stamp "role stock, commit $G5_GIT_COMMIT"
    longrun stock
    stamp "role stock done"
    exit 0
fi

kind="${role%%:*}"
patchrel="${role#*:}"
name="$(basename "$patchrel" .patch)"
patchfile="$G5_REPO_DIR/stack/patches/$patchrel"
[ -f "$patchfile" ] || { echo "no patch $patchfile" >&2; exit 2; }
# G5_RES_SUFFIX separates two roles of one job on the same patch. G5_GATE_ARGS are extra
# options of `bench.py throughput` for the gate pools (for example --suspend-test).
pname="$name"
name="$name${G5_RES_SUFFIX:+-$G5_RES_SUFFIX}"
scr="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/$name"
res="$res/$name"
mkdir -p "$res" "$scr"; cd "$scr"
stamp "role $role, results in $res, commit $G5_GIT_COMMIT"
sha256sum "$patchfile" > "$res/patch.sha256"

# 1. Builds, control and candidate at once, half the node each.
mkdir -p /tmp/g5src /tmp/g5build /tmp/g5install
export G5_BUILD_JOBS=128 G5_DD4HEP_PATCHES=0
# G5_DD4HEP_BASE=none builds DD4hep without them (the per-event seeding patch of issue 10
# changes the one-thread output too, so only without it can the image build be the reference).
# Any other value is a list of patch file names in stack/patches/dd4hep, for a job that has
# several candidates in its tree.
base_dd4hep=()
case "${G5_DD4HEP_BASE:-all}" in
none) ;;
all) for p in "$G5_REPO_DIR"/stack/patches/dd4hep/*.patch; do
         [ -f "$p" ] && [ "$p" != "$patchfile" ] && base_dd4hep+=("$p")
     done ;;
*) for n in $G5_DD4HEP_BASE; do base_dd4hep+=("$G5_REPO_DIR/stack/patches/dd4hep/$n"); done ;;
esac
echo "DD4hep base patches: ${base_dd4hep[*]:-none}" | tee "$res/base_patches.txt"
# G5_DD4HEP_EXTRA (comma-separated names in stack/patches/dd4hep, geant4 roles only): DD4hep
# patches that only the candidate side receives. The role then tests a combined candidate,
# the patched Geant4 with a DD4hep carrying these patches, against unpatched Geant4 and DD4hep.
extra_dd4hep=()
G5_DD4HEP_EXTRA="${G5_DD4HEP_EXTRA:-}"
for n in ${G5_DD4HEP_EXTRA//,/ }; do extra_dd4hep+=("$G5_REPO_DIR/stack/patches/dd4hep/$n"); done
if [ "${#extra_dd4hep[@]}" != 0 ]; then
    [ "$kind" = geant4 ] || { echo "G5_DD4HEP_EXTRA needs a geant4 role" >&2; exit 2; }
    for p in "${extra_dd4hep[@]}"; do
        [ -f "$p" ] || { echo "no patch $p" >&2; exit 2; }
        # A candidate patch among the base patches would also reach the control.
        for q in "${base_dd4hep[@]}"; do
            [ "$(basename "$p")" != "$(basename "$q")" ] || { echo "$(basename "$p") is in G5_DD4HEP_BASE and G5_DD4HEP_EXTRA (give G5_DD4HEP_BASE as none or a list)" >&2; exit 2; }
        done
    done
    echo "DD4hep candidate patches: ${extra_dd4hep[*]}" | tee -a "$res/base_patches.txt"
fi
case "$kind" in
dd4hep)
    pristine="$src/DD4hep"
    builder="$G5_REPO_DIR/stack/build_dd4hep.sh" ;;
geant4)
    [ -d /tmp/g5src/geant4-v11.3.2 ] || tar -xzf "$src/geant4.tar.gz" -C /tmp/g5src
    pristine=/tmp/g5src/geant4-v11.3.2
    builder="$G5_REPO_DIR/stack/build_geant4.sh" ;;
*) echo "unknown kind $kind" >&2; exit 2 ;;
esac
# The inputs of the gate: the pristine source, the base patches in the order applied, the candidate.
{ echo "source dd4hep $(git -C "$src/DD4hep" rev-parse HEAD 2>/dev/null || echo unknown)"
  [ "$kind" = geant4 ] && echo "source geant4 $(sha256sum "$src/geant4.tar.gz" | cut -d' ' -f1)"
  for p in "${base_dd4hep[@]}"; do echo "base $(sha256sum "$p" | cut -d" " -f1) $(basename "$p")"; done
  for p in "${extra_dd4hep[@]}"; do echo "candidate-dd4hep $(sha256sum "$p" | cut -d" " -f1) $(basename "$p")"; done
  echo "candidate $(cut -d' ' -f1 "$res/patch.sha256") $(basename "$patchfile")"
} > "$res/gate_inputs.txt"
for b in control candidate; do
    tree="/tmp/g5src/$kind-$name-$b"
    rm -rf "$tree" "/tmp/g5build/$kind-$name-$b" "/tmp/g5install/$kind-$name-$b"
    base=()
    [ "$kind" = dd4hep ] && base=("${base_dd4hep[@]}")
    if [ "$b" = candidate ]; then
        "$G5_REPO_DIR/stack/patch_source.sh" "$pristine" "$tree" "${base[@]}" "$patchfile" > "$res/patch_apply.log" 2>&1 \
            || { stamp "patches did not apply to the candidate"; exit 1; }
    else
        "$G5_REPO_DIR/stack/patch_source.sh" "$pristine" "$tree" "${base[@]}" > "$res/patch_apply_control.log" 2>&1 \
            || { stamp "patches did not apply to the control"; exit 1; }
    fi
    ( t0=$(date +%s)
      inimage "$builder" "$tree" "/tmp/g5build/$kind-$name-$b" "/tmp/g5install/$kind-$name-$b" > "$res/build_$b.log" 2>&1
      echo "build_$b rc=$? wall_s=$(( $(date +%s) - t0 ))" > "$res/build_$b.status" ) &
done
wait
cat "$res"/build_*.status
gzip -f "$res"/build_*.log
grep -q "rc=0" "$res/build_control.status" && grep -q "rc=0" "$res/build_candidate.status" || { stamp "build failed"; exit 1; }

# For a Geant4 role: a DD4hep built against each Geant4, with the base patches on both sides
# and the G5_DD4HEP_EXTRA patches on the candidate side.
dd4hep_pair_built=0
dd4hep_pair() {
    [ "$dd4hep_pair_built" = 1 ] && return 0
    stamp "DD4hep against each Geant4 (base patches; candidate patches: ${G5_DD4HEP_EXTRA:-none})"
    for b in control candidate; do
        tree="/tmp/g5src/dd4hep-base-$name-$b"
        rm -rf "$tree"
        if [ "$b" = candidate ]; then
            "$G5_REPO_DIR/stack/patch_source.sh" "$src/DD4hep" "$tree" "${base_dd4hep[@]}" "${extra_dd4hep[@]}" > "$res/patch_apply_dd4hep_$b.log" 2>&1 \
                || { stamp "patches did not apply to the candidate DD4hep"; exit 1; }
        else
            "$G5_REPO_DIR/stack/patch_source.sh" "$src/DD4hep" "$tree" "${base_dd4hep[@]}" > "$res/patch_apply_dd4hep_$b.log" 2>&1 \
                || { stamp "patches did not apply to the control DD4hep"; exit 1; }
        fi
        ( t0=$(date +%s)
          G5_G4_PREFIX="/tmp/g5install/$kind-$name-$b" inimage "$G5_REPO_DIR/stack/build_dd4hep.sh" "$tree" \
              "/tmp/g5build/dd4hep-base-$name-$b" "/tmp/g5install/dd4hep-base-$name-$b" > "$res/build_mt_dd4hep_$b.log" 2>&1
          echo "build_mt_dd4hep_$b rc=$? wall_s=$(( $(date +%s) - t0 ))" > "$res/build_mt_dd4hep_$b.status" ) &
    done
    wait
    cat "$res"/build_mt_dd4hep_*.status; gzip -f "$res"/build_mt_dd4hep_*.log
    grep -q "rc=0" "$res/build_mt_dd4hep_control.status" && grep -q "rc=0" "$res/build_mt_dd4hep_candidate.status" || { stamp "DD4hep build failed"; exit 1; }
    dd4hep_pair_built=1
}
[ "${#extra_dd4hep[@]}" != 0 ] && dd4hep_pair

build_env() {  # build_env <image|control|candidate>: prints env assignments for that build
    case "$1" in
    image) echo "G5_G4_PREFIX= G5_DD4HEP_PREFIX=" ;;
    *) if [ "$kind" = dd4hep ]; then echo "G5_G4_PREFIX= G5_DD4HEP_PREFIX=/tmp/g5install/$kind-$name-$1"
       elif [ "${#extra_dd4hep[@]}" != 0 ]; then echo "G5_G4_PREFIX=/tmp/g5install/$kind-$name-$1 G5_DD4HEP_PREFIX=/tmp/g5install/dd4hep-base-$name-$1"
       else echo "G5_G4_PREFIX=/tmp/g5install/$kind-$name-$1 G5_DD4HEP_PREFIX="; fi ;;
    esac
}

# 2. Gate and paired timing: three pools on separate cores. The pools are interleaved core by
# core over both sockets (pool b gets the cores c of 0-47 and 64-111 with c mod 3 = b), so
# that each has the same share of every socket and core complex. With contiguous blocks the
# pool alone on the second socket ran at a higher clock (job 62884802).
if [ "${G5_GATE:-1}" = 0 ] && [ -z "${G5_GATE_FROM:-}" ] && [ "${G5_LONGRUN:-1}" = 0 ]; then
    stamp "no one-thread gate in this role"
elif [ "${G5_GATE:-1}" = 0 ]; then
    from="${G5_GATE_FROM:?set G5_GATE_FROM with G5_GATE=0}/$pname"
    # The earlier gate counts only for the same patch file.
    if [ "$(cut -d' ' -f1 "$from/patch.sha256")" != "$(cut -d' ' -f1 "$res/patch.sha256")" ]; then
        stamp "gate of $from is for another patch file: no reuse"; exit 1
    fi
    # ... and, when it is to allow a long run, only if that gate was run (not copied) on the
    # same inputs: source, ordered base patches and candidate patch, all by checksum.
    if [ "${G5_LONGRUN:-1}" != 0 ]; then
        if [ -f "$from/gate_from.txt" ] || grep -q " unknown$" "$res/gate_inputs.txt" || ! cmp -s "$from/gate_inputs.txt" "$res/gate_inputs.txt"; then
            stamp "gate of $from was copied or has other inputs: no reuse for a long run"; exit 1
        fi
    fi
    cp "$from/gate_summary.txt" "$res/gate_summary.txt"
    echo "gate taken from $G5_GATE_FROM/$pname" | tee "$res/gate_from.txt"
else
stamp "gate: image, control, candidate side by side"
rm -f "$res/gate_summary.txt"
k=0
for b in image control candidate; do
    cl="$(for c in $(seq 0 47) $(seq 64 111); do [ $((c % 3)) = $k ] && printf "%s," $c; done)"; cl="${cl%,}"
    ( eval "export $(build_env $b)"
      bench throughput --input "$G5_INPUT" --result "$res/gate_pool_$b.json" --out-dir "$scr/gate_$b" \
        --procs 32 --threads 1 --events-per-proc 8 --seed 1001 --pin compact --core-list "$cl" --keep-output ${G5_GATE_ARGS:-} \
        --label "gate pool $b, $name" > "$res/gate_pool_$b.log" 2>&1 ) &
    k=$((k + 1))
done
wait
for b in image control candidate; do grep -h "G5_LIBS" "$scr/gate_$b/w000/log.txt" | head -1 > "$res/libs_gate_$b.txt"; digest_pool "$scr/gate_$b" "$b"; done
for pair in "image candidate" "image control" "control candidate"; do
    set -- $pair
    inimage python3 "$gate/bitwise.py" compare "$res/fingerprint_$1.json" "$res/fingerprint_$2.json" \
        --json "$res/bitwise_$1_vs_$2.json" | tail -1 | sed "s/^/$1 vs $2: /" | tee -a "$res/gate_summary.txt"
done
# The gate counts only if every worker of every pool ended well and all 256 events were compared.
if ! python3 - "$res" <<'PY'
import json, sys
res = sys.argv[1]
ok = all(json.load(open("%s/gate_pool_%s.json" % (res, b)))["pool"]["all_ok"] for b in ("image", "control", "candidate"))
ok = ok and all(json.load(open("%s/bitwise_%s.json" % (res, p)))["events_compared"] == 256
                for p in ("image_vs_candidate", "image_vs_control", "control_vs_candidate"))
sys.exit(0 if ok else 1)
PY
then
    stamp "gate incomplete: a worker failed or fewer than 256 events were compared"
    echo "gate incomplete" >> "$res/gate_summary.txt"
fi

fi

# 2b. Threaded gate (G5_MT_GATE=1).
if [ "${G5_MT_GATE:-0}" = 1 ]; then
    [ "$kind" = geant4 ] && dd4hep_pair
    mt_env() {
        if [ "$kind" = dd4hep ]; then build_env "$1"
        else echo "G5_G4_PREFIX=/tmp/g5install/$kind-$name-$1 G5_DD4HEP_PREFIX=/tmp/g5install/dd4hep-base-$name-$1"; fi
    }
    stamp "threaded gate: control and candidate, 16 x 8 x 16 events each, side by side"
    for b in control candidate; do
        ( eval "export $(mt_env $b)"
          bench throughput --input "$G5_INPUT" --result "$res/mt_pool_$b.json" --out-dir "$scr/mt_$b" \
            --procs 16 --threads 8 --events-per-proc 16 --seed 1001 --pin none --keep-output \
            --label "threaded gate pool $b, $name" > "$res/mt_pool_$b.log" 2>&1 ) &
    done
    wait
    for b in control candidate; do
        grep -h "G5_LIBS" "$scr/mt_$b/w000/log.txt" | head -1 > "$res/libs_mt_$b.txt"
        digest_pool "$scr/mt_$b" "mt_$b"
    done
    inimage python3 "$gate/bitwise.py" compare "$res/fingerprint_mt_control.json" "$res/fingerprint_mt_candidate.json" \
        --json "$res/bitwise_mt_control_vs_candidate.json" | tail -1 | sed "s/^/16x8 control vs candidate: /" \
        | tee "$res/mt_gate_summary.txt"
    # The same completeness rule as for the one-thread gate.
    if ! python3 - "$res" <<'PY'
import json, sys
res = sys.argv[1]
ok = all(json.load(open("%s/mt_pool_%s.json" % (res, b)))["pool"]["all_ok"] for b in ("control", "candidate"))
ok = ok and json.load(open("%s/bitwise_mt_control_vs_candidate.json" % res))["events_compared"] == 256
sys.exit(0 if ok else 1)
PY
    then
        stamp "threaded gate incomplete: a worker failed or fewer than 256 events were compared"
        echo "gate incomplete" >> "$res/mt_gate_summary.txt"
    fi
fi

# 3. Long run, only with the gate passed.
if [ "${G5_LONGRUN:-1}" = 0 ]; then
    stamp "long run skipped (G5_LONGRUN=0)"
elif grep -q "control vs candidate: BIT-IDENTICAL" "$res/gate_summary.txt" &&
     ! grep -q "gate incomplete" "$res/gate_summary.txt" &&
     # without base patches the control must also reproduce the image build
     { [ "${#base_dd4hep[@]}" != 0 ] || grep -q "image vs control: BIT-IDENTICAL" "$res/gate_summary.txt"; } &&
     { [ "${G5_MT_GATE:-0}" != 1 ] || { grep -q "BIT-IDENTICAL" "$res/mt_gate_summary.txt" && ! grep -q "gate incomplete" "$res/mt_gate_summary.txt"; }; }; then
    eval "export $(build_env candidate)"
    longrun "$name"
else
    stamp "gate failed: no long run for $name"
fi
# 4. Allocation count (G5_MALLOC_LIB, the allocation counter of the telemetry work): the
# control and the candidate, one thread, the first 2 and the first 4 golden events, seed
# 1001. The difference of the two runs is the count for events 2 and 3, start-up excluded.
# The counter goes in front of the preloaded Geant4 of a geant4 candidate (stack/env.sh).
if [ -n "${G5_MALLOC_LIB:-}" ]; then
    stamp "allocation count"
    i=0
    for b in control candidate; do
        for n in 2 4; do
            d="$scr/malloc_${b}_$n"; mkdir -p "$d"
            ( eval "export $(build_env $b)"
              cd "$d" && taskset -c $((120 + i)) "$G5_REPO_DIR/stack/run_in_image.sh" bash -c \
                  'export LD_PRELOAD="$0${LD_PRELOAD:+:$LD_PRELOAD}"; exec "$@"' "$G5_MALLOC_LIB" \
                  env G5_MALLOC_OUT="$d/malloc" python3 "$G5_REPO_DIR/stack/ddsim_golden.py" --input "$G5_INPUT" \
                  --output "$d/edm4hep.root" --events $n --threads 1 --seed 1001 > "$d/log.txt" 2>&1 ) &
            i=$((i + 1))
        done
    done
    wait
    for b in control candidate; do
        for n in 2 4; do
            # allocation calls: last running total of every thread of the process
            awk '$1 == "R" {a[$2] = $4} END {s = 0; for (t in a) s += a[t]; print s}' "$scr/malloc_${b}_$n"/malloc_*.txt
        done | paste -sd' ' | awk -v b=$b '{print b, "allocs_2_events", $1, "allocs_4_events", $2, "allocs_events_2_3", $2 - $1}'
    done | tee "$res/malloc_summary.txt"
    rm -f "$scr"/malloc_*/edm4hep.root
fi
stamp "role $role done"
