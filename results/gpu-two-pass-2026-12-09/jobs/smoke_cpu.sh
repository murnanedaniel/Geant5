#!/usr/bin/env bash
# smoke.sh <tag> <ddsim_golden args...>   one ddsim process in the image, on the current host
# SMOKE_GPU: device index for the process; SMOKE_CPUS: taskset list; SMOKE_TIMEOUT: seconds
set -uo pipefail
source /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/env_wp5.sh; unset G5_RUN_ARGS; G5_EXTRA_MOUNTS=/tmp
R=$W/wp5/Geant5
export G5_G4DATA=/tmp/g5_g4data_$USER
if [ ! -f $G5_G4DATA/.complete ]; then mkdir -p $G5_G4DATA && tar -xf $G5_G4DATA_SRC -C $G5_G4DATA && touch $G5_G4DATA/.complete; fi
export G5_MOUNTS="$G5_WORK:$G5_SCRATCH:/tmp"
export G5_PLUGIN_PATH=$G5_CELER/lib:${G5_VG:-$W/wp5/install/vecgeom}/lib:/opt/nvidia/hpc_sdk/Linux_x86_64/25.5/cuda/12.9/lib64:/opt/nvidia/hpc_sdk/Linux_x86_64/25.5/math_libs/12.9/lib64:$W/wp5/cache/plugin_two
tag=$1; shift
out=${SMOKE_OUT:-$G5_SCRATCH/smoke}/$tag; mkdir -p $out; cd $out
export G5_RUN_ENV="${G5_RUN_ENV:-} CELER_LOG=info CELER_LOG_LOCAL=warning CUDA_VISIBLE_DEVICES=${SMOKE_GPU:-0}"
pin=""; [ -n "${SMOKE_CPUS:-}" ] && pin="taskset -c $SMOKE_CPUS"
t0=$(date +%s)
timeout ${SMOKE_TIMEOUT:-900} $R/stack/run_in_image.sh bash -c "source $R/stack/env.sh; $pin python3 $R/stack/ddsim_golden.py --output $out/out.edm4hep.root --bench-json $out/bench.json $*" > $out/log.txt 2>&1
echo "rc=$? wall=$(( $(date +%s) - t0 )) $tag"
