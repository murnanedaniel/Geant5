#!/bin/bash
#SBATCH -J g5-balance-build
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:15:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-balance-%j.out
set -eo pipefail
ulimit -c 0
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
O=$A/p3-balance-$SLURM_JOB_ID
N=$PWD/bench/gpu/native
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
src=/pscratch/sd/d/danieltm/geant5_gate/ref/input
mkdir "$O"
mkdir "$O/lib"
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD G5_STEERING_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX G5_RUN_ARGS G5_CALO_TRUTH
export G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS="$src:$T"
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
echo "$G5_GIT_COMMIT" > "$O/version"
build=$(mktemp -d /tmp/g5balance.XXXXXXXX)
inimage cmake -G Ninja -S "$N/balance" -B "$build" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_FLAGS="-march=x86-64 -mtune=generic -ffp-contract=off" > "$O/build.log" 2>&1
inimage cmake --build "$build" -j 4 >> "$O/build.log" 2>&1
cp "$build"/libG5Balance* "$O/lib/"
test -s "$O/lib/libG5Balance.so"
sha256sum "$O/lib"/* > "$O/plugin.sha256"
mkdir -p /tmp/g5install
for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
export G5_G4_PREFIX=/tmp/g5install/bo-pgo3-g4 G5_DD4HEP_PREFIX=/tmp/g5install/bo-pgo3-dd4hepmt
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
export G5_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so |paste -sd:):$tbb"
for policy in original identity energy; do
  (
    mkdir "$O/$policy"
    cd "$O/$policy"
    driver=("$G5_REPO_DIR/stack/ddsim_golden.py")
    export G5_PLUGIN_PATH="$T/plugins3/profile"
    if [[ $policy != original ]]; then
      driver=("$N/balance_driver.py" "${driver[@]}" "$policy")
      export G5_PLUGIN_PATH="$O/lib:$G5_PLUGIN_PATH"
    fi
    inimage python3 "${driver[@]}" --input "$src/1032.hepmc" --output "$PWD/edm4hep.root" \
      --bench-json "$PWD/bench.json" --events 16 --threads 8 --seed 1032 --ui /run/eventModulo~1 \
      --late-limit 25.5 --late-finish hit --readout-window 25 --electron-manager lean --slab-walk both \
      --zero-field on --constant-field on --em-settings deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3
  ) > "$O/$policy.log" 2>&1
done
inimage python3 -B "$N/balance_check.py" pilot "$O" "$src/1032.hepmc" > "$O/pilot.json"
sha256sum "$O/pilot.json" "$O/plugin.sha256" > "$O/release.sha256"
