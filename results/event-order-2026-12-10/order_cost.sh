#!/usr/bin/env bash
# CPU and wall time of the window program on one stored Geant4 file of 1,280 events, read from and written to /tmp:
# window only, window with --event-order, --event-order alone. Three rounds, the order of the modes rotates.
#SBATCH -J g5-wp9-ocost
#SBATCH -o ocost-%j.out
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp9; source $W/env_wgate.sh; unset G5_PLUGIN_PATH G5_STEERING_ARGS
t=/tmp/g5ocost_$SLURM_JOB_ID; mkdir -p $t; cp $G5_WINDOW_REF_G4/run_1024/edm4hep.root $t/in.root || exit 1
export G5_G4DATA=$G5_LAB/wp0/cache/g4data G5_MOUNTS=$G5_LAB:$t
$W/timing/stack/run_in_image.sh bash -c '
b=$0/cache/window_order/bin/readout_window; t=$1; cat $t/in.root > /dev/null; TIMEFORMAT="%R %U %S"
for k in 0 1 2; do for j in 0 1 2; do m=$(( (j + k) % 3 ))
  case $m in 0) o="--window 25";; 1) o="--window 25 --event-order";; 2) o="--no-window --event-order";; esac
  s=$( { time $b $t/in.root $t/out.root $o > $t/log 2>&1 || echo FAILED; } 2>&1 ); echo "round $k [$o] wall user sys: $s"; done; done' $W $t 2>&1 | grep -E "round|FAILED"
ls -la $t; rm -rf /tmp/g5ocost_$SLURM_JOB_ID
