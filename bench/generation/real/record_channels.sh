# Record the first 2000 real-emission calls of five channel jobs (event step) of P0_gg_ttxgg.
set -u
cd "$1/madgraph_process/SubProcesses/P0_gg_ttxgg" || exit 2
export HOME="$1"
echo "r=81000003" > randinit
tr -d '\r' < ajob1 > ajob_t; [ -d MadLoop5_resources ] || tar -xzf MadLoop5_resources.tar.gz
for c in 62 63 79 80 81; do
  ( d=GF${c}.0_1; rm -rf "$d"; mkdir "$d"
    for f in grid.MC_integer mint_grids res_1; do ln -s "$PWD/GF$c.0/$f" "$d/"; done
    sed "s/^0\.[0-9]* /0.03 /; s/^1          ! MINT/2          ! MINT/" "GF$c.0/input_app.txt" > "$d/input_app.txt"
    echo 200 > "$d/nevts"
    timeout 600 bash ajob_t "$c.0" F 1 2 > "$d/ajob.out" 2>&1
    echo "channel $c rc=$? records $(( $(stat -c %s $d/real_points.bin 2>/dev/null || echo 0) / (4+8+8*28+8) ))" ) &
done
wait
