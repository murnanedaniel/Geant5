#!/usr/bin/env bash
# The particle writer of the ACTS fork with the perigees computed outside its lock, as a library to preload
# (idea R01). The image's ACTS is not rebuilt: the library holds the same class, and the dynamic linker takes
# its functions in place of those of libActsExamplesIoRoot.so.
#   r01_writer_build.sh <out dir> [<patch name>]     (host with podman-hpc and network; needs the chain image of
#                                                    bench/chain/stage.py)
# <patch name> is a file of stack/patches/acts without .patch, by default particle-writer-perigee-outside-lock;
# particle-writer-direct-perigee keeps the lock and shortens the propagation.
# Source: murnanedaniel/acts at the commit the image was built from, plus stack/patches/acts.
set -euo pipefail
if [ "${1:-}" = --inside ]; then
    d="$2"; S=/spack/opt/spack/linux-x86_64
    a=$(ls -d $S/acts-4*)
    inc=(-I"$d/Examples/Io/Root/include" -I"$a/include")
    for p in $S/boost-1* $S/eigen-3* $S/root-6* $S/intel-tbb-* $S/nlohmann-json-* $S/dd4hep-* $S/podio-* $S/edm4hep-*; do
        for i in "$p/include" "$p/include/eigen3" "$p/include/root"; do [ -d "$i" ] && inc+=(-I"$i"); done
    done
    g++ -std=c++20 -O2 -DNDEBUG -fPIC -shared -march=x86-64 -mtune=generic "${inc[@]}" \
        "$d/Examples/Io/Root/src/RootParticleWriter.cpp" -o "$d/libRootParticleWriter.so" \
        -L"$a/lib" -lActsExamplesIoRoot -lActsExamplesFramework -lActsCore -Wl,-rpath,"$a/lib"
    exit 0
fi
out="$(mkdir -p "${1:?out dir}" && cd "$1" && pwd)"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
commit=5c4c1b583ed6e7bf6f7e734a2001fde673ae8b48
image="${G5_CHAIN_SIM_IMAGE:-localhost/colliderml/sw:pr-8-vtxlinks-20261121b}"
for f in Examples/Io/Root/include/ActsExamples/Io/Root/RootParticleWriter.hpp Examples/Io/Root/src/RootParticleWriter.cpp; do
    mkdir -p "$out/$(dirname "$f")"
    curl -fsSL "https://raw.githubusercontent.com/murnanedaniel/acts/$commit/$f" -o "$out/$f"
done
patch -d "$out" -p1 < "$here/../../stack/patches/acts/${2:-particle-writer-perigee-outside-lock}.patch"
podman-hpc run --rm -v "$out:$out" -v "$here:$here" --entrypoint /bin/bash "$image" "$here/r01_writer_build.sh" --inside "$out"
ls -l "$out/libRootParticleWriter.so"
