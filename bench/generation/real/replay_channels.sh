cd "$1" || exit 2
for c in 62 63 79 80 81; do echo -n "channel $c: "; "$2/replay" GF$c.0_1/real_points.bin "$2/out_$c.bin" 1; done
