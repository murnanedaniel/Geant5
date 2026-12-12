#!/bin/bash
# arm_tt.sh <repo> <out dir> <em-settings>: two golden ttbar events with --em-stop calo --em-bank --profile-steps; exits with the
# status of the simulation
R=$1; O=$2; EMS=$3; mkdir -p $O
cd $R; source bench/jobs/env_perlmutter.sh
export G5_G4DATA=$G5_G4DATA_SRC G5_MOUNTS="/pscratch/sd/d/danieltm/geant5_wp5:/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work" G5_PLUGIN_PATH=/pscratch/sd/d/danieltm/geant5_wp5/emstop/plugin
cd $O && timeout 900 nice $R/stack/run_in_image.sh python3 $R/stack/ddsim_golden.py --input $G5_INPUT --events 2 --threads 1 --seed 5 \
  --output $O/edm4hep.root --bench-json $O/bench.json --profile-steps --em-stop calo --em-bank --em-settings "$EMS" > $O/log.txt 2>&1
rc=$?
echo "rc=$rc"; grep -h "G5_EM_BANK\|G5_EM_SETTINGS region" $O/log.txt | cut -c1-250
exit $rc
