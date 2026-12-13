#!/bin/bash
# Record only beginnings of EM showers while leaving all CPU transport enabled.
set -eo pipefail
A=$(realpath ..)
O=$A/p3-golden-$SLURM_JOB_ID
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
input=/pscratch/sd/d/danieltm/geant5_gate/ref/input
N=$PWD/bench/gpu/native
mkdir -p "$O"/{lib,src,tmp} /tmp/g5install
source bench/jobs/env_perlmutter.sh
unset G5_PLUGIN_PATH G5_PRELOAD G5_G4_PREFIX G5_DD4HEP_PREFIX G5_RUN_ENV G5_STEERING_ARGS G5_RUN_ARGS
export G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS="$A:$T:$input"
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
echo "$G5_GIT_COMMIT" > "$O/version"
for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
if [[ -n ${1:-} ]]; then
  cp "$A/p3-golden-$1"/lib/* "$O/lib/"
else
  ref=$(cat "$T/plugins3/profile/commit.txt")
  test "$ref" = 0386e724d918bc1d826ca4a6bd7339aef66ec5f1
  git archive "$ref" bench/plugin | tar xf - -C "$O/src" --strip-components=2
  python3 -B "$N/select_roots.py" "$O/src"
  build=$(mktemp -d /tmp/g5roots.XXXXXXX)
  inimage cmake -G Ninja -S "$O/src" -B "$build" -DCMAKE_BUILD_TYPE=Release > "$O/build.log" 2>&1
  inimage cmake --build "$build" -j 18 >> "$O/build.log" 2>&1
  cp "$build"/libGeant5Bench* "$O/lib/"
fi
TMPDIR=$O/tmp g++ -std=c++17 -ffp-contract=off -O3 "$N/merge_roots.cpp" -o "$O/merge"
export G5_G4_PREFIX=/tmp/g5install/bo-pgo3-g4 G5_DD4HEP_PREFIX=/tmp/g5install/bo-pgo3-dd4hepmt
tbb=/spack/opt/spack/linux-x86_64/intel-tbb-2022.0.0-fpdkl46bwtbjeid2hcyxy6w67fwbo6az/lib/libtbbmalloc_proxy.so.2
export G5_PRELOAD="$(ls "$G5_G4_PREFIX"/lib/libG4*.so | paste -sd:):$tbb"
export G5_PLUGIN_PATH=$O/lib
capture() {
  local name=$1 path=$2 count=$3 threads=$4 seed=$5
  local root=$O/$name
  mkdir -p "$root/tracks"
  inimage python3 bench/bench.py throughput --result "$root/production.json" --out-dir "$root/production" \
    --procs 1 --threads "$threads" --events-per-proc "$count" --same-events --first-event 0 --seed "$seed" --pin none \
    --input "$path" --keep-output --slab-walk both --steering-arg=--electron-manager --steering-arg=lean \
    --steering-arg=--zero-field --steering-arg=on --late-limit 25.5 --readout-window 25 \
    --steering-arg=--late-finish --steering-arg=hit --steering-arg=--constant-field --steering-arg=on \
    --steering-arg=--ui --steering-arg=/run/eventModulo~1 \
    --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3 \
    --steering-arg=--step-record --steering-arg="$root/tracks/" --label production > "$root/log" 2>&1
  local log="$root/production/w000/log.txt"
  grep -m1 "G5_STEP_RECORD " "$log"
  grep -qF "G5_LIBS geant4=$G5_G4_PREFIX/lib" "$log"
  grep -qF 'G5_DDSIM_DONE rc=0' "$log"
  grep -qF 'deep_MeV=0.3,0.3,0.3,0.3 factor=1 on=1' "$log"
}
capture control "$G5_INPUT" 16 16 3001
"$O/merge" "$O/initial.bin" 16 "$O/control/tracks" > "$O/control.csv"
cmp "$A/p3-golden-63107126/initial.bin" "$O/initial.bin"
inimage python3 bench/gate/bitwise.py compare "$A/cpu-63085096/pinned/w000/edm4hep.root" "$O/control/production/w000/edm4hep.root" --json "$O/identical.json"
per=${2:-128}
[[ $per == 128 || $per == 256 || $per == 1280 ]] || exit 2
if [[ $per == 1280 ]]; then
  test "$1" = 63119700
  cp "$G5_FROZEN/quota.txt" "$O/quota.txt"
  awk '$1=="m4958" && $3-$2>300 && $6-$5>=20000 {ok=1} END {exit !ok}' "$O/quota.txt"
  test "$(df -B1 --output=avail "$O" |tail -1)" -gt 300000000000
  test "$(df --output=iavail "$O" |tail -1)" -gt 20000
  echo "4f419bd9eda0ee3746843832b5107a500890cd09ee09b4f959a006ba94f522dd  $A/p3-golden-63119700/extended.bin" | sha256sum -c -
fi
if [[ $per == 256 || $per == 1280 ]]; then
  echo "932595d65728d6fd901dd2374d78a1bd540ef7f09681e7efb80755ebc5ede429  $O/lib/libGeant5Bench.so" |sha256sum -c -
fi
pids=()
for run in 1032 1034 1036 1038; do
  capture "$run" "$input/$run.hepmc" "$per" 42 "$run" &
  pids+=($!)
done
rc=0
for id in "${pids[@]}"; do wait "$id" || rc=1; done
((rc==0)) || exit 1
cd "$O"
"$O/merge" roots.bin "$per" {1032,1034,1036,1038}/tracks > events.csv
python3 - "$A" "$per" <<'PY'
import csv,json,re,sys
from pathlib import Path
per=int(sys.argv[2])
records=list(csv.reader(open('events.csv')))
assert [int(r[0]) for r in records]==list(range(4*per))
for i,r in enumerate((1032,1034,1036,1038)):
    d=Path(str(r))
    producer=json.loads((d/'production.json').read_text())
    control=json.loads((Path(sys.argv[1])/f'pool-63109497/run_{r}/production.json').read_text())
    assert producer['pool']['all_ok'] and producer['input']['sha256']==control['input']['sha256']
    assert producer['layout']['seed']==r and producer['layout']['first_event']==0
    a,b=re.findall(r'roots_born=(\d+) roots_entered=(\d+)',(d/'production/w000/log.txt').read_text())[0]
    assert int(a)+int(b)==sum(int(x[1]) for x in records[i*per:(i+1)*per])
    print(r,a,b)
PY
if [[ $per == 1280 ]]; then
  python3 -B "$N/full_bank.py" "$A/p3-golden-63119700/extended.bin" roots.bin
  sha256sum initial.bin roots.bin events.csv extended.bin mapping.csv > hashes.sha256
  sha256sum */production/w000/{edm4hep.root,log.txt} */tracks/tracks_* > large.sha256
  sha256sum large.sha256
elif [[ $per == 256 ]]; then
  python3 -B "$N/extend_bank.py" "$A/p3-golden-63113690/roots.bin" roots.bin
  sha256sum initial.bin roots.bin events.csv extended.bin mapping.csv > hashes.sha256
else
  sha256sum initial.bin roots.bin events.csv > hashes.sha256
fi
cat hashes.sha256
