#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:30:00
#SBATCH -J g5-gpu-screen
#SBATCH -o g5-gpu-%j.out
# One GPU node: 256 golden events with Celeritas (VecGeom) on 4 A100, then Geant4 alone, same events and seeds.
source ${G5_WORK:?}/wp5/env_wp5.sh
export G5_CELER=$W/wp5/install/celeritas_vg
source $W/wp5/Geant5/bench/jobs/node_setup.sh
export G5_MOUNTS="$G5_MOUNTS:/opt/nvidia/hpc_sdk"
export G5_PLUGIN_PATH=$G5_CELER/lib:$W/wp5/install/vecgeom/lib:/opt/nvidia/hpc_sdk/Linux_x86_64/25.5/cuda/12.9/lib64:/opt/nvidia/hpc_sdk/Linux_x86_64/25.5/math_libs/12.9/lib64:$W/wp2/cache/plugin_v2
res=$W/wp5/runs/screen_$SLURM_JOB_ID; scr=$G5_SCRATCH/screen_$SLURM_JOB_ID; mkdir -p $res $scr; cd $scr
nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used --format=csv,noheader -l 2 > $res/gpu.csv &
C="--steering-arg=--celeritas --steering-arg=--celer-field-map --steering-arg=$G5_CELER_FIELD --steering-arg=--celer-max-tracks --steering-arg=${G5_CELER_TRACKS:-131072} --steering-arg=--celer-init-capacity --steering-arg=4194304"
run() {  # run <tag> <procs> <threads> <events per proc> [celeritas args]
    tag=$1; p=$2; t=$3; n=$4; shift 4
    stamp "$tag"; echo "$tag start $(date +%s)" >> $res/marks.txt
    bench throughput --input "$G5_INPUT" --result "$res/throughput_$tag.json" --out-dir "$scr/$tag" \
        --procs $p --threads $t --events-per-proc $n --seed 3001 --keep-output --label "$tag" "$@"
    echo "$tag end $(date +%s)" >> $res/marks.txt
    mkdir -p $res/$tag; for d in $scr/$tag/*/; do w=$(basename $d); cp $d/bench.json $res/$tag/$w.json 2>/dev/null; tail -40 $d/log.txt > $res/$tag/$w.log; done
}
export G5_RUN_ENV="G5_WORKER_GPUS=4 CELER_LOG=warning CELER_LOG_LOCAL=error"
run celer_8x8 8 8 32 $C
run celer_16x4 16 4 16 $C
run celer_16x8smt 16 8 16 $C
export G5_RUN_ENV=""
export G5_RUN_ENV=""
run g4_8x8 8 8 32
run g4_16x8smt 16 8 16
kill %1
echo done
