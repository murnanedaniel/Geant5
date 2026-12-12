#!/usr/bin/env bash
# Follow-ups of the packed generation (issue 14): steps per node from a plan, one after the other on
# each node, all nodes side by side.
#
#   salloc -A m4958 -C cpu -q interactive -N 4 -t 04:00:00 --exclusive bench/jobs/generation_followup_job.sh \
#       followups.plan <result dir>
#
# Plan format: bench/generation/followups.plan. A pre-flight check of paths, variables, plan directives and the image runs
# first and ends the job within seconds if anything is missing; on a login node: <this script> --preflight <plan>. A step is skipped when the job has less time left than the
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

# Pre-flight, before any build: every path and variable the plan needs, so a missing one ends the job within seconds and
# not after the builds. Plan directives the script doesn't know would be skipped without a word, so they count as errors.
preflight() {
    local bad=0 kinds kind label rest d tb known
    say_bad() { echo "pre-flight: $*"; bad=1; }
    git -C "$repo" rev-parse HEAD > /dev/null 2>&1 || say_bad "repo $repo is not a git work tree (set G5_REPO_DIR)"
    [ -f "$gen/$plan" ] || { echo "pre-flight: plan $gen/$plan not found"; return 1; }
    for f in "$repo/stack/run_in_image.sh" "$repo/stack/image.env" "$gen/gen_node.sh" "$gen/pdfset.env"; do
        [ -f "$f" ] || say_bad "missing $f"
    done
    # PDF set of the shower, with its checksum
    # shellcheck disable=SC1091
    source "$gen/pdfset.env"
    if [ -z "${G5_PDFSET_DIR:-}" ]; then say_bad "G5_PDFSET_DIR is not set (directory with $G5_PDFSET_NAME.tar.gz)"
    elif ! echo "$G5_PDFSET_SHA256  $G5_PDFSET_DIR/$G5_PDFSET_NAME.tar.gz" | sha256sum -c --quiet - > /dev/null 2>&1; then
        say_bad "PDF set $G5_PDFSET_DIR/$G5_PDFSET_NAME.tar.gz is missing or has another checksum"
    fi
    # step kinds, and the process of every step. A process built in this job ($G5_FLAGS_DIR) needs a flags or fold
    # step of that name earlier on the same node.
    kinds=" pack timing timing2 flags fold profile "
    local -A built=()
    local node need f
    while read -r node need kind label rest; do
        [[ "$kinds" == *" $kind "* ]] || { say_bad "unknown step kind '$kind' of $label"; continue; }
        if [ "$kind" = fold ]; then
            if [[ "$rest" == *'$G5_FOLD_GRIDS'* ]] && [ -z "${G5_FOLD_GRIDS:-}" ]; then say_bad "G5_FOLD_GRIDS is not set (step $label)"
            else f="${rest/\$G5_FOLD_GRIDS/${G5_FOLD_GRIDS:-}}"; [ -e "$f" ] || say_bad "fold grids $f of $label not found"; fi
        fi
        local labs=("$label"); [ "$kind" = timing2 ] && labs=("${label}_a" "${label}_b")
        for l in "${labs[@]}"; do
            tb="$(sed -n "s|^#tarball $l ||p" "$gen/$plan" | head -1)"
            if [ -z "$tb" ]; then
                [ "$kind" = timing2 ] && say_bad "step $label has no #tarball line for $l"
                [ "$kind" = timing2 ] || [ -f "$tarball" ] || say_bad "step $label has no #tarball line and the default process $tarball is missing"
                continue
            fi
            if [[ "$tb" == *'$G5_FLAGS_DIR'* || "$tb" == *'${G5_FLAGS_DIR}'* ]]; then
                d="$(basename "$tb" .tgz)"
                [ -n "${built[$node/$d]:-}" ] || say_bad "$l on node $node uses $tb, but no earlier flags or fold step on that node builds $d"
            else
                tb="$(eval echo "$tb")"; [ -f "$tb" ] || say_bad "process $tb of $l not found"
            fi
        done
        { [ "$kind" = flags ] || [ "$kind" = fold ]; } && built[$node/$label]=1
    done < <(grep -vE '^\s*(#|$)' "$gen/$plan")
    # plan directives: every "#word" line must be one this script or its steps read
    known="$(grep -ohE "s[/|]\^#[a-z_0-9]+ " "$0" "$gen"/*.sh 2>/dev/null | sed -E 's/^s[\/|]\^#//; s/ $//' | sort -u | tr '\n' ' ')"
    while read -r d; do
        [[ " $known " == *" $d "* ]] || say_bad "plan directive #$d is not read by this job script (branch without it?)"
    done < <(grep -oE '^#[a-z_0-9]+ ' "$gen/$plan" | sed 's/^#//; s/ $//' | sort -u)
    # the image, as stack/run_in_image.sh checks it
    # shellcheck disable=SC1091
    source "$repo/stack/image.env"
    local line rt="${G5_RUNTIME:-}"
    if [ "${G5_SKIP_DIGEST_CHECK:-0}" = 1 ]; then return $bad; fi
    if [ -z "$rt" ]; then for rt in podman-hpc podman docker; do command -v "$rt" > /dev/null 2>&1 && break; done; fi
    command -v "$rt" > /dev/null 2>&1 || { say_bad "no container runtime ($rt)"; return 1; }
    line="$($rt images --no-trunc --format '{{.Repository}}:{{.Tag}} {{.Digest}} {{.ID}}' 2>/dev/null \
        | awk -v i="${G5_IMAGE_REPO}:${G5_IMAGE_TAG}" '$1 == i {print $2, $3; exit}')"
    [ "${line%% *}" = "$G5_IMAGE_DIGEST" ] || [ "${line##*sha256:}" = "$G5_IMAGE_ID" ] || [ "${line##* }" = "$G5_IMAGE_ID" ] \
        || say_bad "image ${G5_IMAGE_REPO}:${G5_IMAGE_TAG} not found with digest $G5_IMAGE_DIGEST on $(hostname)"
    return $bad
}
if [ "${1:-}" = --preflight ]; then plan="${2:?plan}"; preflight && echo "pre-flight: ok"; exit $?; fi
preflight || { echo "pre-flight failed, nothing was built"; exit 2; }
echo "pre-flight: ok"
mkdir -p "$res" "$outroot"
end=$(date -d "$(scontrol show job "$SLURM_JOB_ID" | grep -o 'EndTime=[^ ]*' | cut -d= -f2)" +%s)
echo "job $SLURM_JOB_ID on $SLURM_JOB_NODELIST, commit $(git -C "$repo" rev-parse HEAD), ends $(date -d @"$end" +%FT%T), results $res"

# Builds of this job on the node's /tmp, named in the plans as $G5_FLAGS_DIR. The job id keeps files of other jobs out.
export G5_FLAGS_DIR="/tmp/g5flags_${USER}_${SLURM_JOB_ID:?}"
if grep -v '^# ' "$gen/$plan" | grep -q 'g5flags_'; then echo "plan $plan names a shared build directory, use \$G5_FLAGS_DIR"; exit 2; fi

node_steps() {  # runs on the node: every plan line of this node index, in order
    local idx=$1
    rm -rf "$G5_FLAGS_DIR"; mkdir -p "$G5_FLAGS_DIR" || return 1
    # "#power <seconds>": every <seconds>, the mean clock of the cores (/proc/cpuinfo) and the node's power and energy
    # counters (/sys/cray/pm_counters, where present) go to $res/power_<node index>.txt.
    local every sampler=""
    every="$(sed -n 's/^#power //p' "$gen/$plan" | head -1)"
    case "$every" in ''|*[!0-9]*|0) [ -n "$every" ] && echo "#power: '$every' is not a positive whole number of seconds, no sampler"; every="" ;; esac
    if [ -n "$every" ]; then
        ( pm=/sys/cray/pm_counters
          echo "# epoch mean_core_MHz $(for f in power energy cpu_power cpu_energy memory_power memory_energy; do [ -r $pm/$f ] && echo -n "$f "; done)"
          while true; do
              line="$(date +%s) $(awk '/^cpu MHz/ {s+=$4; n++} END {printf "%.0f", s/n}' /proc/cpuinfo)"
              for f in power energy cpu_power cpu_energy memory_power memory_energy; do
                  [ -r $pm/$f ] && line="$line $(awk '{print $1; exit}' $pm/$f)"
              done
              echo "$line"; sleep "$every"
          done ) > "$res/power_$idx.txt" 2>&1 &
        sampler=$!
    fi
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
                # "#runenv <label> VAR=value ..." passes these settings into the runs of the pack (G5_RUN_ENV);
                # without it the pack keeps the G5_RUN_ENV of the job.
                re_="$(sed -n "s/^#runenv $label //p" "$gen/$plan" | head -1)"
                rev="${G5_RUN_ENV:-}"
                [ -n "$re_" ] && rev="$(printf '%s\n' $re_ | grep -E '^G5[A-Z0-9_]*=[A-Za-z0-9_.]+$' | tr '\n' ' ')"
                G5_RUN_ENV="$rev" \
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
                bc=0; sed -n 's/^#borncache //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label" && bc=1
                # "#helreuse <labels>" applies bench/generation/real/apply_helreuse.py (prototype A) to these builds.
                hr=0; sed -n 's/^#helreuse //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label" && hr=1
                # "#helvec <labels>" applies bench/generation/real/apply_helvec.py (four helicities per call, needs #helreuse).
                hv=0; sed -n 's/^#helvec //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label" && hv=1
                # "#bsfcount <labels>" applies bench/generation/bsf/count_patch.py (counters of the colour-linked Born).
                bs=0; sed -n 's/^#bsfcount //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label" && bs=1
                # "#bsfshadow <labels>" applies bench/generation/bsf/shadow_patch.py (repeated colour-linked Born compared).
                bh=0; sed -n 's/^#bsfshadow //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label" && bh=1
                # "#bornvec <labels>" applies bench/generation/born/apply_bornvec.py (needs #helvec).
                bv=0; sed -n 's/^#bornvec //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label" && bv=1
                # "#nostrip <labels>" keeps the symbols of madevent_mintMC in these builds, for a profile.
                ns=0; sed -n 's/^#nostrip //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label" && ns=1
                # "#bsfcache <labels>" and "#bsfcacheshadow <labels>" apply bench/generation/bsf/cache_patch.py (cache of
                # repeated colour-linked Born calls), in cache or in shadow mode.
                bk=0; sed -n 's/^#bsfcache //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label" && bk=cache
                sed -n 's/^#bsfcacheshadow //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label" && bk=shadow
                # "#bsfcachev" and "#bsfcachevshadow": the same with the version number of SAVEAMP (bsf/saveamp_version.py).
                sed -n 's/^#bsfcachev //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label" && bk=vcache
                sed -n 's/^#bsfcachevshadow //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label" && bk=vshadow
                # "#bsfcachee" and "#bsfcacheeshadow": the version advances only when SAVEAMP changes (saveamp_version.py --end).
                sed -n 's/^#bsfcachee //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label" && bk=ecache
                sed -n 's/^#bsfcacheeshadow //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label" && bk=eshadow
                # "#bsfcachec" and "#bsfcachecshadow": one version per helicity column of SAVEAMP (saveamp_version.py
                # --end --cols); a hit needs the same versions in the columns of the present helicity filter.
                sed -n 's/^#bsfcachec //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label" && bk=ccache
                sed -n 's/^#bsfcachecshadow //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label" && bk=cshadow
                # "#mccount <labels>" applies bench/generation/born/mc_count.py (Born calls and repeats per call site).
                mc=0; sed -n 's/^#mccount //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label" && mc=1
                printf 'export G5_BORN_CACHE='"$bc"' G5_HELREUSE='"$hr"' G5_HELVEC='"$hv"' G5_BSFCOUNT='"$bs"' G5_BSFSHADOW='"$bh"' G5_NOSTRIP='"$ns"' G5_BORNVEC='"$bv"' G5_BSFCACHE='"$bk"' G5_MCCOUNT='"$mc"'; exec bash "%s" flags "%s" "%s" "%s"\n' "$gen/gen_build_process.sh" "$fd/base" \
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
                # ("" or - : as it is). "#profenv <label> K=V ..." sets PROF_* variables of the profile (layout, call stacks).
                [ "$rest" != - ] || rest=""
                pe="$(sed -n "s/^#profenv $label //p" "$gen/$plan" | head -1)"
                env $(printf '%s\n' $pe | grep -E '^PROF_[A-Z_]+=[A-Za-z0-9_.]+$') \
                PROF_ID="$idx" PROF_OUT="$outroot/$label" bash "$repo/bench/jobs/generation_profile_job.sh" "$tb" "$res/$label" "$rest" \
                    > "$res/$label.log" 2>&1 < /dev/null ;;
        timing) read -r events seed <<< "$rest"
                bash "$gen/gen_timing.sh" "$label" "$res" "$tarball" "$outroot" "$events" "$seed" ;;
        esac
        rc=$?
        # "#fold_checks <labels>": signs by event type, and top pT, HT and jets per event, before the HepMC files are dropped
        if [ "$rc" = 0 ] && sed -n 's/^#fold_checks //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label"; then
            bash "$gen/gen_fold_checks.sh" "$outroot/$label" "$res/checks/$label" > "$res/${label}_checks.log" 2>&1 < /dev/null \
                || { rc=5; echo "$label checks" >> "$res/FAILED"; }   # the HepMC files stay, no summaries below
        fi
        # "#summarise <labels>": per-event summaries for the physics gate (bench/gate/gen_event_summary.py) in
        # $res/summaries/<label>, after the timed step. The HepMC file of a run is dropped once its summary holds as
        # many events as the run wrote; seed, cards and process reproduce it.
        if [ "$rc" = 0 ] && sed -n 's/^#summarise //p' "$gen/$plan" | tr ' ' '\n' | grep -Fqx -- "$label"; then
            bash "$gen/gen_summarise.sh" "$outroot/$label" "$res/summaries/$label" "$idx" > "$res/${label}_summaries.log" 2>&1 < /dev/null \
                || echo "$label summaries" >> "$res/FAILED"
        fi
        echo "$(date +%T) $(hostname) done $label rc=$rc"
        [ "$rc" = 0 ] || echo "$label $rc" >> "$res/FAILED"
    done
    [ -n "$sampler" ] && kill "$sampler" 2>/dev/null
    rm -rf "$G5_FLAGS_DIR"
}
export -f node_steps
export end gen plan res tarball outroot repo

# Plan lines "#keep_lhe <label> ..." name the packs whose parton-level events are kept, and lines
# "#after_timing <seconds needed> pack <label> ..." are steps that follow the timing on its node.
for lab in $(sed -n 's/^#keep_lhe //p' "$gen/$plan"); do mkdir -p "$outroot/$lab" && touch "$outroot/$lab/KEEP_LHE"; done
for lab in $(sed -n 's/^#keep_logs //p' "$gen/$plan"); do mkdir -p "$outroot/$lab" && touch "$outroot/$lab/KEEP_LOGS"; done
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
