#!/usr/bin/env bash
# Prepare an unpacked MadGraph release for use inside the pinned image, with the tools and libraries of the image.
#
#   gen_mg_setup.sh <MadGraph dir>
#
# The configuration file is the one of the image, with mg5_path set to <MadGraph dir>. CutTools is compiled in <MadGraph dir>/vendor,
# because output_dependencies = external links it from there. Nothing else in the release is changed.
set -uo pipefail
mg="$(cd "${1:?MadGraph dir}" && pwd)" || exit 2
img="$(ls -d /spack/opt/spack/linux-x86_64/madgraph5amc-* | head -1)"
grep "^version" "$mg/VERSION" || exit 2
sed -E "s#^mg5_path *=.*#mg5_path = $mg#; /^mg5amc_py8_interface_path/d" "$img/input/mg5_configuration.txt" > "$mg/input/mg5_configuration.txt" || exit 1
if [ ! -e "$mg/vendor/CutTools/includects/libcts.a" ]; then
    ( cd "$mg/vendor/CutTools" && make ) > "$mg/cuttools_build.log" 2>&1
fi
ls -la "$mg"/vendor/CutTools/includects/libcts.a || { tail -5 "$mg/cuttools_build.log"; exit 1; }
grep -vE "^ *#|^ *$" "$mg/input/mg5_configuration.txt"
