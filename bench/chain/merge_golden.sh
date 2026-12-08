#!/usr/bin/env bash
# Join worker w of the four golden quarters (bench/jobs/chain_golden.sh) into run w:
#   <golden dir>/runs/<w>/edm4hep.root = q0/w0ww + q1/w0ww + q2/w0ww + q3/w0ww (podio-merge-files, pinned image)
# Event numbers are the input positions (0 to 1,023), so they are unique inside a run.
#   bench/chain/merge_golden.sh <golden dir>
set -uo pipefail
g="${1:?golden dir}"
source "$(dirname "${BASH_SOURCE[0]}")/../jobs/node_setup.sh"
pids=()
for w in $(seq 0 15); do
    t=$(printf "w%03d" "$w"); mkdir -p "$g/runs/$w"
    inimage podio-merge-files --output-file "$g/runs/$w/edm4hep.root" \
        "$g/q0/g4/$t/edm4hep.root" "$g/q1/g4/$t/edm4hep.root" "$g/q2/g4/$t/edm4hep.root" "$g/q3/g4/$t/edm4hep.root" \
        > "$g/runs/$w/merge.log" 2>&1 &
    pids+=($!)
done
rc=0; for p in "${pids[@]}"; do wait "$p" || rc=1; done
exit $rc
