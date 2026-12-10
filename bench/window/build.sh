#!/usr/bin/env bash
# Build the readout window tool. Run inside the image (stack/run_in_image.sh bench/window/build.sh <prefix>).
set -e
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
prefix="${1:?install prefix}"
b="$(mktemp -d)"
cmake -S "$here" -B "$b" -DCMAKE_INSTALL_PREFIX="$prefix" > /dev/null
cmake --build "$b" -j 8
cmake --install "$b"
rm -rf "$b"
