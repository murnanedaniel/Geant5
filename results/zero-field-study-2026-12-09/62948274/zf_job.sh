#!/usr/bin/env bash
#SBATCH -A m4958 -C cpu -q debug -N 1 -t 00:30:00 --exclusive -J g5-wp10-zf
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp10/runs/slurm-zf-%j.out
# Study X34, first step: every call of the integration driver on golden events, shortened against stock, production build, official options.
P=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp10; source $P/el_env.sh; [ -n "${ZF_DRY:-}" ] || unset G5_G4DATA
export G5_SCRATCH=/tmp/g5wp10zf G5_PLUGIN_PATH=$P/install/zf1; mkdir -p $G5_SCRATCH
here=$P/Geant5_zf; res=$P/runs/zf_${SLURM_JOB_ID:-dry}; mkdir -p $res; D=${G5_G4DATA:-}
source $here/bench/jobs/node_setup.sh; [ -n "$D" ] && export G5_G4DATA=$D
scr=$(mktemp -d $G5_SCRATCH/zf.XXXXXX); mkdir -p /tmp/g5install; b=bo-pgo-tls-name
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
[ -d /tmp/g5install/$b-g4 ] || tar -xf $G5_PROD_TAR -C /tmp/g5install || exit 1
export G5_G4_PREFIX=/tmp/g5install/$b-g4 G5_DD4HEP_PREFIX=/tmp/g5install/$b-dd4hep
export G5_PRELOAD="$(ls $G5_G4_PREFIX/lib/libG4*.so | paste -sd:):$tbb"
{ git -C $here rev-parse HEAD; git -C $here status --short; sha256sum $G5_PLUGIN_PATH/*.so $G5_PROD_TAR; } | tee $res/code.txt
read -r p t n <<< "${ZF_POOL:-16 16 64}"
stamp "pool $p x $t x $n"
bench throughput --input $G5_INPUT --result $res/pool.json --out-dir $scr/o --procs $p --threads $t --events-per-proc $n --seed 1001 --slab-walk both \
    --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field-study --steering-arg="${ZF_REC:-80,70000}" > $res/pool.log 2>&1
grep -h "G5_ZEROFIELD\|G5_SLAB_WALK [gn].*tracks\|G5_ELECTRON_MANAGER\|G5_DDSIM_DONE\|G5ZeroFieldStudy" $scr/o/w*/log.txt | cut -c1-900 > $res/logs.txt
python3 $P/zf_sum.py $res/logs.txt | tee $res/summary.txt
python3 -c 'import json,sys; p=json.load(open(sys.argv[1]))["pool"]; print("ok=%s node_ms=%.2f cpu_s=%.3f" % (p["all_ok"], p["node_ms_per_event_steady"], p["cpu_s_per_event_loop"]))' $res/pool.json
grep -h "G5_ZEROFIELD solenoid\|G5_ZEROFIELD driver" $res/logs.txt | sort | uniq -c; grep -h "libG4geometry\|libDDG4" $scr/o/w0*/log.txt | head -3
stamp "job done"
