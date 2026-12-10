#!/usr/bin/env bash
# Build calo_truth_cut inside the pinned image: bench/truth/build.sh <output binary>
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
P=$(ls -d /spack/opt/spack/linux-x86_64/podio-1.4.1-*); E=$(ls -d /spack/opt/spack/linux-x86_64/edm4hep-0.99.2-*); V=$(ls -d /spack/opt/spack/linux-x86_64/vdt-* | head -1)
g++ -O2 -std=c++20 -o "${1:?output}" "$here/calo_truth_cut.cpp" $(root-config --cflags) -I"$P/include" -I"$E/include" -I"$V/include" \
    -L"$P/lib" -L"$P/lib64" -L"$E/lib" -L"$E/lib64" -Wl,-rpath,"$P/lib:$P/lib64:$E/lib:$E/lib64" \
    -lpodio -lpodioRootIO -ledm4hep $(root-config --libs)
