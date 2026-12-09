#!/usr/bin/env bash
# Builds llvm-bolt in the pinned image, on node-local disk, from the LLVM source tar file
# G5_LLVM_SRC (llvm-project-<version>.src.tar.xz), and stores bin/llvm-bolt, bin/merge-fdata
# and the instrumentation runtime as G5_BOLT_TAR. The image has no llvm-bolt.
# Usage: boltbuild_role.sh boltbuild <result dir>
res="${2:?result dir}/boltbuild"
source "$(dirname "${BASH_SOURCE[0]}")/node_setup.sh"
: "${G5_LLVM_SRC:?}" "${G5_BOLT_TAR:?}"
mkdir -p "$res" /tmp/g5bolt; cd /tmp/g5bolt
stamp "role boltbuild, $(sha256sum "$G5_LLVM_SRC")"
t0=$(date +%s)
tar -xJf "$G5_LLVM_SRC" -C /tmp/g5bolt || exit 1
srcdir="$(ls -d /tmp/g5bolt/llvm-project-*.src)"
inimage bash -c '
    set -e
    cmake -S "$0/llvm" -B /tmp/g5bolt/build -G Ninja -DCMAKE_BUILD_TYPE=Release -DLLVM_ENABLE_PROJECTS=bolt \
        -DLLVM_TARGETS_TO_BUILD=X86 -DLLVM_ENABLE_ASSERTIONS=OFF -DLLVM_INCLUDE_TESTS=OFF -DLLVM_INCLUDE_BENCHMARKS=OFF \
        -DLLVM_ENABLE_ZSTD=OFF -DLLVM_ENABLE_TERMINFO=OFF -DCMAKE_INSTALL_PREFIX=/tmp/g5bolt/install
    cmake --build /tmp/g5bolt/build --target bolt -j 256
    mkdir -p /tmp/g5bolt/install/bin /tmp/g5bolt/install/lib
    cp /tmp/g5bolt/build/bin/llvm-bolt /tmp/g5bolt/build/bin/merge-fdata /tmp/g5bolt/install/bin/
    cp /tmp/g5bolt/build/lib/libbolt_rt_*.a /tmp/g5bolt/install/lib/
    /tmp/g5bolt/install/bin/llvm-bolt --version
' "$srcdir" > "$res/build_bolt.log" 2>&1
rc=$?
echo "build_bolt rc=$rc wall_s=$(( $(date +%s) - t0 ))" | tee "$res/build_bolt.status"
tail -5 "$res/build_bolt.log"; gzip -f "$res/build_bolt.log"
[ "$rc" = 0 ] || exit 1
tar -cf "$G5_BOLT_TAR.tmp" -C /tmp/g5bolt/install bin lib && mv "$G5_BOLT_TAR.tmp" "$G5_BOLT_TAR"
sha256sum "$G5_BOLT_TAR" | tee "$res/bolt_tar.sha256"
stamp "role boltbuild done"
