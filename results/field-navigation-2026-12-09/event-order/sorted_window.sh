#!/usr/bin/env bash
# The gate's window program behind a pre-sort: events in event-number order (new program, no cut), then the unchanged
# program of the running gate. Same arguments as readout_window: <in> <out> --window NS --stats FILE
L=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/wp9/cache; in=$1 out=$2; shift 2; t=$out.sorted.root
$L/window_order/bin/readout_window "$in" "$t" --no-window --event-order --stats "$out.order.json" || exit 1
$L/window/readout_window "$t" "$out" "$@"; rc=$?
rm -f "$t"; exit $rc
