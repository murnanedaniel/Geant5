#!/usr/bin/env bash
# A process tarball for one folding setting: the built process with the second grid step and the cards of gen_fold_grids.sh laid over it.
#   gen_fold_process.sh <built process tgz> <grids_<arm>.tgz> <out tgz>
set -euo pipefail
proc="${1:?}"; grids="${2:?}"; out="${3:?}"
w="$(mktemp -d "$(dirname "$out")/fold_XXXXXX")"; trap 'rm -rf "$w"' EXIT
tar --no-same-owner -xzf "$proc" -C "$w"
rm -f "$w"/madgraph_process/SubProcesses/P*/GF*/{mint_grids,grid.MC_integer,res_0*,res_1*,results.dat} "$w"/madgraph_process/SubProcesses/{job_status.pkl,res_1.txt}
tar --no-same-owner -xzf "$grids" -C "$w"
cd "$w/madgraph_process"
n=0; for p in SubProcesses/P*/; do [ -s "$p/channels.txt" ] || { echo "$p: no channel list"; exit 1; }; for c in $(head -1 "$p/channels.txt"); do
    # the last MAX line is the bound of the virtual part
    awk '$1 == "MAX" && NF == 2 {v = $2} END {exit !(v > 0 && v < 1e30)}' "$p/GF$c/mint_grids" || { echo "$p GF$c: no positive bound for the virtual part"; exit 1; }
    n=$((n + 1)); [ -s "$p/GF$c/mint_grids" ] && [ -s "$p/GF$c/grid.MC_integer" ] && [ -s "$p/GF$c/res_1.dat" ] || { echo "$p GF$c: no finished grids"; exit 1; }
done; done
[ "$n" -gt 0 ] && [ "$n" = "$(ls -d SubProcesses/P*/GF*/ | wc -l)" ] || { echo "$n channels in the lists, other number of directories"; exit 1; }
[ -s SubProcesses/job_status.pkl ] || { echo "no job status"; exit 1; }
echo "$n channels with grids; $(grep -E '= (folding|req_acc) ' Cards/run_card.dat | tr -s ' ' | tr '\n' ';')"
cd "$w" && tar -czf "$out.part" madgraph_process && mv "$out.part" "$out"
