#!/bin/bash
# arm.sh <repo> <out dir>: one 20 GeV e- event and one photon event with --em-stop calo --em-bank and the deep_* settings
R=$1; O=$2; mkdir -p $O
cd $R; source bench/jobs/env_perlmutter.sh
export G5_G4DATA=$G5_G4DATA_SRC G5_MOUNTS="/pscratch/sd/d/danieltm/geant5_wp5:/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work" G5_PLUGIN_PATH=/pscratch/sd/d/danieltm/geant5_wp5/emstop/plugin
cd $O && timeout 900 nice $R/stack/run_in_image.sh python3 $R/stack/ddsim_golden.py --gun e- --gun-energy 20 --gun-eta 0.2 0.4 --events 3 --threads 1 --seed 5 \
  --output $O/edm4hep.root --bench-json $O/bench.json --profile-steps --em-stop calo --em-bank \
  --em-settings deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3 > $O/log.txt 2>&1
echo "rc=$?"; grep -h "G5_EM_BANK\|G5_EM_SETTINGS region" $O/log.txt | cut -c1-250
