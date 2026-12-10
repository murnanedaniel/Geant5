#!/usr/bin/env bash
# One node: the branch of the null field, merged with main, against main, with the null field off in both.
# Both plugins are compiled in the image from clean checkouts, and each side runs its own steering and bench.py.
#   stack   256 golden events (64 x 1 x 4), profile-guided build, 25.5 ns limit, slab walk, lean electrons, zero-field driver
#   plain   the same events and build without any option
# Then the new code itself, 4 x 4 threads x 8 events: null field with the zero-field driver, and the helix on top.
# Event files stay in /tmp and end with the job. Argument "dry": checks on the login node only.
#SBATCH -J g5-wp9-mergeid
#SBATCH -o mergeid-%j.out
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp9; source $W/env_wp9.sh; unset G5_PLUGIN_PATH G5_STEERING_ARGS
key=$G5_LAB/wp2/cache/builds/pgo-tls-name-89643cfb8210; A=$W/snap_main B=$W/snap_merge
for x in $key.tar $key-mt.tar $G5_INPUT $G5_G4DATA_SRC $A/bench/bench.py $B/bench/bench.py; do [ -s $x ] || { echo "missing $x"; exit 2; }; done
for d in $A $B; do [ -z "$(git -C $d status --porcelain)" ] || { echo "$d is not clean"; exit 2; }; echo "$(basename $d) $(git -C $d rev-parse HEAD)"; done
stack=(--late-limit 25.5 --slab-walk both --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on)
if [ "${1:-}" = dry ]; then
    for d in $A $B; do G5_G4DATA=$G5_LAB/wp0/cache/g4data G5_MOUNTS=$G5_LAB $d/stack/run_in_image.sh bash -c "python3 $d/bench/bench.py throughput --help" > /tmp/h.$$ 2>&1
        for o in late-limit slab-walk steering-arg core-offset keep-output pin; do grep -q -- "--$o" /tmp/h.$$ || { echo "$d: no --$o"; tail -3 /tmp/h.$$; exit 1; }; done; done; rm -f /tmp/h.$$
    echo "dry run passed"; exit 0; fi
export G5_SCRATCH=/tmp/g5mergeid; res=$W/runs/mergeid-$SLURM_JOB_ID; mkdir -p $res $G5_SCRATCH /tmp/g5install
source $B/bench/jobs/node_setup.sh; export G5_REPO_DIR
tar -xf $key.tar -C /tmp/g5install && tar -xf $key-mt.tar -C /tmp/g5install || exit 3
for s in main merge; do mkdir -p $G5_SCRATCH/plugin_$s
    $W/snap_$s/stack/run_in_image.sh bash $W/snap_$s/bench/plugin/build.sh $G5_SCRATCH/plugin_$s > $res/build_$s.log 2>&1 || { stamp "plugin $s: build failed"; grep -E "error|Error" $res/build_$s.log | head -20; exit 3; }
    stamp "plugin $s built, $(grep -c warning: $res/build_$s.log) warnings"; done
sha256sum $G5_SCRATCH/plugin_*/*.so | tee $res/code.txt
b=/tmp/g5install/bo-pgo-tls-name; export G5_G4_PREFIX=$b-g4 G5_DD4HEP_PREFIX=$b-dd4hep
export G5_PRELOAD="$(ls $b-g4/lib/libG4*.so | paste -sd:):/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2"
pool() { # <side> <tag> <core offset> <procs> <threads> <events> <options>
    local s=$1 t=$2 c=$3 p=$4 w=$5 n=$6; shift 6
    ( export G5_PLUGIN_PATH=$G5_SCRATCH/plugin_$s G5_REPO_DIR=$W/snap_$s
      cd $G5_SCRATCH; $W/snap_$s/stack/run_in_image.sh python3 $W/snap_$s/bench/bench.py throughput --input $G5_INPUT --result $res/pool_$t.json --out-dir $G5_SCRATCH/$t \
        --procs $p --threads $w --events-per-proc $n --seed 1001 --pin compact --core-offset $c --keep-output "$@" > $res/pool_$t.log 2>&1 )
    (cd $G5_SCRATCH/$t && grep -H "G5_WINDOW\|G5_NULLFIELD\|G5_UNIFORM\|G5_SLAB_WALK [gn].*tracks\|G5_ELECTRON_MANAGER\|G5_ZERO_FIELD\|G5_DDSIM_DONE" w*/log.txt) > $res/logs_$t.txt
    local ok=$(grep -c "G5_DDSIM_DONE rc=0" $res/logs_$t.txt); stamp "pool $t: $ok of $p processes ended well"; [ $ok = $p ] || { tail -5 $res/pool_$t.log; return 1; }; }
bad=0
for k in stack plain; do
    o=(); [ $k = plain ] || o=("${stack[@]}")
    pool main ${k}_main 0 64 1 4 "${o[@]}" & pool merge ${k}_merge 64 64 1 4 "${o[@]}" & wait
    for s in main merge; do ( unset G5_PRELOAD; inimage bash -c 'set -o pipefail; ls "$0"/*/edm4hep.root | xargs -P 48 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json > /dev/null" \
        && python3 $1/bitwise.py merge "$0"/*/edm4hep.root.fp.json -o "$2"' $G5_SCRATCH/${k}_$s $A/bench/gate $G5_SCRATCH/fp_${k}_$s.json ) || bad=1; done
    python3 $B/bench/gate/same_options.py $res/logs_${k}_main.txt $res/logs_${k}_merge.txt --tested nothing > $res/options_$k.txt 2>&1 || { bad=1; stamp "$k: options differ"; }
    tail -1 $res/options_$k.txt; grep -c G5_NULLFIELD $res/logs_${k}_merge.txt
    ( unset G5_PRELOAD; inimage python3 $A/bench/gate/bitwise.py compare $G5_SCRATCH/fp_${k}_main.json $G5_SCRATCH/fp_${k}_merge.json --json $res/bitwise_$k.json ) > $res/bitwise_$k.txt 2>&1 || bad=1
    stamp "$k: events $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["events_compared"])' $res/bitwise_$k.json), $(tail -1 $res/bitwise_$k.txt)"
done
pool merge null 0 4 4 8 "${stack[@]}" --null-field $G5_NULL_FIELD & pool merge nullhelix 64 4 4 8 --null-field $G5_NULL_FIELD --uniform-field helix:Pixels,PST,ShortStrips,LongStrips & wait
for t in null nullhelix; do python3 - $B $res/logs_$t.txt $G5_NULL_FIELD <<'P' || bad=1
import re, sys
sys.path.insert(0, sys.argv[1] + "/bench/gate")
from options_active import null_field_lines
log = open(sys.argv[2]).read(); n, ok = null_field_lines(log, sys.argv[3], 16)
print(sys.argv[2].split("/")[-1], "null field", n, "in every one of 16 threads:", ok); print(sorted(set(re.findall(r"G5_NULLFIELD done.*|G5_UNIFORM .*", log))))
sys.exit(not ok)
P
done
stamp "ended, bad=$bad"; exit $bad
