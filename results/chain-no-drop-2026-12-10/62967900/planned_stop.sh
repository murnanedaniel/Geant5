#!/usr/bin/env bash
# Stop of job 62967900 after its first arm (interactive slots needed for another sample). The first arm is checked and removed
# by now. Takes away the job's own, otherwise empty folder and returns an error, which ends the job.
d="${2:?}"; S="$(dirname "$(dirname "$d")")"
echo "planned stop before arm $(basename "$(dirname "$d")"), nothing written"
if [ "$(cat "$S/owner" 2>/dev/null)" = "$SLURM_JOB_ID" ] && [ "$(ls -A "$S")" = owner ]; then unlink "$S/owner"; rmdir "$S"; fi
exit 1
