#!/bin/bash
#SBATCH -J g5-p3-drawcheck
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:30:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-drawcheck-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
root=$A/p3-coupled-$1
R=$A/p3-draws-${3:-63117932}
ref=$A/p3-whole-$2
O=$A/p3-drawcheck-$SLURM_JOB_ID
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_RUN_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS="$A" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
cmp <(head -1 "$root/inputs") <(head -1 "$ref/common.sha256")
sha256sum -c "$root/inputs"
grep -Fqx "$(sha256sum "$R/table.sha256")" "$root/inputs"
if [[ -e $root/checked.sha256 ]]; then
  (cd "$R/uniforms" && printf '%s\0' *.bin | xargs -0 -n1 -P8 sha256sum | sort -k2) > "$O/checked.sha256"
  cmp "$O/checked.sha256" "$root/checked.sha256"
  sed "s@  @  $R/uniforms/@" "$O/checked.sha256" | cmp - "$R/table.sha256"
else
  sha256sum -c --quiet "$R/table.sha256"
fi
pids=()
modes=(ordinary independent parents consume)
if [[ -e $root/link ]]; then
  test "$R" = "$A/p3-draws-63122001"
  modes=(ordinary independent placebo consume)
fi
for arm in "${modes[@]}"; do
  inimage python3 -B bench/window/production_check.py "$root/$arm/w000" --json "$O/$arm.json" > "$O/$arm.log" 2>&1 &
  pids+=($!)
done
(cd "$A" && printf '%s\0' "p3-coupled-$1"/*/w000/{edm4hep.root,contributions-*.bin,log.txt} |
 xargs -0 -n1 -P8 sha256sum |sort -k2 > "$O/large.sha256") &
pids+=($!)
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
((rc==0)) || exit 1
sha256sum "$O/large.sha256"
inimage python3 -B bench/gpu/native/coupled_check.py "$R" "$root" "$ref" "$O"
inimage python3 -B bench/gpu/native/hit_sources.py "$R" "$root" "$O"
