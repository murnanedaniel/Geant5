set -eu
P="$1"; cd "$2"
F="-O3 -march=znver3 -ffp-contract=off -ffixed-line-length-132 -fno-automatic -mcmodel=medium -fno-common -fPIC"
gfortran $F -I"$P" -c "$3/rmc.f" -o rmc.o 2>/dev/null || { cp "$P/real_me_chooser.f.orig" rmc.f; gfortran $F -I"$P" -c rmc.f -o rmc.o; }
gfortran $F -I"$P" -c replay_rep.f -o replay_rep.o
for m in cache shadow; do
  gfortran $F -I"$P" -c matrix_1_$m.f -o matrix_1_$m.o
  gfortran -static-libgfortran -static-libgcc -o replay_$m replay_rep.o rmc.o matrix_1_$m.o "$P"/matrix_[2-6].o "$P"/splitorders_stuff.o -L"$P/../../lib" -ldhelas -lmodel -lgeneric
done
echo built
