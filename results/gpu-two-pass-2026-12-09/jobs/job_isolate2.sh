#!/usr/bin/env bash
#SBATCH -A m4958
#SBATCH -C cpu
#SBATCH -q debug
#SBATCH -N 5
#SBATCH -t 00:30:00
#SBATCH -J g5-wp5-isolate2
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/isolate_%j.out
# Rest of 62949847. truthall: as truth, and the calorimeter-born particles with tracker hits are taken out too; their hits go to the ancestor, as in the split.
# nuc: the Geant4 second pass without photonuclear and electronuclear processes, the first 640 events of 4 runs, because 1,280 did not fit into 30 minutes.
cd /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; D=runs/gate/isolate_$SLURM_JOB_ID; mkdir -p $D; set -- $(scontrol show hostnames)
srun -w $1 -N1 -n1 -c 256 --cpu-bind=none --overlap ./isolate_node.sh truthall 1000 1002 > $D/truthall.log 2>&1 & shift
for r in 1000 1002 1004 1006; do ISO_EV=640 srun -w $1 -N1 -n1 -c 256 --cpu-bind=none --overlap ./isolate_node.sh nuc $r > $D/nuc_$r.log 2>&1 & shift; done
wait; tail -n 3 $D/*.log
