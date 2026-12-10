#!/usr/bin/env bash
# One node of a build-level speedup job. Usage: buildopt_role.sh build:<v1>,<v2>[,<v3>] <result dir>
#
# The variants are those of buildopt_variants.sh; the first is the reference. All carry the
# exact patches of stack/patches (Geant4: all of stack/patches/geant4; DD4hep: all of
# stack/patches/dd4hep but the per-event seeding patch of issue 10).
#   1. builds every variant (Geant4, then DD4hep against it) on node-local disk, or unpacks
#      it from G5_BUILD_CACHE, where every new build is stored as one tar file
#   2. gate and timing screen: the pools side by side on interleaved cores, each 32
#      one-thread processes x 8 golden events (events 0 to 255, seeds 1001 + worker).
#      Every candidate is compared with the reference event by event (bench/gate/bitwise.py)
#      and timed against it (bench/paired_timing.py)
#   3. G5_MT_GATE=1: threaded gate, the pools at 16 processes x 8 threads x 16 events, on
#      DD4hep builds that also carry the per-event seeding patch
#   4. G5_LONGRUN_OF=<variant>: instead of 2 and 3, the long run of the ledger convention
#      (16 x 8, 1,024 events per process, seed 3001) of that one variant
#   5. G5_TIMED_POOLS=<v1>,<v2>,...: pools at the production layout (16 x 8), one after the other,
#      alone on the node, every one on the same events (G5_TIMED_EVENTS per process, default 64). The
#      variants must run on a build of the role. Screens for changes of the output or the memory, which
#      the one-thread pools do not price well: a serial run stores every event twice (issue 5).
# G5_GATE=0 skips step 2. G5_KEEP_GATE_OUTPUT=1 keeps the files of step 2 on scratch.
role="${1:?role}"
res="${2:?result dir}"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
source "$G5_REPO_DIR/bench/jobs/buildopt_variants.sh"
gate="$G5_REPO_DIR/bench/gate"
src="${G5_SOURCES:?set G5_SOURCES to the directory of stack/fetch_sources.sh}"
cache="${G5_BUILD_CACHE:?set G5_BUILD_CACHE to a shared directory for the build tar files}"
IFS=, read -r -a vars <<< "${role#build:}"
for v in "${vars[@]}"; do variant "$v" || exit 2; done
tag="${G5_RES_SUFFIX:-$(IFS=_; echo "${vars[*]}")}"
scr="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/build-$tag"
res="$res/build-$tag"
mkdir -p "$res" "$scr" "$cache" /tmp/g5src /tmp/g5build /tmp/g5install; cd "$scr"
stamp "role $role, results in $res, commit $G5_GIT_COMMIT"
{ echo "thp enabled: $(cat /sys/kernel/mm/transparent_hugepage/enabled 2>&1)"
  echo "thp defrag: $(cat /sys/kernel/mm/transparent_hugepage/defrag 2>&1)"
  echo "thp shmem: $(cat /sys/kernel/mm/transparent_hugepage/shmem_enabled 2>&1)"
  echo "hugepages: $(grep -E 'HugePages_Total|Hugepagesize|AnonHugePages|FileHugePages' /proc/meminfo | tr -s ' ' | paste -sd';')"
  echo "perf_event_paranoid: $(cat /proc/sys/kernel/perf_event_paranoid 2>&1)"
  echo "kernel: $(uname -r)"; } > "$res/node_settings.txt"

g4_patches=("$G5_REPO_DIR"/stack/patches/geant4/*.patch)
dd_patches=(); mt_patches=()
for p in "$G5_REPO_DIR"/stack/patches/dd4hep/*.patch; do
    # These patches are candidates here (variants with V_DD_PATCH), not part of the reference.
    case "$(basename "$p")" in sd-construction-by-name.patch|truth-handler-track-arrays.patch) continue ;; esac
    mt_patches+=("$p")
    [ "$(basename "$p")" = 0001-event-seed-per-thread.patch ] || dd_patches+=("$p")
done
mt="${G5_MT_GATE:-0}"
[ "${G5_LAYOUT_GATE:-0}" = 1 ] && mt=1   # the layout gate runs on the DD4hep with the seeding patch
if [ "$mt" = 1 ]; then
    # The image build has no DD4hep with the seeding patch: it cannot be a side of the threaded gate.
    for v in "${vars[@]}"; do variant "$v"; [ -z "$V_IMAGE" ] || { stamp "variant $v cannot be in the threaded gate"; exit 2; }; done
fi

# The identity of a build: sources, patches, build scripts, image, flags and the variant's recipe.
base_flags="-march=x86-64 -mtune=generic"
image_digest="$(sed -n 's/^G5_IMAGE_DIGEST=//p' "$G5_REPO_DIR/stack/image.env")"
[ -n "$image_digest" ] || { stamp "no image digest in stack/image.env"; exit 1; }
build_key() {  # build_key <variant>
    variant "$1"
    { git -C "$src/DD4hep" rev-parse HEAD; sha256sum "$src/geant4.tar.gz" | cut -d' ' -f1
      sha256sum "${g4_patches[@]}" "${mt_patches[@]}" "$G5_REPO_DIR/stack/build_geant4.sh" "$G5_REPO_DIR/stack/build_dd4hep.sh" \
          "$G5_REPO_DIR/stack/patch_source.sh" | cut -d' ' -f1
      echo "base=$base_flags c=${G5_C_FLAGS:-} image=$image_digest"
      [ -n "$V_PROFILE" ] && sha256sum "${G5_PROFILE_TAR:?variant $1 needs G5_PROFILE_TAR}" | cut -d' ' -f1
      [ "$V_TREE" = "$1" ] || echo "tree=$V_TREE"
      for p in $V_DD_PATCH; do sha256sum "$G5_REPO_DIR/$p" | cut -d' ' -f1; done
      echo "cxx=$V_CXX ld=$V_LD cmake=$V_CMAKE"; } | sha256sum | cut -c1-12
}

build_variant() {  # build_variant <variant>: Geant4, DD4hep and, for the threaded gate, DD4hep with the seeding patch
    local v="$1" key tar t0 rc t
    key="$(build_key "$v")"; tar="$cache/$v-$key.tar"
    variant "$v"; t="$V_TREE"
    local extra=() p; for p in $V_DD_PATCH; do extra+=("$G5_REPO_DIR/$p"); done
    export G5_CXX_FLAGS="$base_flags${V_CXX:+ $V_CXX}" G5_LD_FLAGS="$V_LD" G5_CMAKE_EXTRA="$V_CMAKE"
    echo "variant $v key $key cxx='$G5_CXX_FLAGS' ld='$G5_LD_FLAGS' cmake='$G5_CMAKE_EXTRA'" > "$res/build_$v.status"
    if [ -f "$tar" ]; then
        tar -xf "$tar" -C /tmp/g5install && echo "build_$v rc=0 from cache $tar" >> "$res/build_$v.status"
    else
        t0=$(date +%s)
        rm -rf "/tmp/g5src/bo-$t-g4" "/tmp/g5src/bo-$t-dd4hep" "/tmp/g5build/bo-$t-g4" "/tmp/g5build/bo-$t-dd4hep" "/tmp/g5install/bo-$v-g4" "/tmp/g5install/bo-$v-dd4hep"
        if [ -n "$V_PROFILE" ]; then
            mkdir -p /tmp/g5build && tar -xf "${G5_PROFILE_TAR:?variant $v needs G5_PROFILE_TAR}" -C /tmp/g5build || exit 1
        fi
        { mkdir -p "/tmp/g5src/bo-$t-g4.x" && tar -xzf "$src/geant4.tar.gz" -C "/tmp/g5src/bo-$t-g4.x" &&
          "$G5_REPO_DIR/stack/patch_source.sh" "/tmp/g5src/bo-$t-g4.x/geant4-v11.3.2" "/tmp/g5src/bo-$t-g4" "${g4_patches[@]}" &&
          rm -rf "/tmp/g5src/bo-$t-g4.x" &&
          "$G5_REPO_DIR/stack/patch_source.sh" "$src/DD4hep" "/tmp/g5src/bo-$t-dd4hep" "${dd_patches[@]}" "${extra[@]}" &&
          inimage "$G5_REPO_DIR/stack/build_geant4.sh" "/tmp/g5src/bo-$t-g4" "/tmp/g5build/bo-$t-g4" "/tmp/g5install/bo-$v-g4" &&
          G5_G4_PREFIX="/tmp/g5install/bo-$v-g4" inimage "$G5_REPO_DIR/stack/build_dd4hep.sh" "/tmp/g5src/bo-$t-dd4hep" "/tmp/g5build/bo-$t-dd4hep" "/tmp/g5install/bo-$v-dd4hep"
        } > "$res/build_$v.log" 2>&1
        rc=$?
        echo "build_$v rc=$rc wall_s=$(( $(date +%s) - t0 ))" >> "$res/build_$v.status"
        [ "$rc" = 0 ] && tar -cf "$tar.tmp.$(hostname).$$" -C /tmp/g5install "bo-$v-g4" "bo-$v-dd4hep" && mv "$tar.tmp.$(hostname).$$" "$tar"
        [ "${G5_KEEP_BUILD_DIR:-0}" = 1 ] || rm -rf "/tmp/g5build/bo-$t-g4" "/tmp/g5build/bo-$t-dd4hep"
    fi
    if [ "$mt" = 1 ] && grep -q "rc=0" "$res/build_$v.status"; then
        tar="$cache/$v-$key-mt.tar"
        if [ -f "$tar" ]; then
            tar -xf "$tar" -C /tmp/g5install && echo "build_mt_$v rc=0 from cache $tar" >> "$res/build_$v.status"
        else
            t0=$(date +%s)
            rm -rf "/tmp/g5src/bo-$t-dd4hepmt" "/tmp/g5build/bo-$t-dd4hepmt" "/tmp/g5install/bo-$v-dd4hepmt"
            { "$G5_REPO_DIR/stack/patch_source.sh" "$src/DD4hep" "/tmp/g5src/bo-$t-dd4hepmt" "${mt_patches[@]}" "${extra[@]}" &&
              G5_G4_PREFIX="/tmp/g5install/bo-$v-g4" inimage "$G5_REPO_DIR/stack/build_dd4hep.sh" "/tmp/g5src/bo-$t-dd4hepmt" "/tmp/g5build/bo-$t-dd4hepmt" "/tmp/g5install/bo-$v-dd4hepmt"
            } > "$res/build_mt_$v.log" 2>&1
            rc=$?
            echo "build_mt_$v rc=$rc wall_s=$(( $(date +%s) - t0 ))" >> "$res/build_$v.status"
            [ "$rc" = 0 ] && tar -cf "$tar.tmp.$(hostname).$$" -C /tmp/g5install "bo-$v-dd4hepmt" && mv "$tar.tmp.$(hostname).$$" "$tar"
            rm -rf "/tmp/g5build/bo-$t-dd4hepmt"
        fi
    fi
}

# 1. Builds, all at once. A run-time candidate uses the build of another variant.
builds=()
for v in "${vars[@]}"; do
    variant "$v"; b="${V_BUILD_OF:-$v}"
    [ -n "$V_IMAGE" ] && continue
    [[ " ${builds[*]} " == *" $b "* ]] || builds+=("$b")
done
# At most 128 jobs per build: one build with 256 ran out of file descriptors (job 62923165).
export G5_BUILD_JOBS=$(( ${#builds[@]} > 1 ? 256 / ${#builds[@]} : 128 )) G5_DD4HEP_PATCHES=0
stamp "builds: ${builds[*]}"
# Variants that share source and build directories (V_TREE) are built one after the other.
for b in "${builds[@]}"; do ( variant "$b"; exec 9> "/tmp/g5build/bo-$V_TREE.lock"; flock 9; build_variant "$b" ) & done
wait
cat "$res"/build_*.status
for f in "$res"/build_*.log; do [ -f "$f" ] && gzip -f "$f"; done
for b in "${builds[@]}"; do
    [ "$(grep -c "rc=0" "$res/build_$b.status")" = $(( 1 + mt )) ] || { stamp "build $b failed"; exit 1; }
done

# A variant with a Geant4 prefix made outside the build: unpack it.
for v in "${vars[@]}"; do
    variant "$v"
    if [ -n "$V_G4_TAR" ]; then
        tar -xf "$V_G4_TAR" -C /tmp/g5install "bo-$v-g4" || { stamp "no Geant4 prefix for $v in $V_G4_TAR"; exit 1; }
        sha256sum "$V_G4_TAR" > "$res/g4_tar_$v.sha256"
    fi
done

pool_env() {  # pool_env <variant> [mt]: env assignments of a pool
    variant "$1"; local b="${V_BUILD_OF:-$1}" g="${V_BUILD_OF:-$1}"
    [ -n "$V_G4_TAR" ] && g="$1"
    [ -n "$V_IMAGE" ] && { echo "G5_G4_PREFIX= G5_DD4HEP_PREFIX= G5_PRELOAD='$V_PRELOAD' G5_RUN_ENV='$V_RUN_ENV'"; return; }
    [ -n "$V_PRELOAD_G4" ] && V_PRELOAD="$(ls /tmp/g5install/bo-$b-g4/lib/libG4*.so | paste -sd:)${V_PRELOAD:+:$V_PRELOAD}"
    echo "G5_G4_PREFIX=/tmp/g5install/bo-$g-g4 G5_DD4HEP_PREFIX=/tmp/g5install/bo-$b-dd4hep${2:-} G5_PRELOAD='$V_PRELOAD' G5_RUN_ENV='$V_RUN_ENV'"
}
run_opts() {  # run_opts <variant>: options of bench/bench.py that belong to a variant
    variant "$1"; opts=()
    [ -z "$V_LATE" ] || opts+=(--late-limit "$V_LATE")
    [ -z "$V_WALK" ] || opts+=(--slab-walk "$V_WALK")
    [ -z "$V_READOUT" ] || opts+=(--readout-window "$V_READOUT")
    [ "${G5_TIME_OUTPUT:-0}" = 0 ] || opts+=(--steering-arg=--time-output)   # time of the output action, for every variant
}
digest_pool() {  # digest_pool <pool dir> <tag>
    inimage bash -c '
        set -e
        ls "$0"/*/edm4hep.root | xargs -P 32 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json >/dev/null"
        python3 $1/bitwise.py merge $(ls "$0"/*/edm4hep.root.fp.json | sort) -o "$3/fingerprint_$2.json"
    ' "$1" "$gate" "$2" "$res"
    mkdir -p "$res/plugin_$2" && for d in "$1"/*/; do cp "$d/bench.json" "$res/plugin_$2/$(basename "$d").json"; done
    grep -H "^G5_WINDOW \|^G5_READOUT \|^G5_SLAB_WALK [gn][a-z]* tracks" "$1"/*/log.txt | sed "s#$1/##" > "$res/counts_$2.txt"   # what the options did
    [ -s "$res/counts_$2.txt" ] || rm "$res/counts_$2.txt"
    stat -c '%s %n' "$1"/*/edm4hep.root > "$res/output_bytes_$2.txt"
    [ "${G5_UNORDERED:-0}" = 1 ] || [ "${G5_KEEP_GATE_OUTPUT:-0}" = 1 ] || rm -f "$1"/*/edm4hep.root
}
# compare_all <prefix> <summary file> <workers per pool>: every candidate against the reference.
# A verdict is written only if all workers of both pools ended well and 256 events were
# compared; otherwise the line says "gate incomplete".
compare_all() {
    local ref="${vars[0]}" v verdict
    rm -f "$2"
    for v in "${vars[@]:1}"; do
        verdict="$(inimage python3 "$gate/bitwise.py" compare "$res/fingerprint_$1$ref.json" "$res/fingerprint_$1$v.json" \
            --json "$res/bitwise_$1${ref}_vs_$v.json" | tail -1)"
        if python3 - "$res" "$1" "$ref" "$v" "$3" <<'PY'
import json, sys
res, pre, ref, v, workers = sys.argv[1:6]
ok = True
for b in (ref, v):
    p = json.load(open("%s/%spool_%s.json" % (res, pre, b)))["pool"]
    ok = ok and p["all_ok"] is True and p["n_workers"] == int(workers) and p["total_events"] == 256
ok = ok and json.load(open("%s/bitwise_%s%s_vs_%s.json" % (res, pre, ref, v)))["events_compared"] == 256
sys.exit(0 if ok else 1)
PY
        then
            echo "$ref vs $v: $verdict" | tee -a "$2"
        else
            stamp "gate incomplete for $v"
            echo "$ref vs $v: gate incomplete" | tee -a "$2"
        fi
    done
}

if [ -n "${G5_PGO_TRAIN:-}" ]; then
    # Training run of an instrumented build (the role's only variant, built in this job with
    # G5_KEEP_BUILD_DIR=1): 32 one-thread processes x G5_PGO_EVENTS golden events from event
    # 512 on, so disjoint from the events of the gate and the timing screen (0 to 255). The
    # profile files (.gcda, written into the build directories) go into one tar file.
    v="${vars[0]}"; variant "$v"; t="$V_TREE"
    [ -d "/tmp/g5build/bo-$t-g4" ] || { stamp "no build directory: the instrumented build must be made in this job"; exit 1; }
    stamp "training run of $v"
    cl="$(seq -s, 0 2 62),$(seq -s, 64 2 126)"
    ( eval "export $(pool_env "$v")"
      bench throughput --input "$G5_INPUT" --result "$res/train_pool_$v.json" --out-dir "$scr/train_$v" \
        --procs 32 --threads 1 --events-per-proc "${G5_PGO_EVENTS:-4}" --first-event 512 --seed 5001 --pin compact --core-list "$cl" \
        --label "PGO training $v" > "$res/train_pool_$v.log" 2>&1 )
    python3 -c 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1]))["pool"]["all_ok"] is True else 1)' "$res/train_pool_$v.json" \
        || { stamp "training run failed"; exit 1; }
    ptar="$cache/profile-$v-$(build_key "$v")-${SLURM_JOB_ID:-nojob}.tar"
    ( cd /tmp/g5build && find "bo-$t-g4" "bo-$t-dd4hep" -name '*.gcda' > "$res/profile_files.txt" &&
      tar -cf "$ptar.tmp" -T "$res/profile_files.txt" && mv "$ptar.tmp" "$ptar" )
    echo "profile $ptar files $(wc -l < "$res/profile_files.txt") sha256 $(sha256sum "$ptar" | cut -d' ' -f1)" | tee "$res/profile.txt"
    gzip -f "$res/profile_files.txt"
    stamp "role $role done"
    exit 0
fi

if [ -n "${G5_BOLT_TRAIN:-}" ]; then
    # Post-link layout of the Geant4 libraries of the role's only variant with llvm-bolt
    # (G5_BOLT_TAR, from boltbuild_role.sh): instrumented copies, a training run on them
    # (the same events as the PGO training, 512 on), then the rewrite from the profile. The
    # result is a Geant4 prefix bo-<name>-g4 for a variant <name>-base, in one tar file. A library that llvm-bolt cannot
    # instrument or rewrite stays as built, and bolt_libs.txt says which.
    v="${vars[0]}"; o="${v%-base}"
    [ "$o" != "$v" ] || { stamp "the BOLT step needs a variant named <name>-base"; exit 1; }
    rm -rf /tmp/g5bolt/prof /tmp/g5bolt/log
    mkdir -p /tmp/g5bolt/tool /tmp/g5bolt/prof /tmp/g5bolt/log && tar -xf "${G5_BOLT_TAR:?}" -C /tmp/g5bolt/tool || exit 1
    rm -rf /tmp/g5install/bo-$o-inst-g4 /tmp/g5install/bo-$o-g4
    cp -a "/tmp/g5install/bo-$v-g4" /tmp/g5install/bo-$o-inst-g4
    cp -a "/tmp/g5install/bo-$v-g4" /tmp/g5install/bo-$o-g4
    stamp "llvm-bolt: instrumenting the Geant4 libraries of $v"
    inimage bash -c '
        cd /tmp/g5install/bo-$0-g4/lib
        for f in libG4*.so; do
            ( /tmp/g5bolt/tool/bin/llvm-bolt "$f" -instrument -instrumentation-file=/tmp/g5bolt/prof/$f \
                  -instrumentation-file-append-pid -o /tmp/g5install/bo-$1-inst-g4/lib/$f.new > /tmp/g5bolt/log/instr_$f.log 2>&1 \
              && mv /tmp/g5install/bo-$1-inst-g4/lib/$f.new /tmp/g5install/bo-$1-inst-g4/lib/$f \
              && echo "$f instrumented" || echo "$f not instrumented" ) &
        done; wait' "$v" "$o" | sort | tee "$res/bolt_instrumented.txt"
    grep -q "^[^ ]* instrumented$" "$res/bolt_instrumented.txt" || { stamp "no library instrumented"; tar -czf "$res/bolt_logs.tar.gz" -C /tmp/g5bolt log; exit 1; }
    stamp "training run on the instrumented libraries"
    cl="$(seq -s, 0 2 62),$(seq -s, 64 2 126)"
    ( eval "export $(pool_env "$v")"; export G5_G4_PREFIX=/tmp/g5install/bo-$o-inst-g4
      bench throughput --input "$G5_INPUT" --result "$res/train_pool_bolt.json" --out-dir "$scr/train_bolt" \
        --procs 32 --threads 1 --events-per-proc "${G5_PGO_EVENTS:-2}" --first-event 512 --seed 5001 --pin compact --core-list "$cl" \
        --label "BOLT training $v" > "$res/train_pool_bolt.log" 2>&1 )
    grep -h "G5_LIBS" "$scr/train_bolt/w000/log.txt" | head -1 > "$res/libs_train_bolt.txt"
    python3 -c 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1]))["pool"]["all_ok"] is True else 1)' "$res/train_pool_bolt.json" \
        || { stamp "training run failed"; tail -20 "$scr/train_bolt/w000/log.txt"; tar -czf "$res/bolt_logs.tar.gz" -C /tmp/g5bolt log; exit 1; }
    stamp "llvm-bolt: rewriting from the profile"
    inimage bash -c '
        cd /tmp/g5install/bo-$0-g4/lib
        for f in libG4*.so; do
            ( ls /tmp/g5bolt/prof/$f.*.fdata > /dev/null 2>&1 || { echo "$f no profile"; exit 0; }
              /tmp/g5bolt/tool/bin/merge-fdata /tmp/g5bolt/prof/$f.*.fdata > /tmp/g5bolt/prof/$f.merged 2> /tmp/g5bolt/log/merge_$f.log \
              && /tmp/g5bolt/tool/bin/llvm-bolt "$f" -data=/tmp/g5bolt/prof/$f.merged -o /tmp/g5install/bo-$1-g4/lib/$f.new \
                  -reorder-blocks=ext-tsp -reorder-functions=hfsort -split-functions -split-all-cold -dyno-stats > /tmp/g5bolt/log/opt_$f.log 2>&1 \
              && mv /tmp/g5install/bo-$1-g4/lib/$f.new /tmp/g5install/bo-$1-g4/lib/$f \
              && echo "$f rewritten" || echo "$f not rewritten" ) &
        done; wait' "$v" "$o" | sort | tee "$res/bolt_libs.txt"
    tar -czf "$res/bolt_logs.tar.gz" -C /tmp/g5bolt log
    rm -f /tmp/g5install/bo-$o-g4/lib/*.new
    btar="$cache/$o-g4-$(build_key "$v")-${SLURM_JOB_ID:-nojob}.tar"
    tar -cf "$btar.tmp" -C /tmp/g5install "bo-$o-g4" && mv "$btar.tmp" "$btar"
    echo "bolt $btar rewritten $(grep -c "^[^ ]* rewritten$" "$res/bolt_libs.txt") sha256 $(sha256sum "$btar" | cut -d' ' -f1)" | tee "$res/bolt.txt"
    stamp "role $role done"
    exit 0
fi

if [ -n "${G5_LONGRUN_OF:-}" ]; then
    # 4. Long run of one variant, alone on the node.
    # G5_LAYOUT=<processes>x<threads> (default 16x8): another layout of the node. Every layout runs
    # 16,384 events: each process runs 16,384 / processes events, and with fewer than 1,024 per
    # process the processes start at staggered points of the golden file (--rotate-events), so
    # that each golden event is simulated 16 times in every layout.
    # G5_LAYOUT_GATE=1: first a threaded gate pool at the layout, golden events 0 to 255 split over
    # the processes, every worker with the same seed and DD4hep with the seeding patch, so that the
    # fingerprints of two layouts can be compared event by event (bench/gate/by_event_number.py).
    [[ " ${vars[*]} " == *" $G5_LONGRUN_OF "* ]] || { stamp "$G5_LONGRUN_OF is not a variant of this role"; exit 1; }
    lay="${G5_LAYOUT:-16x8}"; lp="${lay%x*}"; lt="${lay#*x}"
    [[ "$lay" =~ ^[1-9][0-9]*x[1-9][0-9]*$ ]] && [ $((16384 % lp)) = 0 ] && [ $((256 % lp)) = 0 ] || { stamp "bad layout $lay"; exit 2; }
    sfx=""; [ "$lay" = 16x8 ] || sfx="_$lay"
    if [ "${G5_LAYOUT_GATE:-0}" = 1 ]; then
        stamp "layout gate $G5_LONGRUN_OF $lay: $lp x $lt x $((256 / lp)) events"
        ( run_opts "$G5_LONGRUN_OF"; eval "export $(pool_env "$G5_LONGRUN_OF" mt)"
          bench throughput "${opts[@]}" --input "$G5_INPUT" --result "$res/layoutgate_pool_$lay.json" --out-dir "$scr/layoutgate_$lay" \
            --procs "$lp" --threads "$lt" --events-per-proc $((256 / lp)) --seed 1001 --same-seed --keep-output \
            --label "layout gate $G5_LONGRUN_OF $lay" > "$res/layoutgate_pool_$lay.log" 2>&1 )
        digest_pool "$scr/layoutgate_$lay" "layoutgate_$lay"
        python3 - "$res/layoutgate_pool_$lay.json" "$res/fingerprint_layoutgate_$lay.json" "$lp" <<'PY' || { stamp "layout gate incomplete"; exit 1; }
import json, sys
p = json.load(open(sys.argv[1]))["pool"]
ev = [int(k.split(":")[1]) for k in json.load(open(sys.argv[2]))["events"]]
sys.exit(0 if p["all_ok"] is True and p["n_workers"] == int(sys.argv[3]) and sorted(ev) == list(range(256)) else 1)
PY
    fi
    ev=$((16384 / lp)); rot=(); [ "$ev" -lt 1024 ] && rot=(--rotate-events 1024)
    stamp "long run $G5_LONGRUN_OF $lay: $lp x $lt x $ev events"
    eval "export $(pool_env "$G5_LONGRUN_OF")"; run_opts "$G5_LONGRUN_OF"
    bench throughput "${opts[@]}" --input "$G5_INPUT" --result "$res/throughput_${lay}_longrun_$G5_LONGRUN_OF$sfx.json" --out-dir "$scr/longrun" \
        --procs "$lp" --threads "$lt" --events-per-proc "$ev" --same-events "${rot[@]}" --seed 3001 --label "$G5_LONGRUN_OF $lay long run"
    { grep -h "G5_LIBS" "$scr/longrun/w000/log.txt" | head -1; echo "G5_PRELOAD=${G5_PRELOAD:-}"; } > "$res/libs_longrun_$G5_LONGRUN_OF$sfx.txt"
    grep -H "^G5_WINDOW \|^G5_READOUT \|^G5_DDSIM_DONE \|^G5_SLAB_WALK [gn][a-z]* tracks" "$scr/longrun"/*/log.txt | sed "s#$scr/longrun/##" \
        > "$res/counts_longrun_$G5_LONGRUN_OF$sfx.txt"   # what the options did
    mkdir -p "$res/plugin_longrun_$G5_LONGRUN_OF$sfx" && for d in "$scr/longrun"/*/; do cp "$d/bench.json" "$res/plugin_longrun_$G5_LONGRUN_OF$sfx/$(basename "$d").json"; done
    python3 - "$res/throughput_${lay}_longrun_$G5_LONGRUN_OF$sfx.json" "$lp" <<'PY' || { stamp "long run incomplete"; exit 1; }
import json, sys
p = json.load(open(sys.argv[1]))["pool"]
n = int(sys.argv[2])
sys.exit(0 if p["all_ok"] is True and p["n_workers"] == n and p["total_events"] == 16384 else 1)
PY
    stamp "role $role done"
    exit 0
fi

# 2. Gate and timing screen. The pools are interleaved core by core over both sockets (pool k
# gets the cores c of 0-47 and 64-111 with c mod 3 = k), as in exact_role.sh.
if [ "${G5_GATE:-1}" != 0 ]; then
    stamp "gate: ${vars[*]} side by side"
    k=0
    for v in "${vars[@]}"; do
        cl="$(for c in $(seq 0 47) $(seq 64 111); do [ $((c % 3)) = $k ] && printf "%s," $c; done)"; cl="${cl%,}"
        ( run_opts "$v"
          eval "export $(pool_env "$v")"
          bench throughput "${opts[@]}" --input "$G5_INPUT" --result "$res/gate_pool_$v.json" --out-dir "$scr/gate_$v" \
            --procs 32 --threads 1 --events-per-proc 8 --seed 1001 --pin compact --core-list "$cl" --keep-output \
            --label "gate pool $v" > "$res/gate_pool_$v.log" 2>&1 ) &
        k=$((k + 1))
    done
    wait
    for v in "${vars[@]}"; do
        grep -h "G5_LIBS" "$scr/gate_$v/w000/log.txt" | head -1 > "$res/libs_gate_$v.txt"
        digest_pool "$scr/gate_$v" "gate_$v"
    done
    compare_all gate_ "$res/gate_summary.txt" 32
    # G5_UNORDERED=1: also compare the tracker hits without regard to their order.
    if [ "${G5_UNORDERED:-0}" = 1 ]; then
        for v in "${vars[@]:1}"; do
            inimage python3 "$gate/unordered.py" "$scr/gate_${vars[0]}" "$scr/gate_$v" --json "$res/unordered_${vars[0]}_vs_$v.json" \
                > "$res/unordered_${vars[0]}_vs_$v.txt" 2>&1
            echo "== unordered ${vars[0]} vs $v"; cat "$res/unordered_${vars[0]}_vs_$v.txt"
        done
        # G5_ORDER_CHAIN=1: the stages after Geant4 on the outputs of the first two variants.
        if [ "${G5_ORDER_CHAIN:-0}" = 1 ]; then
            source "$G5_REPO_DIR/bench/jobs/order_chain.sh" "$scr/gate_${vars[0]}" "$scr/gate_${vars[1]}" "$res"
            echo "order chain ${vars[0]} vs ${vars[1]}: rc=$?" | tee -a "$res/gate_summary.txt"
        fi
        [ "${G5_KEEP_GATE_OUTPUT:-0}" = 1 ] || rm -f "$scr"/gate_*/*/edm4hep.root
    fi
    for v in "${vars[@]:1}"; do
        grep -q "^${vars[0]} vs $v: gate incomplete" "$res/gate_summary.txt" && continue
        inimage python3 "$G5_REPO_DIR/bench/paired_timing.py" "$res/plugin_gate_${vars[0]}" "$res/plugin_gate_$v" \
            --json "$res/paired_${vars[0]}_vs_$v.json" > "$res/paired_${vars[0]}_vs_$v.txt" 2>&1
        echo "== ${vars[0]} vs $v"; cat "$res/paired_${vars[0]}_vs_$v.txt"
    done
fi

# 3. Threaded gate.
if [ "$mt" = 1 ]; then
    mtt="${G5_MT_THREADS:-8}"   # threads of each of the 16 processes
    stamp "threaded gate: ${vars[*]}, 16 x $mtt x 16 events each, side by side"
    for v in "${vars[@]}"; do
        ( run_opts "$v"; eval "export $(pool_env "$v" mt)"
          bench throughput "${opts[@]}" --input "$G5_INPUT" --result "$res/mt_pool_$v.json" --out-dir "$scr/mt_$v" \
            --procs 16 --threads "$mtt" --events-per-proc 16 --seed 1001 --pin none --keep-output \
            --label "threaded gate pool $v" > "$res/mt_pool_$v.log" 2>&1 ) &
    done
    wait
    for v in "${vars[@]}"; do
        grep -h "G5_LIBS" "$scr/mt_$v/w000/log.txt" | head -1 > "$res/libs_mt_$v.txt"
        digest_pool "$scr/mt_$v" "mt_$v"
    done
    compare_all mt_ "$res/mt_gate_summary.txt" 16
    # G5_UNORDERED=1: also compare the hits without regard to their order (PI decision 0008).
    if [ "${G5_UNORDERED:-0}" = 1 ]; then
        for v in "${vars[@]:1}"; do
            inimage python3 "$gate/unordered.py" "$scr/mt_${vars[0]}" "$scr/mt_$v" --json "$res/mt_unordered_${vars[0]}_vs_$v.json" \
                > "$res/mt_unordered_${vars[0]}_vs_$v.txt" 2>&1
            echo "== threaded gate, unordered: ${vars[0]} vs $v"; cat "$res/mt_unordered_${vars[0]}_vs_$v.txt"
        done
        [ "${G5_KEEP_GATE_OUTPUT:-0}" = 1 ] || rm -f "$scr"/mt_*/*/edm4hep.root
    fi
fi
# 5. Pools with the whole node, one after the other (G5_TIMED_LAYOUT=<processes>x<threads>, default 16x8).
tl="${G5_TIMED_LAYOUT:-16x8}"
i=0
for v in $(echo "${G5_TIMED_POOLS:-}" | tr , " "); do
    i=$((i + 1)); ev="${G5_TIMED_EVENTS:-64}"
    stamp "timed pool $i: $v, $tl x $ev"
    ( run_opts "$v"; eval "export $(pool_env "$v")"
      bench throughput "${opts[@]}" --input "$G5_INPUT" --result "$res/timed_pool_${i}_$v.json" --out-dir "$scr/timed_$i" \
        --procs "${tl%x*}" --threads "${tl#*x}" --events-per-proc "$ev" --same-events --seed 3001 --label "timed pool $i $v" > "$res/timed_pool_${i}_$v.log" 2>&1 )
    grep -h "G5_LIBS" "$scr/timed_$i/w000/log.txt" | head -1 > "$res/libs_timed_${i}_$v.txt"
    mkdir -p "$res/plugin_timed_${i}_$v" && for d in "$scr/timed_$i"/*/; do cp "$d/bench.json" "$res/plugin_timed_${i}_$v/$(basename "$d").json"; done
    grep -HE "^(G5_WINDOW|G5_SLAB_WALK|G5_ALLOCATOR|G5_DDSIM_DONE)" "$scr/timed_$i"/*/log.txt | sed "s#$scr/timed_$i/##" > "$res/options_timed_${i}_$v.txt"
    rm -f "$scr/timed_$i"/*/edm4hep.root
done
# 6. G5_ITLB_STAT=<v1>,<v2>,...: instruction TLB and fetch counters of a full node (16 x 8 x 16 events), for the idea of
# library text on huge pages (S04). perf counts user time of the whole run, initialisation included; the
# per-second series (-I 1000) is cut to the event loop with the start stamp and bench.json.
for v in $(echo "${G5_ITLB_STAT:-}" | tr , " "); do
    out="$res/itlb_$v"; mkdir -p "$out/plugin"
    stamp "instruction TLB counters: $v"
    python3 -c 'import time; print(time.clock_gettime(time.CLOCK_MONOTONIC))' > "$out/start_monotonic.txt"
    ( eval "export $(pool_env "$v")"
      perf stat -x , -I 1000 -e "task-clock,cycles:u,instructions:u,bp_l1_tlb_miss_l2_tlb_hit:u,bp_l1_tlb_miss_l2_tlb_miss:u,ic_fetch_stall.ic_stall_any:u" -o "$out/stat.csv" -- \
        "$G5_REPO_DIR/stack/run_in_image.sh" python3 "$G5_REPO_DIR/bench/bench.py" throughput --input "$G5_INPUT" \
        --result "$out/throughput.json" --out-dir "$scr/itlb_$v" \
        --procs 16 --threads 8 --events-per-proc 16 --label "16x8 under perf stat, $v" > "$out/run.log" 2>&1 )
    for d in "$scr/itlb_$v"/*/; do cp "$d/bench.json" "$out/plugin/$(basename "$d").json"; done
    rm -f "$scr/itlb_$v"/*/edm4hep.root
done
# 7. G5_PERF_OF=<v1>,<v2>,...: function-level profile (bench/perf_profile.sh, 64 events on 16 cores) of each variant, side by side.
i=0
for v in $(echo "${G5_PERF_OF:-}" | tr , " "); do
    ( eval "export $(pool_env "$v")"; export G5_PERF_CORE=$((i * 16)) G5_PERF_DIR="perf_$v"
      bash "$G5_REPO_DIR/bench/perf_profile.sh" "$res/perf_$v" 64 16 > "$res/perf_$v.log" 2>&1 ) &
    i=$((i + 1))
done
wait
stamp "role $role done"
