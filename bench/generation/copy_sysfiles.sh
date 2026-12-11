#!/usr/bin/env bash
# Inside the image: copy the system programs, libraries, locale and time zone files to a directory on the node (0.73 GB, about 3 s).
# gen_node.sh mounts the copy over the same paths, so that the many short programs of the channel jobs are read from memory.
set -euo pipefail
d="${1:?target directory}"
mkdir -p "$d/bin" "$d/lib" "$d/locale" "$d/zoneinfo"
cp -a /usr/bin/. "$d/bin/"
cp -a /usr/lib/x86_64-linux-gnu/. "$d/lib/"
cp -a /usr/lib/locale/. "$d/locale/"
cp -a /usr/share/zoneinfo/. "$d/zoneinfo/"
cp -L /etc/ld.so.cache "$d/ld.so.cache"
