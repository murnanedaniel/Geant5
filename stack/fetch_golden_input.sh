#!/usr/bin/env bash
# Download the golden input and verify its checksum.
#   stack/fetch_golden_input.sh <directory>
# Leaves <directory>/ttbar_pu0_1024.hepmc3 (127 MB, CC-BY-4.0). Fails if the SHA-256 of
# the file is not the pinned one.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "$here/image.env"
dest="${1:?usage: fetch_golden_input.sh <directory>}"
mkdir -p "$dest"
out="$dest/ttbar_pu0_1024.hepmc3"
[ -f "$out" ] || curl -fL --retry 3 -o "$out" "$G5_GOLDEN_URL"
have="$(sha256sum "$out" | cut -d' ' -f1)"
if [ "$have" != "$G5_GOLDEN_SHA256" ]; then
    echo "checksum mismatch for $out: $have, expected $G5_GOLDEN_SHA256" >&2
    exit 1
fi
echo "$out: checksum ok"
