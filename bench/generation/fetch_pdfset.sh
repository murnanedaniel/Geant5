#!/usr/bin/env bash
# Store the PDF set of the shower once, with its checksum verified:  fetch_pdfset.sh <directory>
# Then set G5_PDFSET_DIR to that directory for the generation jobs.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$here/pdfset.env"
mkdir -p "${1:?directory}" && cd "$1"
f="$G5_PDFSET_NAME.tar.gz"
[ -f "$f" ] || { curl -sS -f -o "$f.part.$$" "$G5_PDFSET_URL" && mv "$f.part.$$" "$f"; }
echo "$G5_PDFSET_SHA256  $f" | sha256sum -c -
