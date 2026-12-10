#!/usr/bin/env bash
#SBATCH -A m4958 -C cpu -q debug -N 6 -t 00:30:00 --exclusive -J g5-wp10-ex256
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp10/runs/walk/slurm-ex256-%j.out
# 256 golden events, walk against the same build without it, one role per node (bench/jobs/buildopt_role.sh).
source /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp10/env_walk.sh
export G5_PLUGIN_PATH=$W/wp10/install/exact2 G5_SCRATCH=/tmp/g5wp10scr G5_KEEP_GATE_OUTPUT=1 G5_UNORDERED=1 G5_MT_THREADS=16   # outputs node-local, they end with the job
p=pgo-tlsp-name-tbbmalloc
export G5_ROLES="build:image,image-walk build:image-w25,image-w25-walk G5_GATE=0;G5_MT_GATE=1|build:combined-w25,combined-w25-walk G5_MT_GATE=1|build:$p,$p-walk G5_MT_GATE=1|build:$p-w25,$p-w25-walkg,$p-w25-walk G5_GATE=0;G5_TIMED_LAYOUT=16x16;G5_TIMED_POOLS=$p-w25,$p-w25-walk,$p-w25-walk,$p-w25|build:$p-w25,$p-w25-walk"
cd $G5_REPO_DIR; sha256sum $G5_PLUGIN_PATH/*.so; bash bench/jobs/exact_job.sh
cat $G5_RESULTS/$SLURM_JOB_ID/build-*/{gate,mt_gate}_summary.txt
