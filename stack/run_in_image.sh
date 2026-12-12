#!/usr/bin/env bash
# Run a command inside the pinned software image.
#
#   stack/run_in_image.sh <command> [args...]
#
# Environment:
#   G5_RUNTIME   container runtime: podman-hpc (default if present), podman or docker
#   G5_G4DATA    host directory with the Geant4 datasets (see stack/fetch_g4data.sh); required
#   G5_MOUNTS    extra host directories to mount at the same path, colon-separated
#   G5_RUN_ARGS  extra options for the container runtime, for example "--pid=host --network=host"
#                so that thread ids inside the container are the ones perf sees on the host
#   G5_G4_PREFIX, G5_DD4HEP_PREFIX, G5_PLUGIN_PATH, G5_PYDEPS: see stack/env.sh
#
# The repository and the current directory are mounted at their host paths. The script
# refuses to run if the local image has neither the pinned digest nor the pinned image id.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/.." && pwd)"
# shellcheck disable=SC1091
source "$here/image.env"

runtime="${G5_RUNTIME:-}"
if [ -z "$runtime" ]; then
    for r in podman-hpc podman docker; do
        if command -v "$r" >/dev/null 2>&1; then runtime="$r"; break; fi
    done
fi
[ -n "$runtime" ] || { echo "no container runtime found" >&2; exit 2; }

image="${G5_IMAGE_REPO}:${G5_IMAGE_TAG}"
if [ "${G5_SKIP_DIGEST_CHECK:-0}" != "1" ]; then
    # `images` is used and not `inspect`: podman-hpc cannot inspect its migrated read-only
    # store on compute nodes, but it lists it.
    line="$($runtime images --no-trunc --format '{{.Repository}}:{{.Tag}} {{.Digest}} {{.ID}}' 2>/dev/null \
        | awk -v i="$image" '$1 == i && !done {print $2, $3; done = 1}' || true)"
    have="${line%% *}"
    have_id="${line##* }"
    if [ "$have" != "$G5_IMAGE_DIGEST" ] && [ "${have_id#sha256:}" != "$G5_IMAGE_ID" ]; then
        echo "image $image has digest '$have' and id '$have_id'" >&2
        echo "expected digest $G5_IMAGE_DIGEST or id $G5_IMAGE_ID" >&2
        echo "pull it with: $runtime pull ${G5_IMAGE_REPO}@${G5_IMAGE_DIGEST} (then tag it ${G5_IMAGE_TAG})" >&2
        exit 2
    fi
fi

: "${G5_G4DATA:?set G5_G4DATA to the host directory holding the Geant4 datasets}"

mounts=(-v "$repo:$repo" -v "$PWD:$PWD" -v "$G5_G4DATA:/g4data:ro")
IFS=':' read -r -a extra <<< "${G5_MOUNTS:-}"
for m in "${extra[@]}"; do [ -n "$m" ] && mounts+=(-v "$m:$m"); done
for v in G5_G4_PREFIX G5_DD4HEP_PREFIX G5_PYDEPS; do
    p="${!v:-}"
    [ -n "$p" ] && mounts+=(-v "$p:$p")
done

envs=(-e "G5_REPO=$repo" -e "G5_HOST=$(hostname)" -e "G5_IMAGE_DIGEST=$G5_IMAGE_DIGEST"
      -e "G5_IMAGE=${G5_IMAGE_REPO}:${G5_IMAGE_TAG}")
for v in SLURM_JOB_ID SLURM_JOB_NAME SLURM_NODELIST G5_SKIP_DIGEST_CHECK G5_G4_PREFIX G5_DD4HEP_PREFIX G5_PLUGIN_PATH \
         G5_PYDEPS G5_ODD_COMPACT G5_GIT_COMMIT G5_CXX_FLAGS G5_C_FLAGS G5_LD_FLAGS G5_CMAKE_EXTRA G5_PRELOAD G5_RUN_ENV G5_BUILD_JOBS G5_MALLOC_OUT G5_MALLOC_SAMPLE G5_TAG_LOG G5_DD4HEP_PATCHES G5_STEERING_ARGS G5_GEN_STALL G5_PLUGIN_BUILD_DIR G5_ALLOW_MISSING_PROFILE G5_CHUNK_TEST_PAUSE_S; do
    [ -n "${!v:-}" ] && envs+=(-e "$v=${!v}")
done
if [ -z "${G5_GIT_COMMIT:-}" ] && command -v git >/dev/null 2>&1; then
    c="$(git -C "$repo" rev-parse HEAD 2>/dev/null || true)"
    d="$(git -C "$repo" status --porcelain 2>/dev/null | sed -n 1p)"
    [ -n "$c" ] && envs+=(-e "G5_GIT_COMMIT=${c}${d:+-dirty}")
fi

read -r -a run_args <<< "${G5_RUN_ARGS:-}"
# A container can fail to start when many containers start at once on a node (its network helper
# fails with "pasta failed"); the runtime then ends with code 126 and nothing has run. The first
# thing the command does inside the container is to create a marker file in a directory mounted
# for that purpose. A start that ends with 126 and left no marker is tried again, up to three
# starts in all. A command that ran and itself ended with 126 has made the marker and is not rerun.
# The marker directory is on this node's /tmp: the runtime must be local (podman-hpc, podman, or a
# local docker daemon).
# The runtime runs in the background so that TERM or INT sent to this script reaches it (as TERM); a
# signal that arrives between starts ends the script with no further start.
markdir="$(mktemp -d "${TMPDIR:-/tmp}/g5start.XXXXXX")"
chmod 0777 "$markdir"  # writable by the container user under any --user
pid=""; sig=""; interrupted=0
trap 'rm -rf "$markdir"' EXIT
# The runtime gets TERM for either signal: a background command of a non-interactive bash ignores INT.
on_signal() {
    sig="$1"; interrupted=1
    [ -n "$pid" ] && kill -TERM "$pid" 2>/dev/null
    return 0
}
trap 'on_signal TERM' TERM
trap 'on_signal INT' INT
signal_status() { [ "$sig" = INT ] && echo 130 || echo 143; }
for attempt in 1 2 3; do
    [ -z "$sig" ] || exit "$(signal_status)"
    "$runtime" run --rm "${run_args[@]}" --entrypoint bash "${mounts[@]}" -v "$markdir:/g5start" "${envs[@]}" -w "$PWD" "$image" \
        -c ': > /g5start/started || exit 1; source "$G5_REPO/stack/env.sh" && exec "$@"' g5 "$@" <&0 &
    pid=$!
    [ -z "$sig" ] || kill -TERM "$pid" 2>/dev/null || true  # a signal that came before pid was set
    # A trapped signal ends wait early; wait again for the runtime's own status (bash keeps it).
    while :; do
        interrupted=0
        wait "$pid" && rc=0 || rc=$?
        [ "$interrupted" = 1 ] || break
    done
    pid=""
    if [ "$rc" = 126 ] && [ ! -e "$markdir/started" ] && [ -z "$sig" ] && [ "$attempt" -lt 3 ]; then
        echo "container did not start (attempt $attempt), starting it again" >&2
        sleep $((attempt * 2)) &
        wait $! || true
        continue
    fi
    exit "$rc"
done
