#!/usr/bin/env bash
# In the image: order_same.sh <geant4 file> <work dir> <result dir>
# 1. Sorting changes no event: content fingerprints of the file and of the sorted file, matched by event number.
# 2. Sorting and cutting in one pass equals sorting first and cutting after that.
W=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp9; new=$W/cache/window_order/bin/readout_window; b=$W/order/bench/gate/bitwise.py
g=$1 t=$2 res=$3; mkdir -p "$t"
$new "$g" "$t/sorted.root" --no-window --event-order --stats "$res/same_sort.json" || exit 1
$new "$g" "$t/one.root" --window 25 --event-order || exit 1
$new "$t/sorted.root" "$t/two.root" --window 25 || exit 1
python3 $b fingerprint "$g" -o "$t/orig.json" &
for x in sorted one two; do python3 $b fingerprint "$t/$x.root" -o "$t/$x.json" & done; wait
python3 $b compare "$t/orig.json" "$t/sorted.json" --json "$res/same_events.json" | tail -1
python3 $b compare "$t/one.json" "$t/two.json" --json "$res/one_pass.json" | tail -1
