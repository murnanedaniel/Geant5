# Build the replay against the objects of P0_gg_ttxgg, with the original real_me_chooser.f
set -eu
P="$1"; out="$2"
F="-O3 -march=znver3 -ffp-contract=off -ffixed-line-length-132 -fno-automatic -mcmodel=medium -fno-common -fPIC"
cd "$out"
cp "$P/real_me_chooser.f.orig" rmc.f
gfortran $F -I"$P" -c rmc.f -o rmc.o
gfortran $F -I"$P" -c replay.f -o replay.o
gfortran -static-libgfortran -static-libgcc -o replay replay.o rmc.o "$P"/matrix_[1-6].o "$P"/splitorders_stuff.o -L"$P/../../lib" -ldhelas -lmodel -lgeneric
echo built
