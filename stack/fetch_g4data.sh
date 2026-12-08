#!/usr/bin/env bash
# Download the Geant4 datasets that Geant4 11.3.2 needs (about 2 GB unpacked).
#   stack/fetch_g4data.sh <directory>
# The directory is then given to stack/run_in_image.sh as G5_G4DATA.
set -euo pipefail
dest="${1:?usage: fetch_g4data.sh <directory>}"
mkdir -p "$dest"
cd "$dest"
base="https://cern.ch/geant4-data/datasets"
# archive name : directory it unpacks to
sets="G4NDL.4.7.1:G4NDL4.7.1 G4EMLOW.8.6.1:G4EMLOW8.6.1 G4PhotonEvaporation.6.1:PhotonEvaporation6.1
G4RadioactiveDecay.6.1.2:RadioactiveDecay6.1.2 G4PARTICLEXS.4.1:G4PARTICLEXS4.1 G4PII.1.3:G4PII1.3
G4RealSurface.2.2:RealSurface2.2 G4SAIDDATA.2.0:G4SAIDDATA2.0 G4ABLA.3.3:G4ABLA3.3 G4INCL.1.2:G4INCL1.2
G4ENSDFSTATE.3.0:G4ENSDFSTATE3.0 G4CHANNELING.1.0:G4CHANNELING1.0"
for s in $sets; do
    tar="${s%%:*}.tar.gz"
    dir="${s##*:}"
    [ -d "$dir" ] && continue
    curl -fL --retry 3 -o "$tar" "$base/$tar"
    tar xzf "$tar"
    rm -f "$tar"
done
ls "$dest"
