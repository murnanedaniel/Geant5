#!/bin/bash
# Within the CPU geometry job use the same container and headers as the plugin.
set -eo pipefail
A=$(realpath ..)
O=$A/geo-$SLURM_JOB_ID
source bench/jobs/env_perlmutter.sh
export G5_NO_G4DATA=1 G5_SCRATCH=$O G5_EXTRA_MOUNTS="$A:/tmp"
source bench/jobs/node_setup.sh
export G5_G4DATA=$G5_WORK/cache/g4data
inimage python3 - "$O/build" "$PWD/bench/gpu/shower" <<'PY'
import shlex
import subprocess
import sys

commands = subprocess.check_output(['ninja', '-C', sys.argv[1], '-t', 'commands'], text=True)
compile_line, = [line for line in commands.splitlines() if ' -c ' in line and line.endswith('/export.cpp')]
args = shlex.split(compile_line)
flags = [a for a in args[1:] if a.startswith(('-std=', '-I', '-D', '-fPIC'))]
for i, arg in enumerate(args):
    if arg == '-isystem':
        flags.extend((arg, args[i + 1]))
subprocess.run([args[0], *flags, '-fsyntax-only', '-x', 'c++', *[sys.argv[2]+"/"+name for name in ("handback.hh","entry.hh","event.hh")]], check=True)
PY
