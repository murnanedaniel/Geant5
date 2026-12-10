#!/usr/bin/env bash
# the 8 gate runs on 4 GPU nodes; controller of the allocation
cd /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5
salloc -A m4958_g -C gpu -q interactive -N 4 --gpus-per-node 4 -t 02:00:00 -J g5-gpu-split bash -c '
 D=runs/gate/split_$SLURM_JOB_ID; mkdir -p $D; echo "job $SLURM_JOB_ID $(date)"; i=0; for n in $(scontrol show hostnames); do r=$((1000+4*i)); i=$((i+1))
 srun -w $n -N1 -n1 -c 128 --gpus-per-node 4 --cpu-bind=none --overlap ./split_node.sh $r $((r+2)) > $D/node_$r.log 2>&1 & done; wait; echo "end $(date)"'
