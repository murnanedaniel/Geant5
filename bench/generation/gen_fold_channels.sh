#!/usr/bin/env bash
# Event generation of single channels with the grids of several folding settings, all side by side: CPU per event, signs of the weights.
#
#   gen_fold_channels.sh <work dir> <process tarball> <result file> <events per job> <first repeat> "<arm>=<grids.tgz> ..." <P dir>/GF<channel> ...
#
# Run inside the image. Every job is the step 2 of one channel on one thread, from the grids of its arm. Output: one line per job.
set -uo pipefail
w="${1:?}"; proc="${2:?}"; out="${3:?}"; nev="${4:?}"; rep="${5:?}"; arms="${6:?}"; shift 6
mkdir -p "$w" && cd "$w" || exit 2
export HOME="$w"
[ -d madgraph_process ] || tar --no-same-owner -xzf "$proc" || exit 1
for a in $arms; do mkdir -p "arm_${a%%=*}" && tar --no-same-owner -xzf "${a#*=}" -C "arm_${a%%=*}" || exit 1; done
for p in $(printf '%s\n' "$@" | sed 's#/.*##' | sort -u); do
    ( cd madgraph_process/SubProcesses/$p && echo "r=81000003" > randinit && tr -d '\r' < ajob1 > ajob_t && { [ -d MadLoop5_resources ] || tar -xzf MadLoop5_resources.tar.gz; } )
done
one() {  # arm P channel
    local g="$w/arm_$1/madgraph_process/SubProcesses/$2/GF$3" d f k="${4}"
    cd "$w/madgraph_process/SubProcesses/$2" || return 1
    [ -s "$g/res_1.dat" ] || { echo "$1 $2 $3 no grid"; return 1; }
    d="GF${3}_$k"; rm -rf "$d"; mkdir "$d"
    for f in grid.MC_integer mint_grids res_1; do ln -s "$g/$f" "$d/"; done
    sed "s/^1          ! MINT/2          ! MINT/" "$g/input_app.txt" > "$d/input_app.txt"
    echo "$nev" > "$d/nevts"
    bash ajob_t "$3" F "$k" 2 > /dev/null 2>&1; local rc=$?
    cd "$d" && python3 - "$1" "$2" "$3" "$rc" "$g/res_1.dat" <<'PY'
import re, sys
a, p, c, rc, res = sys.argv[1:]
t = open("log.txt", errors="replace").read(); T = {k: float(v) for k, v in re.findall(r"Time spent in (\w+)\s*:?\s*([\d.Ee+-]+)", t)}
w = [float(x) for x in re.findall(r"<event[^>]*>\s*\d+\s+\d+\s+(\S+)", open("events.lhe").read())]; r = open(res).read().split()
print(a, p, c, "rc=" + rc, "events=%d" % len(w), "negative=%d" % sum(x < 0 for x in w), "cpu=%.1f" % T["Total"], "virt=%.1f" % T["Virtuals"], "real=%.1f" % T["Reals_evaluation"], "abs=" + r[0], "xs=" + r[2], flush=True)
PY
}
n=0
for c in "$@"; do for a in $arms; do n=$((n + 1)); one "${a%%=*}" "${c%%/*}" "${c#*/GF}" "$((rep * 1000 + n))" & done; done >> "$out"
wait
echo "# jobs ended" >> "$out"
