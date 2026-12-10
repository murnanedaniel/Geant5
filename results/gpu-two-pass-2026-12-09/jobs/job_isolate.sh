#!/usr/bin/env bash
#SBATCH -A m4958
#SBATCH -C cpu
#SBATCH -q debug
#SBATCH -N 3
#SBATCH -t 00:30:00
#SBATCH -J g5-wp5-isolate
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/runs/isolate_%j.out
# truth: stock Geant4, 25 ns window, only the particles born in the calorimeters taken out of the truth record (as in the split). Against the stock summaries: what the split truth does to the matching.
# nuc <run>: first pass, then the Geant4 second pass without photonuclear and electronuclear processes. Against the summaries of split_62947462/g4: what Celeritas leaves out.
cd /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5; D=runs/gate/isolate_$SLURM_JOB_ID; mkdir -p $D; set -- $(scontrol show hostnames)
srun -w $1 -N1 -n1 -c 256 --cpu-bind=none --overlap ./isolate_node.sh truth 1000 1002 > $D/truth.log 2>&1 &
srun -w $2 -N1 -n1 -c 256 --cpu-bind=none --overlap ./isolate_node.sh nuc 1000 > $D/nuc_1000.log 2>&1 &
srun -w $3 -N1 -n1 -c 256 --cpu-bind=none --overlap ./isolate_node.sh nuc 1002 > $D/nuc_1002.log 2>&1 &
wait; tail -n 4 $D/*.log
