#!/usr/bin/env bash
# sim.sh <tag> <event file> <slots> <capacity> <extra json members> : celer-sim on one GPU. SIM_GPU, SIM_CELER, SIM_OUT
source /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/env_wp5.sh
C=${SIM_CELER:-$W/wp5/install/celeritas_vgs}; D=$PSCRATCH/geant5_wp5/sim; O=${SIM_OUT:-$D/out}; mkdir -p $O
N=/opt/nvidia/hpc_sdk/Linux_x86_64/25.5
export G5_G4DATA=/tmp/g5_g4data_$USER G5_MOUNTS="$G5_WORK:$G5_SCRATCH:/tmp:$G5_EXTRA_MOUNTS"
[ -f $G5_G4DATA/.complete ] || { mkdir -p $G5_G4DATA; tar -xf $G5_G4DATA_SRC -C $G5_G4DATA && touch $G5_G4DATA/.complete; }
export G5_PLUGIN_PATH=$C/lib:${SIM_VG:-$W/wp5/install/vecgeom2}/lib:$N/cuda/12.9/lib64:$N/math_libs/12.9/lib64
cat > $O/$1.inp.json <<J
{"geometry_file":"${SIM_GDML:-$D/odd.gdml}","physics_file":"${SIM_PHYS:-$D/physics.root}","event_file":"$2","num_track_slots":$3,"initializer_capacity":$4,"secondary_stack_factor":${SIM_STACK:-2.0},"use_device":true,"cuda_stack_size":${SIM_CSTACK:-16384},"merge_events":${SIM_MERGE:-false},"seed":20261209,"write_track_counts":true,"write_step_times":true,"log_progress":1,"transporter_result":true,"warm_up":${SIM_WARM:-true},"action_times":${SIM_TIMES:-false}${5:+,$5}}
J
exec timeout ${SIM_TIMEOUT:-1500} $W/wp5/Geant5/stack/run_in_image.sh bash -c "source $W/wp5/Geant5/stack/env.sh >/dev/null 2>&1; export G4LEDATA=\$(ls -d /g4data/*EMLOW* 2>/dev/null | head -1); export CUDA_VISIBLE_DEVICES=${SIM_GPU:-0} ${SIM_ENV:-} CELER_LOG=info CELER_DISABLE_PARALLEL=1 OMP_NUM_THREADS=1; cd $O; time $C/bin/celer-sim $1.inp.json > $1.out.json" 2> $O/$1.err
