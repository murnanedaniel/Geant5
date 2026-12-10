#!/bin/bash
# Profile-guided build of the Pandora libraries, inside the reco image (colliderml-reco:20261127). Same sources and
# flags as the image (-O3 with link-time optimisation, x86-64-v3, no FMA contraction), plus GCC's profile flags.
#   pandora_pgo_build.sh generate|use      $PROF: profile directory; /opt/pandora-stack/install: mounted writable copy
set -eo pipefail
mode=${1:?generate or use}; : "${PROF:?}"
source /opt/key4hep-shim.sh
P=/opt/pandora-stack/install; B=/tmp/pandora-build
flags="-O3 -DNDEBUG -march=x86-64-v3 -mtune=generic -ffp-contract=off -fno-semantic-interposition -flto=auto -DPANDORA_STRICT_BYTE_IDENTICAL=1"
case $mode in
  generate) p="-fprofile-generate=$PROF" ;;
  use) p="-fprofile-use=$PROF -fprofile-correction -Wno-missing-profile -Wno-coverage-mismatch" ;;
esac
for n in PandoraSDK LCContent k4GaudiPandora; do
  extra=(); [ $n = LCContent ] && extra=(-DPandoraSDK_DIR=$P)
  cmake -S /opt/pandora-stack/src/$n -B $B/$n -GNinja -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -DCMAKE_INSTALL_PREFIX=$P \
    -DCMAKE_PREFIX_PATH="$P;${CMAKE_PREFIX_PATH//:/;}" -DCMAKE_INSTALL_RPATH="$P/lib;$P/lib64" -DCMAKE_INSTALL_RPATH_USE_LINK_PATH=ON \
    -DCMAKE_CXX_FLAGS="$flags $p" -DCMAKE_SHARED_LINKER_FLAGS="-flto=auto -fno-semantic-interposition $p" \
    -DCMAKE_MODULE_LINKER_FLAGS="-flto=auto -fno-semantic-interposition $p" "${extra[@]}" > /dev/null
  cmake --build $B/$n -j "${JOBS:-16}" --target install | tail -2
done
