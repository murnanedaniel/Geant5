#!/usr/bin/env bash
# Download the Geant4 and DD4hep sources that match the pinned image. Run on a machine
# with network access; nothing is copied into this repository.
#   stack/fetch_sources.sh <directory>
# Leaves <directory>/geant4-v11.3.2 and <directory>/DD4hep (at the pinned commit).
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "$here/image.env"
dest="${1:?usage: fetch_sources.sh <directory>}"
mkdir -p "$dest"
cd "$dest"
if [ ! -d "geant4-v${G5_GEANT4_VERSION}" ]; then
    curl -fL --retry 3 -o geant4.tar.gz "$G5_GEANT4_TARBALL_URL"
    sha256sum geant4.tar.gz | tee geant4.tar.gz.sha256
    tar xzf geant4.tar.gz
fi
if [ ! -d DD4hep/.git ]; then
    git clone "$G5_DD4HEP_REPO" DD4hep
fi
git -C DD4hep fetch --quiet origin
git -C DD4hep checkout --quiet "$G5_DD4HEP_COMMIT"
echo "geant4: $dest/geant4-v${G5_GEANT4_VERSION}"
echo "dd4hep: $dest/DD4hep at $(git -C DD4hep rev-parse HEAD)"
