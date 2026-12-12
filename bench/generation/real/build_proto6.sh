set -eu
P="$1"; cd "$2"
F="-O3 -march=znver3 -ffp-contract=off -ffixed-line-length-132 -fno-automatic -mcmodel=medium -fno-common -fPIC"
gfortran $F -I"$P" -c replay_rep6.f -o replay_rep.o
for m in shadow cache; do
  for k in 1 2 3 4 5 6; do gfortran $F -I"$P" -c matrix_${k}_$m.f -o matrix_${k}_$m.o; done
  gfortran -static-libgfortran -static-libgcc -o replay_$m replay_rep.o rmc.o matrix_[1-6]_$m.o "$P"/splitorders_stuff.o -L"$P/../../lib" -ldhelas -lmodel -lgeneric
done
echo built
