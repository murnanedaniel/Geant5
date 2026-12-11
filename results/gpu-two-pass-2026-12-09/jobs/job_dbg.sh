#!/usr/bin/env bash
#SBATCH -A m4958_g
#SBATCH -C gpu
#SBATCH -q debug
#SBATCH -N 1
#SBATCH --gpus 4
#SBATCH -t 00:20:00
#SBATCH -J g5-gpu-dbg
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/dbg_%j.out
# Which input makes the standalone pass fail: events, geometry version, warm-up, host or device.
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; D=$PSCRATCH/geant5_wp5/sim; cd $W
export SIM_OUT=$D/job_$SLURM_JOB_ID SIM_TIMEOUT=500; mkdir -p $SIM_OUT; mkdir -p /tmp/g5_g4data_$USER
[ -f /tmp/g5_g4data_$USER/.complete ] || { tar -xf $W/../wp2/cache/g4data.tar -C /tmp/g5_g4data_$USER && touch /tmp/g5_g4data_$USER/.complete; }
V1="SIM_CELER=$W/install/celeritas_vg2 SIM_VG=$W/install/vecgeom"
SIM_TIMES=true SIM_GPU=0 ./sim.sh gun $D/offload_gun.root 16384 262144 &
SIM_TIMES=true SIM_GPU=1 ./sim.sh bank4 $D/bank4.root 262144 4194304 &
env $V1 SIM_TIMES=true SIM_GPU=2 ./sim.sh bank4_vg1 $D/bank4.root 262144 4194304 &
env $V1 SIM_GPU=3 ./sim.sh gun_vg1 $D/offload_gun.root 16384 262144 &
./sim_host.sh host_gun $D/offload_gun.root 1024 262144 &
./sim_host.sh host_bank4 $D/bank4.root 4096 4194304 &
wait
SIM_WARM=false SIM_GPU=0 ./sim.sh gun_nowarm $D/offload_gun.root 16384 262144 &
SIM_GPU=1 ./sim.sh bank4_field $D/bank4.root 262144 4194304 '"field":[0,0,1e-6]' &
SIM_WARM=false SIM_TIMES=true SIM_GPU=2 ./sim.sh bank4_nowarm $D/bank4.root 262144 4194304 &
wait
