#!/usr/bin/env bash
# Follow-ups of the packed generation (issue 14): steps per node from a plan, one after the other on
# each node, all nodes side by side.
#
#   salloc -A m4958 -C cpu -q interactive -N 4 -t 04:00:00 --exclusive bench/jobs/generation_followup_job.sh \
#       followups.plan <result dir>
#
# Plan format: bench/generation/followups.plan. A step is skipped when the job has less time left than the
# step needs, so a late node never loses a finished step to the time limit.
#SBATCH -J g5-gen-fu
#SBATCH -o g5-gen-fu-%j.log
set -uo pipefail
plan="${1:?plan}"
res="${2:?result dir}"
repo="${G5_REPO_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
gen="$repo/bench/generation"
tarball="${G5_GEN_TARBALL:-$PSCRATCH/geant5_gen/process/ttbar_fxfx_pr8.tgz}"
outroot="${G5_GEN_OUT:-$PSCRATCH/geant5_gen/runs}/${SLURM_JOB_ID:-nojob}"
mkdir -p "$res" "$outroot"
end=$(date -d "$(scontrol show job "$SLURM_JOB_ID" | grep -o 'EndTime=[^ ]*' | cut -d= -f2)" +%s)
echo "job $SLURM_JOB_ID on $SLURM_JOB_NODELIST, commit $(git -C "$repo" rev-parse HEAD), ends $(date -d @"$end" +%FT%T), results $res"

# Builds of this job on the node's /tmp, named in the plans as $G5_FLAGS_DIR. The job id keeps files of other jobs out.
export G5_FLAGS_DIR="/tmp/g5flags_${USER}_${SLURM_JOB_ID:?}"
if grep -v '^# ' "$gen/$plan" | grep -q 'g5flags_'; then echo "plan $plan names a shared build directory, use \$G5_FLAGS_DIR"; exit 2; fi

node_steps() {  # runs on the node: every plan line of this node index, in order
    local idx=$1
    rm -rf "$G5_FLAGS_DIR"; mkdir -p "$G5_FLAGS_DIR" || return 1
    grep -vE '^\s*(#|$)' "$gen/$plan" | while read -r n need kind label rest; do
        [ "$n" = "$idx" ] || continue
        left=$(( end - $(date +%s) ))
        if [ "$left" -lt "$need" ]; then
            echo "$(date +%T) $(hostname) skip $label: $left s left, needs $need"
            continue
        fi
        echo "$(date +%T) $(hostname) start $kind $label ($left s left)"
        tb="$(sed -n "s|^#tarball $label ||p" "$gen/$plan" | head -1)"
        tb="$(eval echo "${tb:-$tarball}")"
        case "$kind" in
        pack)   read -r slots cores events seed window nevt shower maxr <<< "$rest"
                bash "$gen/gen_node.sh" "$label" "$res/$label.json" "$tb" "$outroot/$label" \
                    "$slots" "$cores" "$events" "$seed" "$window" "$nevt" "$shower" "$maxr" > "$res/$label.log" 2>&1 ;;
        timing2) read -r events seed <<< "$rest"   # two image processes: "#tarball <label>_a|_b <path>"
                ta="$(eval echo "$(sed -n "s|^#tarball ${label}_a ||p" "$gen/$plan" | head -1)")"
                tbb="$(eval echo "$(sed -n "s|^#tarball ${label}_b ||p" "$gen/$plan" | head -1)")"
                bash "$gen/gen_timing_image.sh" "$label" "$res" "$ta" "$tbb" "$outroot" "$events" "$seed" ;;
        flags)  # recompile the process of "#tarball <label>" with the flags in <rest>, in the node's /tmp:
                # result $G5_FLAGS_DIR/<label>.tgz, for later steps of the same node
                fd="$G5_FLAGS_DIR"; mkdir -p "$fd/base"; rm -f "$fd/$label.tgz"
                [ -d "$fd/base/madgraph_process" ] || tar -xzf "$tb" -C "$fd/base"
                # "#borncache <labels>" applies bench/generation/gen_born_cache.py to these builds.
                bc=0; sed -n 's/^#borncache //p' "$gen/$plan" | tr ' ' '\n' | grep -qx "$label" && bc=1
                # "#g5rec <labels>" applies bench/generation/sampling/record_patch.py to these builds.
                gr=0; sed -n 's/^#g5rec //p' "$gen/$plan" | tr ' ' '\n' | grep -qx "$label" && gr=1
                printf 'export G5_BORN_CACHE='"$bc"' G5_G5REC='"$gr"'; exec bash "%s" flags "%s" "%s" "%s"\n' "$gen/gen_build_process.sh" "$fd/base" \
                    "$fd/$label.tgz" "$rest" > "$fd/$label.sh"
                ( cd "$fd" && G5_G4DATA=/tmp G5_MOUNTS="$fd" "$repo/stack/run_in_image.sh" bash "$fd/$label.sh" ) \
                    > "$res/$label.log" 2>&1 < /dev/null
                rc=$?; cp "$fd/base_$label/mg_compile.log" "$res/${label}_compile.log" 2>/dev/null
                rm -rf "$fd/base_$label"; ( exit $rc ) ;;
        fold)   # process "#tarball <label>" (built on this node) with the grids and cards of a folding setting laid over it
                # (gen_fold_grids.sh, file <rest>): result $G5_FLAGS_DIR/<label>.tgz, for later steps of the same node
                rm -f "$G5_FLAGS_DIR/$label.tgz"   # no file of an earlier step may stand in for this one
                bash "$gen/gen_fold_process.sh" "$tb" "${rest/\$G5_FOLD_GRIDS/${G5_FOLD_GRIDS:?}}" "$G5_FLAGS_DIR/$label.tgz" > "$res/$label.node$idx.log" 2>&1 < /dev/null ;;
        profile) # profile by function of the process of "#tarball <label>", recompiled with the flags in <rest>
                PROF_ID="$idx" PROF_OUT="$outroot/$label" bash "$repo/bench/jobs/generation_profile_job.sh" "$tb" "$res/$label" "$rest" \
                    > "$res/$label.log" 2>&1 < /dev/null ;;
        timing) read -r events seed <<< "$rest"
                bash "$gen/gen_timing.sh" "$label" "$res" "$tarball" "$outroot" "$events" "$seed" ;;
        esac
        rc=$?
        # "#fold_checks <labels>": signs by event type, and top pT, HT and jets per event, before the HepMC files are dropped
        if [ "$rc" = 0 ] && sed -n 's/^#fold_checks //p' "$gen/$plan" | tr ' ' '\n' | grep -qx "$label"; then
            bash "$gen/gen_fold_checks.sh" "$outroot/$label" "$res/checks/$label" > "$res/${label}_checks.log" 2>&1 < /dev/null \
                || { rc=5; echo "$label checks" >> "$res/FAILED"; }   # the HepMC files stay, no summaries below
        fi
        # "#summarise <labels>": per-event summaries for the physics gate (bench/gate/gen_event_summary.py) in
        # $res/summaries/<label>, after the timed step. The HepMC file of a run is dropped once its summary holds as
        # many events as the run wrote; seed, cards and process reproduce it.
        if [ "$rc" = 0 ] && sed -n 's/^#summarise //p' "$gen/$plan" | tr ' ' '\n' | grep -qx "$label"; then
            bash "$gen/gen_summarise.sh" "$outroot/$label" "$res/summaries/$label" "$idx" > "$res/${label}_summaries.log" 2>&1 < /dev/null \
                || echo "$label summaries" >> "$res/FAILED"
        fi
        echo "$(date +%T) $(hostname) done $label rc=$rc"
        [ "$rc" = 0 ] || echo "$label $rc" >> "$res/FAILED"
    done
    rm -rf "$G5_FLAGS_DIR"
}
export -f node_steps
export end gen plan res tarball outroot repo

# Plan lines "#keep_lhe <label> ..." name the packs whose parton-level events are kept, and lines
# "#after_timing <seconds needed> pack <label> ..." are steps that follow the timing on its node.
for lab in $(sed -n 's/^#keep_lhe //p' "$gen/$plan"); do mkdir -p "$outroot/$lab" && touch "$outroot/$lab/KEEP_LHE"; done
for lab in $(sed -n 's/^#keep_logs //p' "$gen/$plan"); do mkdir -p "$outroot/$lab" && touch "$outroot/$lab/KEEP_LOGS"; done
for lab in $(sed -n 's/^#keep_g5rec //p' "$gen/$plan"); do mkdir -p "$outroot/$lab" && touch "$outroot/$lab/KEEP_G5REC"; done
# Plan lines "#end_failed <label> ...": runs of these packs end soon after a failed channel job (gen_run.sh).
for lab in $(sed -n 's/^#end_failed //p' "$gen/$plan"); do mkdir -p "$outroot/$lab" && touch "$outroot/$lab/END_FAILED"; done
# Plan lines "#mlparams <label> NAME=VALUE ..." set MadLoop parameters for the runs of a pack (or of one side of a
# timing2 step, label <label>_a or <label>_b).
sed -n 's/^#mlparams //p' "$gen/$plan" | while read -r lab kv; do
    mkdir -p "$outroot/$lab" && tr ' ' '\n' <<< "$kv" > "$outroot/$lab/MLPARAMS"
done
sed -n 's/^#after_timing //p' "$gen/$plan" > "$res/after_timing.plan"
[ -s "$res/after_timing.plan" ] || rm -f "$res/after_timing.plan"
rm -f "$res/FAILED"

mapfile -t nodes < <(scontrol show hostnames "$SLURM_JOB_NODELIST")
for k in "${!nodes[@]}"; do
    srun -N1 -n1 -w "${nodes[$k]}" --overlap bash -c "node_steps $k" > "$res/node_$k.log" 2>&1 &
done
rc=0
for p in $(jobs -p); do wait "$p" || rc=1; done
if [ -s "$res/FAILED" ]; then echo "failed steps:"; cat "$res/FAILED"; rc=1; fi
echo "done rc=$rc"
exit $rc
