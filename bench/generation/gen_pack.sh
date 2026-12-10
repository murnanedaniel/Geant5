#!/usr/bin/env bash
# Many independent generation runs side by side on one node, inside the pinned image.
#
#   gen_pack.sh <process tarball> <node-local dir> <out dir> <slots> <cores per run> <events per run>
#               <first seed> <launch window s> [nevt_job] [shower_jobs] [max runs]
#
# The process is unpacked once to node-local storage; every run copies that directory (the
# process is compiled once, never per run). Each of <slots> slots starts runs one after the
# other, each with its own seed and its own work directory, until <launch window s> seconds
# after the start of this script; a run that starts inside the window is always finished.
# Seeds: <first seed> + run index. Plans space first seeds by 1,000,000, so layouts never share a seed
# (the earlier stride of 100000 made 16 seeds recur across two layouts of job 62883241).
# Run index k goes to slot k mod <slots>.
set -uo pipefail
tarball="${1:?process tarball}"
local="${2:?node-local dir}"
out="${3:?out dir}"
slots="${4:?slots}"
cores="${5:?cores per run}"
events="${6:?events per run}"
seed0="${7:?first seed}"
window="${8:?launch window in seconds}"
nevt_job="${9:--1}"
shower_jobs="${10:-1}"
max_runs="${11:-100000}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
t0=$(date +%s)

mkdir -p "$local/template" "$out"
tar --no-same-owner -xzf "$tarball" -C "$local/template"
tpl="$(dirname "$(dirname "$(ls "$local"/template/*/bin/generate_events | head -1)")")"
# The PDF set of the shower (gen_node.sh has checked the file). It is installed before any run starts.
source "$here/pdfset.env"
# An image that already has the set must hold the same files.
dirs=(/spack/opt/spack/linux-x86_64/lhapdf-*/share/LHAPDF); pdfdir="${dirs[0]}"
[ "${#dirs[@]}" = 1 ] && [ -d "$pdfdir" ] || { echo "not one LHAPDF data directory: ${dirs[*]}" >&2; exit 3; }
tar --no-same-owner -xzf "$local/pdfset.tar.gz" -C "$local" || { echo "PDF set not unpacked" >&2; exit 3; }
[ -d "$pdfdir/$G5_PDFSET_NAME" ] || cp -r "$local/$G5_PDFSET_NAME" "$pdfdir/"
diff -r "$local/$G5_PDFSET_NAME" "$pdfdir/$G5_PDFSET_NAME" || { echo "PDF set in $pdfdir is not the one of the checked file" >&2; exit 3; }
rm -rf "$local/$G5_PDFSET_NAME"
echo "PDF set $G5_PDFSET_NAME in $pdfdir, $(ls "$pdfdir/$G5_PDFSET_NAME" | wc -l) files"
echo "{\"t_pack_start\": $t0, \"t_template_ready\": $(date +%s.%N)}" > "$out/pack.json"

slot() {
    local s=$1 k=$1
    while [ $(( $(date +%s) - t0 )) -lt "$window" ] && [ "$k" -lt "$max_runs" ]; do
        bash "$here/gen_run.sh" "$tpl" "$local/run_$k" "$out/run_$k" "$events" $((seed0 + k)) \
            "$cores" "$nevt_job" "$shower_jobs" \
            || { echo "run $k failed, see $out/run_$k/failed; slot $s starts no other run" >&2; touch "$local/failed"; return; }
        k=$((k + slots))
    done
}
for ((s = 0; s < slots; s++)); do
    slot "$s" &
    sleep 2
done
wait
rm -rf "$local/template"
[ ! -e "$local/failed" ] || exit 4
