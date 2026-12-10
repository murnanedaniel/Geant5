#!/usr/bin/env bash
# gate_first.sh <out> <events> <threads> <run>... : first pass for gate runs, all at once. Full build with the per-event seeding patch of DD4hep,
# seed = run number and the input of the reference, so every event has the vertex of the same event of the reference.
out=$1 ev=$2 th=$3; shift 3
source /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp5/env_wp5.sh; unset G5_RUN_ARGS G5_CELER
export G5_REPO_DIR=$W/wp5/Geant5_run G5_PLUGIN_PATH=$W/wp5/cache/plugin_ce G5_EXTRA_MOUNTS=$PSCRATCH/geant5_gate PYTHONDONTWRITEBYTECODE=1
source $G5_REPO_DIR/bench/jobs/node_setup.sh
I=/tmp/g5install_mt; mkdir -p $I; for t in pgo-tls-name-89643cfb8210 pgo-tls-name-89643cfb8210-mt; do [ -f $I/.$t ] || { tar -xf $W/wp6/cache/builds/$t.tar -C $I && touch $I/.$t; } || exit 1; done
export G5_G4_PREFIX=$I/bo-pgo-tls-name-g4 G5_DD4HEP_PREFIX=$I/bo-pgo-tls-name-dd4hepmt
export G5_PRELOAD="$(ls $G5_G4_PREFIX/lib/libG4*.so | paste -sd:):/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2"
pids=(); i=0; n=$(nproc); per=$((th))
for r in "$@"; do d=$out/run_$r/w000; mkdir -p $d
  ( cd $d; inimage python3 $G5_REPO_DIR/stack/ddsim_golden.py --input $PSCRATCH/geant5_gate/ref/input/$r.hepmc --output $d/edm4hep.root --events $ev --threads $th --seed $r \
      --late-limit=25.5 --em-stop=calo --em-bank --em-retarded-time=25.5 --bench-json $d/bench.json > $d/log.txt 2>&1; rc=$?
    [ $rc = 0 ] && python3 $G5_REPO_DIR/bench/gpu/sort_bank.py $out/run_$r $out/run_$r/bank $ev 1 > $out/run_$r/sort.txt 2>&1; rs=$?
    [ $rc = 0 ] && [ $rs = 0 ] && rm -f $d/bank_*.bin; echo "run $r ddsim rc=$rc sort rc=$rs"; exit $((rc + rs)) ) & pids+=($!); done
bad=0; for p in "${pids[@]}"; do wait $p || bad=$((bad+1)); done; exit $bad
