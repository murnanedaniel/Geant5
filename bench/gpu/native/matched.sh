#!/bin/bash
# Run sequentially on the same node with the production per-event seeder.
set -euo pipefail
T=/pscratch/sd/d/danieltm/geant5_wp2/retrain
mkdir -p /tmp/g5install
for t in pgo3 pgo3-mt; do tar xf "$T/build3/$t.tar" -C /tmp/g5install; done
rc=0
run_bank_case() {
  local label=$1 mode=$2 threads=$3 build=$4
  G5_BANK_CASE=$label bash bench/gpu/native/paired.sh 63103922 "$build" "$mode" "$threads" 73001 43101 || rc=1
}
run_bank_case serial native 1 63104853
run_bank_case parallel native 4 63104853
run_bank_case reuse native 4 63105681
run_bank_case celer external 4 63104853
exit "$rc"
