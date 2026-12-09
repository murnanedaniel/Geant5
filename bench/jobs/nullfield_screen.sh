#!/usr/bin/env bash
# WP9 screen of the null field manager on one node, on the image build.
#
#   source bench/jobs/env_perlmutter.sh
#   G5_PLUGIN_PATH=<plugin with G5NullFieldRunAction> G5_NULL_FIELD=<prefixes> \
#     sbatch -A m4958 -q debug -C cpu -N 1 -t 30 bench/jobs/nullfield_screen.sh <result dir>
#
# Two pools side by side on interleaved cores, each 32 one-thread processes x 8 golden
# events (events 0 to 255, seeds 1001 + worker): "stock" and "nullfield" (the same with
# --null-field "$G5_NULL_FIELD"). Then: bitwise comparison event by event
# (bench/gate/bitwise.py), the order-insensitive tracker comparison (bench/gate/unordered.py)
# and the paired timing (bench/paired_timing.py).
#SBATCH -J g5-wp9-nullfield
#SBATCH -o nullfield-%j.out
set -uo pipefail
res="${1:?result dir}"
: "${G5_NULL_FIELD:?set G5_NULL_FIELD to the comma-separated prefixes}"
source "${G5_REPO_DIR:?export G5_REPO_DIR (sbatch copies the script)}/bench/jobs/node_setup.sh"
scr="$G5_SCRATCH/${SLURM_JOB_ID:-nojob}/nullfield"
gate="$G5_REPO_DIR/bench/gate"
mkdir -p "$res" "$scr"
cd "$scr"
stamp "null-field screen, prefixes $G5_NULL_FIELD, results in $res, commit $G5_GIT_COMMIT"
k=0
for v in stock nullfield; do
    cl="$(for c in $(seq 0 63) $(seq 64 127); do [ $((c % 2)) = $k ] && printf "%s," $c; done)"; cl="${cl%,}"
    extra=(); [ "$v" = nullfield ] && extra=(--null-field "$G5_NULL_FIELD")
    bench throughput --input "$G5_INPUT" --result "$res/pool_$v.json" --out-dir "$scr/$v" \
        --procs 32 --threads 1 --events-per-proc 8 --seed 1001 --pin compact --core-list "$cl" --keep-output \
        "${extra[@]}" --label "WP9 pool $v" > "$res/pool_$v.log" 2>&1 &
    k=$((k + 1))
done
wait
stamp "pools done"
grep -h "G5_NULLFIELD" "$scr/nullfield/w000/log.txt" > "$res/nullfield_volumes.txt"
for v in stock nullfield; do
    python3 -c 'import json,sys; p=json.load(open(sys.argv[1]))["pool"]; print(sys.argv[2], "all_ok", p.get("all_ok"))' "$res/pool_$v.json" "$v"
    inimage bash -c '
        set -e
        ls "$0"/*/edm4hep.root | xargs -P 32 -I{} sh -c "python3 $1/bitwise.py fingerprint {} -o {}.fp.json >/dev/null"
        python3 $1/bitwise.py merge $(ls "$0"/*/edm4hep.root.fp.json | sort) -o "$3/fingerprint_$2.json"
    ' "$scr/$v" "$gate" "$v" "$res"
    mkdir -p "$res/plugin_$v" && for d in "$scr/$v"/*/; do cp "$d/bench.json" "$res/plugin_$v/$(basename "$d").json"; done
done
inimage python3 "$gate/bitwise.py" compare "$res/fingerprint_stock.json" "$res/fingerprint_nullfield.json" \
    --json "$res/bitwise_stock_vs_nullfield.json" > "$res/bitwise_stock_vs_nullfield.txt" 2>&1
echo "== bitwise"; tail -5 "$res/bitwise_stock_vs_nullfield.txt"
inimage python3 "$gate/unordered.py" "$scr/stock" "$scr/nullfield" --json "$res/unordered_stock_vs_nullfield.json" \
    > "$res/unordered_stock_vs_nullfield.txt" 2>&1
echo "== unordered"; tail -15 "$res/unordered_stock_vs_nullfield.txt"
inimage python3 "$G5_REPO_DIR/bench/paired_timing.py" "$res/plugin_stock" "$res/plugin_nullfield" \
    --json "$res/paired_stock_vs_nullfield.json" > "$res/paired_stock_vs_nullfield.txt" 2>&1
echo "== paired timing"; cat "$res/paired_stock_vs_nullfield.txt"
rm -f "$scr"/*/*/edm4hep.root
stamp "null-field screen ended"
