#!/bin/bash
#SBATCH -J g5-p3-wholecheck
#SBATCH -N 1
#SBATCH -C cpu
#SBATCH -A m4958
#SBATCH -q regular
#SBATCH -t 00:30:00
#SBATCH --deadline=2026-12-16T05:50:00
#SBATCH -o /global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/p3-wholecheck-%j.out
set -eo pipefail
umask 007
A=/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra
cd "$A/native"
root="$A/p3-whole-$1"
O=$A/p3-wholecheck-$SLURM_JOB_ID${G5_CHECK_LABEL:+-$G5_CHECK_LABEL}
mkdir "$O"
source bench/jobs/env_perlmutter.sh
unset G5_PRELOAD G5_PLUGIN_PATH G5_RUN_ARGS G5_RUN_ENV G5_G4_PREFIX G5_DD4HEP_PREFIX
export G5_SCRATCH=$O G5_NO_G4DATA=1 G5_EXTRA_MOUNTS="$A" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
cmp "$root/common.sha256" "$A/p3-whole-$2/common.sha256"
extra=()
if [[ -n ${3:-} ]]; then
  original=$A/p3-whole-$3
  extra=("$original")
  cmp "$root/common.sha256" "$original/common.sha256"
  if [[ -f "$root/forest" ]]; then
    sha256sum -c --quiet "$root/device.sha256"
    sha256sum -c --quiet "$root/early.sha256"
    sha256sum -c --quiet "$original/device.sha256"
    python3 -B bench/gpu/native/forest_check.py "$original" "$root" > "$O/forest.json"
  elif [[ -f "$root/setup" ]]; then
    read -r mode writers < "$root/setup"
    if [[ $mode != default ]]; then
      sha256sum -c "$original/device.sha256"
      sha256sum -c "$root/device.sha256"
      if [[ $(cat "$root/policy") == receipts ]]; then
        test "$mode $writers" = 'shared 0'
        python3 -B - "$original" "$root" <<'PYTHON' > "$O/setup.json"
import json, sys
from pathlib import Path
sys.path.insert(0,'bench/gpu/native')
from setup_check import inspect
from stageout_check import read
control, trial=map(Path,sys.argv[1:])
work, data=inspect(trial,'shared',0)
assert work == [read(control,i)[:3] for i in range(4)]
print(json.dumps(data,indent=2))
PYTHON
      elif [[ $mode == ordinary && $writers == 0 ]]; then
        python3 -B - "$original" "$root" <<'PYTHON' > "$O/setup.json"
from pathlib import Path
import json, sys
sys.path.insert(0,'bench/gpu/native')
from setup_check import inspect
from stageout_check import read
control, trial = map(Path,sys.argv[1:])
signatures, data = inspect(trial,'ordinary',0)
assert signatures == [read(control,i)[:3] for i in range(4)]
print(json.dumps(data, indent=2))
PYTHON
      else
        python3 -B bench/gpu/native/setup_check.py "$original" "$root" "$mode" "$writers" > "$O/setup.json"
      fi
    fi
  fi
  if [[ -f "$root/policy" && $(cat "$root/policy") == pools ]]; then
    sha256sum -c --quiet "$root/device.sha256"
    sha256sum -c --quiet "$original/device.sha256"
    sha256sum -c --quiet "$root/early.sha256"
    python3 -B bench/gpu/native/graph_widths.py "$original" "$root" > "$O/pools.json"
    cmp "$root/pools.json" "$O/pools.json"
  elif [[ -f "$root/policy" && $(cat "$root/policy") =~ ^(pgo|receipts)$ ]]; then
    sha256sum -c "$root/device.sha256"
    sha256sum -c "$original/device.sha256"
  elif [[ ! -f "$root/forest" && -f "$root/policy" && $(cat "$root/policy") != fixed ]]; then
    sha256sum -c "$root/device.sha256"
    sha256sum -c "$original/device.sha256"
    case "$(cat "$root/policy")" in
      direct) args=(0 64) ;;
      recover) args=(8192 64) ;;
      sooner) args=(8192 16) ;;
      *) exit 2 ;;
    esac
    python3 -B bench/gpu/native/recover_check.py "$original" "$root" "${args[@]}" > "$O/admission.json"
  fi
fi
if [[ -f "$root/gang" ]]; then
  test "${3:-}" = 63119977
  sha256sum -c --quiet "$root/device.sha256"
  sha256sum -c --quiet "$root/early.sha256"
  python3 -B bench/gpu/native/gang_check.py "$original" "$root" > "$O/gang.json"
fi
mapfile -t engines < "$root/order"
pids=()
for engine in "${engines[@]}"; do
  for rank in 0 1 2 3; do
    worker=$O/$engine/w00$rank
    mkdir -p "$worker"
    ln -s "$root/$engine/w00$rank/edm4hep.root" "$worker/edm4hep.root"
    ln -s "$root/$engine/w$rank.log" "$worker/log.txt"
    if [[ $engine == native && ${#extra[@]} != 0 && $1 != *-digest ]]; then
      (
        test -e "$original/$engine/w00$rank/contributions-0.bin" || exit 1
        for file in "$original/$engine/w00$rank"/contributions-*.bin; do
          cmp "$file" "$root/$engine/w00$rank/${file##*/}" || exit 1
        done
      ) &
      pids+=($!)
    fi
    inimage python3 -B bench/gpu/native/whole_audit.py "$root" "$O" "$rank" "$engine" "$A/p3-cpureplay-63112873" "${extra[@]}" > "$worker/read.log" 2>&1 &
    pids+=($!)
  done
done
(
  cd "$A"
  shopt -s nullglob
  printf '%s\0' "p3-whole-$1"/*/w00*/{edm4hep.root,contributions-*.bin} "p3-whole-$1"/*/w?.log |
    xargs -0 -n1 -P8 sha256sum | sort -k2 > "$O/large.sha256"
  sha256sum "$O/large.sha256"
) &
pids+=($!)
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
exit "$rc"
