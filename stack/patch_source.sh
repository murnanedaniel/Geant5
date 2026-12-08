#!/usr/bin/env bash
# Make a patched copy of a pristine source tree.
#
#   stack/patch_source.sh <pristine source dir> <destination dir> [patch file...]
#
# The pristine tree (from stack/fetch_sources.sh) is never modified. The destination is
# created fresh, without .git, and every patch is applied with `patch -p1` in the order
# given. Patches live in stack/patches/<project>/; no Geant4 or DD4hep source is kept in
# this repository beyond the lines a patch changes. With no patch the copy is the
# unpatched control build.
set -euo pipefail
src="${1:?pristine source dir}"
dest="${2:?destination dir}"
shift 2
[ -e "$dest" ] && { echo "patch_source.sh: $dest exists" >&2; exit 2; }
mkdir -p "$dest"
(cd "$src" && tar -cf - --exclude=.git .) | tar -xf - -C "$dest"
for p in "$@"; do
    patch -d "$dest" -p1 --batch --forward < "$p"
    echo "applied $(basename "$p") ($(sha256sum "$p" | cut -c1-12))"
done
