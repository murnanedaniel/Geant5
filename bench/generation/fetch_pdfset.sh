#!/usr/bin/env bash
# Store the PDF set of the shower once, with its checksum verified:  fetch_pdfset.sh <directory>
# Then set G5_PDFSET_DIR to that directory for the generation jobs.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$here/pdfset.env"
mkdir -p "${1:?directory}" && cd "$1"
f="$G5_PDFSET_NAME.tar.gz"
if [ ! -f "$f" ]; then
    curl -sS -f -o "$f.part.$$" "$G5_PDFSET_URL"
    echo "$G5_PDFSET_SHA256  $f.part.$$" | sha256sum -c --quiet - || { rm -f "$f.part.$$"; exit 1; }
    mv "$f.part.$$" "$f"
fi
echo "$G5_PDFSET_SHA256  $f" | sha256sum -c -
