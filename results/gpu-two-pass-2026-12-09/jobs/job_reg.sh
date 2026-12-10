#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:30:00
#SBATCH -J g5-gpu-reg
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/reg_%j.out
# One GPU node: 256 golden events with Celeritas (VecGeom) on 4 A100, then Geant4 alone, same events and seeds.
source /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/env_wp5.sh
export G5_CELER=$W/wp5/install/celeritas_vg2
source $W/wp5/Geant5/bench/jobs/node_setup.sh
export G5_MOUNTS="$G5_MOUNTS:/opt/nvidia/hpc_sdk"
export G5_PLUGIN_PATH=$G5_CELER/lib:$W/wp5/install/vecgeom/lib:/opt/nvidia/hpc_sdk/Linux_x86_64/25.5/cuda/12.9/lib64:/opt/nvidia/hpc_sdk/Linux_x86_64/25.5/math_libs/12.9/lib64:$W/wp2/cache/plugin_v2
res=$W/wp5/runs/reg_$SLURM_JOB_ID; scr=$G5_SCRATCH/reg_$SLURM_JOB_ID; mkdir -p $res $scr; cd $scr
nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used --format=csv,noheader -l 2 > $res/gpu.csv &
mkC() { C="--steering-arg=--celeritas --steering-arg=--celer-field-map --steering-arg=$G5_CELER_FIELD --steering-arg=--celer-max-tracks --steering-arg=${1:-131072} --steering-arg=--celer-init-capacity --steering-arg=4194304"; }
mkC
run() {  # run <tag> <procs> <threads> <events per proc> [celeritas args]
    tag=$1; p=$2; t=$3; n=$4; shift 4
    stamp "$tag"; echo "$tag start $(date +%s)" >> $res/marks.txt
    bench throughput --input "$G5_INPUT" --result "$res/throughput_$tag.json" --out-dir "$scr/$tag" \
        --procs $p --threads $t --events-per-proc $n --seed 3001 --keep-output --label "$tag" "$@"
    echo "$tag end $(date +%s)" >> $res/marks.txt
    mkdir -p $res/$tag; for d in $scr/$tag/*/; do w=$(basename $d); cp $d/bench.json $res/$tag/$w.json 2>/dev/null; cp $d/ddceler.out.json $res/$tag/$w.celer.json 2>/dev/null; [ -f $d/offload.root ] && cp $d/offload.root $res/$tag/$w.offload.root; [ -f $d/physics.root ] && [ $w = w000 ] && cp $d/physics.root $d/ddceler.out.gdml $res/$tag/; tail -40 $d/log.txt > $res/$tag/$w.log; done
}
B="G5_WORKER_GPUS=4 CELER_LOG=warning CELER_LOG_LOCAL=error G5_CELER_GDML=0"
R4="--steering-arg=--celer-region --steering-arg=ECalBarrelRegion --steering-arg=--celer-region --steering-arg=ECalEndcapRegion --steering-arg=--celer-region --steering-arg=HCalBarrelRegion --steering-arg=--celer-region --steering-arg=HCalEndcapRegion"
R2="--steering-arg=--celer-region --steering-arg=ECalBarrelRegion --steering-arg=--celer-region --steering-arg=ECalEndcapRegion"
export G5_RUN_ENV="$B CELER_KILL_OFFLOAD=1"
run regkill 8 8 32 $C $R4
export G5_RUN_ENV="$B G5_CELER_NO_FIELD=1"
run reg4_nofield 8 8 32 $C $R4
export G5_RUN_ENV="G5_WORKER_GPUS=4 CELER_LOG=warning CELER_LOG_LOCAL=error G5_CELER_NO_FIELD=1 G5_CELER_OFFLOAD_FILE=offload.root G5_CELER_PHYSICS_FILE=physics.root"
run reg4_dump 8 8 8 $C $R4
export G5_RUN_ENV="$B G5_CELER_NO_FIELD=1"
run reg4_nofield_16x8 16 8 16 $C $R4
export G5_RUN_ENV="$B G5_CELER_NO_FIELD=1 G5_CELER_SD=0"
run reg4_nofield_nosd 8 8 16 $C $R4
kill %1
echo done
