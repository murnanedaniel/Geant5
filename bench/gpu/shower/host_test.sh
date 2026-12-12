#!/bin/bash
set -euo pipefail
A=$(realpath ..)
H=$(realpath ../../../wp4/src/g4hepem/G4HepEm)
O=$A/host-$SLURM_JOB_ID-${1:?tag}
D=$PWD/bench/gpu/shower
mkdir -p "$O/tmp"
(
 cd "$O"
 export TMPDIR=$O/tmp
 flags=(-std=c++17 -O3 -fPIC -fvisibility=hidden -DG4VERSION_NUM=1132 -I"$H/G4HepEmData/include"
        -I"$H/G4HepEmRun/include" -I"$H/G4HepEmDataJsonIO/include")
 pids=()
 for src in "$H"/{G4HepEmData,G4HepEmDataJsonIO}/src/*.cc "$D/check_host.cpp"; do
   g++ "${flags[@]}" -c "$src" > "$(basename "$src").log" 2>&1 &
   pids+=($!)
 done
 for pid in "${pids[@]}"; do wait "$pid"; done
 g++ -shared -Wl,-Bsymbolic ./*.o -o host.so
)
export G5_HOST_LIBRARY=$O/host.so
bash "$D/pool.sh" check "$2" "$1"
