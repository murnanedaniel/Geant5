#!/usr/bin/env bash
# One node of the telemetry job. Usage: telemetry_role.sh <role> <result dir>
#   callgraph  Geant4 and DD4hep with frame pointers, their bit-identity and speed checks,
#              call-graph profiles with and without the step context
#   counters   hardware counters (perf stat, perf record by category) and allocation counting
#              on the image build
#   scaling    single particles, counters of the production layout on a full node
role="${1:?role}"
res="${2:?result dir}"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
scr="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/$role"
mkdir -p "$res" "$scr"
cd "$scr"
stamp "role $role, results in $res, commit $G5_GIT_COMMIT"
tel="$G5_REPO_DIR/bench/telemetry"
src="${G5_SOURCES:-$G5_WORK/cache/src}"
# Thread ids inside the container must be the ones perf sees on the host (step context join).
export G5_RUN_ARGS="--pid=host --network=host"
FP_FLAGS="-march=x86-64 -mtune=generic -fno-omit-frame-pointer -mno-omit-leaf-frame-pointer"
G4FP=/tmp/g5install/geant4-11.3.2-fp
DDFP=/tmp/g5install/dd4hep-a3fdbc43-fp
EVENTS="${G5_TEL_EVENTS:-16}"
REF="$G5_REPO_DIR/results/baseline-2026-12-08/62875347/fingerprint_stock_T1_first16.json"
mono() { python3 -c 'import time; print("%.6f" % time.monotonic())'; }

# One run of the golden unit.
#   run <name> <cpus> <build: stock|g4fp|fullfp> <threads> <wrapper> [extra ddsim args]
#   wrapper: none | perfcg (call graph) | stat:<events> | rec:<events> | malloc
run() {
    local name="$1" cpus="$2" build="$3" threads="$4" wrap="$5"
    shift 5
    local d="$scr/$name"
    mkdir -p "$d"
    local envs=(env -u G5_G4_PREFIX -u G5_DD4HEP_PREFIX)
    case "$build" in
        g4fp) envs+=(G5_G4_PREFIX=$G4FP) ;;
        fullfp) envs+=(G5_G4_PREFIX=$G4FP G5_DD4HEP_PREFIX=$DDFP) ;;
    esac
    local cmd=("$G5_REPO_DIR/stack/run_in_image.sh")
    local dd=(python3 "$G5_REPO_DIR/stack/ddsim_golden.py" --input "$G5_INPUT" --output "$d/edm4hep.root"
              --events "$EVENTS" --threads "$threads" --seed 1001 --bench-json "$d/bench.json" --dump-maps "$d/maps.txt" "$@")
    if [ "$wrap" = malloc ]; then
        envs+=(G5_MALLOC_OUT="$d/malloc" G5_MALLOC_SAMPLE="${G5_MALLOC_SAMPLE:-16384}")
        cmd+=(bash -c 'LD_PRELOAD="$G5_PLUGIN_PATH/libg5malloc.so${LD_PRELOAD:+:$LD_PRELOAD}" exec "$@"' g5)
    fi
    local pre=()
    case "$wrap" in
        perfcg) pre=(perf record -q -e cycles:u --call-graph fp -F "${G5_PERF_FREQ:-1999}" -k CLOCK_MONOTONIC -o "$d/perf.data" --) ;;
        stat:*) pre=(perf stat -x , -I 1000 -e "task-clock,${wrap#stat:}" -o "$d/stat.csv" --) ;;
        rec:*) pre=(perf record -q -e "${wrap#rec:}" -F 499 -k CLOCK_MONOTONIC -o "$d/perf.data" --) ;;
    esac
    echo "$name cpus=$cpus build=$build threads=$threads wrap=$wrap args=$*" > "$d/what.txt"
    mono > "$d/start_monotonic.txt"
    "${envs[@]}" taskset -c "$cpus" "${pre[@]}" "${cmd[@]}" "${dd[@]}" > "$d/run.log" 2>&1
    echo "rc=$?" >> "$d/what.txt"
}

fingerprint() {
    for n in "$@"; do
        inimage python3 "$G5_REPO_DIR/bench/gate/bitwise.py" fingerprint "$scr/$n/edm4hep.root" -o "$res/$n/fingerprint.json" > /dev/null 2>&1
        inimage python3 "$G5_REPO_DIR/bench/gate/bitwise.py" compare "$REF" "$res/$n/fingerprint.json" \
            --json "$res/$n/bitwise_vs_reference.json" | tail -1 | sed "s/^/$n: /"
    done
}
collect() {
    for d in "$scr"/*/; do
        n=$(basename "$d")
        [ -f "$d/what.txt" ] || continue
        mkdir -p "$res/$n"
        cp "$d/what.txt" "$d/start_monotonic.txt" "$res/$n/" 2>/dev/null
        cp "$d/bench.json" "$res/$n/bench.json" 2>/dev/null
        cp "$d/stat.csv" "$res/$n/" 2>/dev/null
        grep -E "G5_DDSIM_DONE|G5_LIBS" "$d/run.log" > "$res/$n/libs.txt"
        tail -n 30 "$d/run.log" > "$res/$n/run_tail.log"
    done
}
src_setup() {
    mkdir -p /tmp/g5src
    [ -d /tmp/g5src/geant4-v11.3.2 ] || tar -xzf "$src/geant4.tar.gz" -C /tmp/g5src
    [ -d /tmp/g5src/DD4hep ] || (cd "$src" && tar -cf - --exclude=.git DD4hep) | tar -xf - -C /tmp/g5src
    export G5_G4_SOURCE=/tmp/g5src/geant4-v11.3.2
}

# Core 8k is the first core of CCX k (8 cores and one L3 per CCX on the EPYC 7763). Every run
# of a role starts at the same time on its own CCX.
case "$role" in
callgraph)
    src_setup
    # ninja with one job per logical CPU ran out of file descriptors in the container.
    ulimit -n "$(ulimit -Hn)" 2>/dev/null
    export G5_BUILD_JOBS="${G5_BUILD_JOBS:-128}"
    stamp "Geant4 with frame pointers (open files limit $(ulimit -n))"
    t0=$(date +%s)
    G5_CXX_FLAGS="$FP_FLAGS" G5_C_FLAGS="$FP_FLAGS" inimage "$G5_REPO_DIR/stack/build_geant4.sh" \
        /tmp/g5src/geant4-v11.3.2 /tmp/g5build/geant4-fp $G4FP > "$res/build_geant4_fp.log" 2>&1
    echo "build_geant4_fp rc=$? wall_s=$(( $(date +%s) - t0 ))" | tee "$res/build_geant4_fp.status"
    stamp "DD4hep with frame pointers, against it"
    t0=$(date +%s)
    G5_G4_PREFIX=$G4FP G5_CXX_FLAGS="$FP_FLAGS" inimage "$G5_REPO_DIR/stack/build_dd4hep.sh" \
        /tmp/g5src/DD4hep /tmp/g5build/dd4hep-fp $DDFP > "$res/build_dd4hep_fp.log" 2>&1
    echo "build_dd4hep_fp rc=$? wall_s=$(( $(date +%s) - t0 ))" | tee "$res/build_dd4hep_fp.status"
    grep -E "^CMAKE_(C|CXX)_FLAGS:" /tmp/g5build/geant4-fp/CMakeCache.txt > "$res/build_flags.txt" 2>/dev/null
    grep -E "^CMAKE_CXX_FLAGS:" /tmp/g5build/dd4hep-fp/CMakeCache.txt >> "$res/build_flags.txt" 2>/dev/null
    stamp "builds and call graphs: 7 runs at once"
    run fpstock        0   stock  1 none &
    run fpstock_rep    8   stock  1 none &
    run g4fp           16  g4fp   1 none &
    run fullfp         24  fullfp 1 none &
    run fullfp_cg      32  fullfp 1 perfcg &
    run fullfp_cg_tag  40  fullfp 1 perfcg --tag-log "$scr/fullfp_cg_tag/tags" &
    run fullfp_cg_tag_mt4 48-51 fullfp 4 perfcg --tag-log "$scr/fullfp_cg_tag_mt4/tags" &
    wait
    stamp "runs done"
    collect
    fingerprint fpstock fpstock_rep g4fp fullfp fullfp_cg_tag
    find "${scr:?}" -maxdepth 2 -name edm4hep.root -delete
    stamp "call trees"
    for n in fullfp_cg fullfp_cg_tag fullfp_cg_tag_mt4; do
        inimage "$tel/make_symfs.sh" "$scr/$n/maps.txt" "$scr/$n/symfs" "$G5_PLUGIN_PATH/libGeant5Bench.so" > /dev/null
        tags=()
        [ -d "$scr/$n/tags" ] && tags=(--tags "$scr/$n/tags")
        perf script -i "$scr/$n/perf.data" --symfs "$scr/$n/symfs" --ns -F tid,time,ip,sym,dso --no-inline 2> "$res/$n/perf_script.err" \
            | python3 "$tel/calltree.py" --plugin-json "$scr/$n/bench.json" "${tags[@]}" --g4-source "$G5_G4_SOURCE" \
                --out "$res/$n/calltree.json" --folded "$res/$n/stacks.folded" --label "$n" > "$res/$n/calltree.log" 2>&1 &
    done
    wait
    gzip -f "$res"/*/stacks.folded 2>/dev/null
    # perf.data, symbol trees and tag logs stay on scratch; they are large.
    ls -la "$scr"/*/ > "$res/scratch_listing_callgraph.txt"
    ;;
counters)
    src_setup
    stamp "counters and allocations on the image build: 12 runs at once"
    run stock          0   stock  1 none &
    run stock_rep      8   stock  1 none &
    run stat_core      48  stock  1 "stat:cycles:u,instructions:u,branches:u,branch-misses:u,ic_fetch_stall.ic_stall_any:u" &
    run stat_l1        56  stock  1 "stat:L1-dcache-loads:u,L1-dcache-load-misses:u,ls_dmnd_fills_from_sys.lcl_l2:u,ls_dmnd_fills_from_sys.int_cache:u,ls_dmnd_fills_from_sys.mem_io_local:u" &
    run stat_l2        64  stock  1 "stat:l2_cache_req_stat.ic_dc_miss_in_l2:u,l2_cache_req_stat.ic_dc_hit_in_l2:u,ls_dmnd_fills_from_sys.ext_cache_local:u,ls_dmnd_fills_from_sys.mem_io_remote:u,ls_dmnd_fills_from_sys.ext_cache_remote:u" &
    run stat_tlb       72  stock  1 "stat:L1-icache-load-misses:u,dTLB-load-misses:u,ls_l1_d_tlb_miss.all:u,iTLB-load-misses:u,op_cache_hit_miss.op_cache_miss:u" &
    run stat_stall     80  stock  1 "stat:de_dis_dispatch_token_stalls2.retire_token_stall:u,de_dis_dispatch_token_stalls1.load_queue_rsrc_stall:u,de_dis_dispatch_token_stalls1.store_queue_rsrc_stall:u,de_dis_uop_queue_empty_di0:u,ex_ret_ops:u" &
    run rec_ipc        88  stock  1 "rec:cycles:u,instructions:u" &
    run rec_miss       96  stock  1 "rec:branch-misses:u,L1-dcache-load-misses:u,l2_cache_req_stat.ic_dc_miss_in_l2:u,ls_dmnd_fills_from_sys.mem_io_local:u" &
    run malloc         104 stock  1 malloc &
    run malloc_mt4     120-123 stock 4 malloc &
    wait
    stamp "runs done"
    collect
    fingerprint stock stock_rep malloc
    find "${scr:?}" -maxdepth 2 -name edm4hep.root -delete
    stamp "counters by category and allocation sources"
    for n in rec_ipc rec_miss; do
        inimage "$tel/make_symfs.sh" "$scr/$n/maps.txt" "$scr/$n/symfs" > /dev/null
        perf script -i "$scr/$n/perf.data" --symfs "$scr/$n/symfs" --ns -F time,event,period,ip,sym,dso 2> "$res/$n/perf_script.err" \
            | python3 "$tel/counters.py" sampled --plugin-json "$scr/$n/bench.json" --g4-source "$G5_G4_SOURCE" \
                --out "$res/$n/by_category.json" > "$res/$n/by_category.log" 2>&1 &
    done
    for n in malloc malloc_mt4; do
        inimage python3 "$tel/alloc.py" "$scr/$n"/malloc_*.txt --plugin-json "$scr/$n/bench.json" --g4-source "$G5_G4_SOURCE" \
            --out "$res/$n/alloc.json" > "$res/$n/alloc.log" 2>&1 &
    done
    wait
    ls -la "$scr"/*/ > "$res/scratch_listing_counters.txt"
    ;;
scaling)
    if [ "${G5_TEL_SKIP_SINGLE:-0}" != 1 ]; then
    stamp "single particles, without the step profiler (time, memory) and with it (steps, tracks)"
    bench single-particle --particles e-,gamma,pi-,neutron --energies 1,10,100 --no-profile \
        --result "$res/single_particle_plain.json" --out-dir "$scr/sp_plain" &
    bench single-particle --particles e-,gamma,pi-,neutron --energies 1,10,100 --core-offset 64 \
        --result "$res/single_particle_profiled.json" --out-dir "$scr/sp_prof" &
    wait
    fi
    stamp "production layout on a full node, two counter passes"
    for pass in a b; do
        case $pass in
            a) ev="cycles:u,instructions:u,branch-misses:u,l2_cache_req_stat.ic_dc_miss_in_l2:u,ls_dmnd_fills_from_sys.mem_io_local:u" ;;
            b) ev="L1-dcache-loads:u,L1-dcache-load-misses:u,de_dis_dispatch_token_stalls2.retire_token_stall:u,ls_dmnd_fills_from_sys.int_cache:u,ls_dmnd_fills_from_sys.ext_cache_local:u" ;;
        esac
        out="$res/node_16x8_$pass"
        mkdir -p "$out/plugin"
        mono > "$out/start_monotonic.txt"
        perf stat -x , -I 1000 -e "task-clock,$ev" -o "$out/stat.csv" -- \
            "$G5_REPO_DIR/stack/run_in_image.sh" python3 "$G5_REPO_DIR/bench/bench.py" throughput --input "$G5_INPUT" \
            --result "$out/throughput.json" --out-dir "$scr/node_$pass" \
            --procs 16 --threads 8 --events-per-proc 16 --label "16x8 under perf stat, pass $pass" > "$out/run.log" 2>&1
        for d in "$scr/node_$pass"/*/; do cp "$d/bench.json" "$out/plugin/$(basename "$d").json"; done
    done
    ;;
*)
    echo "unknown role $role"; exit 2 ;;
esac
# A role fails if a build or a run failed; the job script reports it.
fail=0
for st in "$res"/build_*.status; do
    [ -f "$st" ] && ! grep -q "rc=0 " "$st" && { echo "FAILED: $(cat "$st")"; fail=1; }
done
for w in "$scr"/*/what.txt; do
    [ -f "$w" ] && ! grep -q "^rc=0$" "$w" && { echo "FAILED run: $(head -1 "$w") $(tail -1 "$w")"; fail=1; }
done
if [ "$role" = scaling ]; then
    for j in "$res"/single_particle_*.json "$res"/node_16x8_*/throughput.json; do
        [ -f "$j" ] || continue
        grep -q '"all_ok": true' "$j" || { echo "FAILED: $j has failed workers"; fail=1; }
    done
fi
stamp "role $role done, status $([ $fail = 0 ] && echo ok || echo FAILED)"
exit $fail
