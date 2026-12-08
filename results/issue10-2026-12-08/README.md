# Issue #10: reproducibility with threads

Discussed in `docs/benchmarks/reproducibility.md`. One interactive job, 62879709, two CPU nodes (nid200111 for the
stock build, nid200112 for the patched build).

| Files | Content |
|---|---|
| `diag_stock/` | stock, first 8 golden events, 1 thread and 8 threads twice, print level 3: seeder and smearing lines, fingerprints, `bitwise_diag_stock.json` |
| `smoke_patched/` | patched, first 16 golden events, the same three runs and their comparisons |
| `bitwise_layouts_{stock,patched}.json` | the layout comparisons, with the job id, commit and host of every run |
| `{stock,patched}_<layout>.json` | the `bench.py throughput` result of each layout |
| `fingerprint_{stock,patched}_<layout>.json.gz` | merged fingerprints, worker order; gunzip before `bench/gate/layouts.py` |
| `throughput_16x8_longrun_recovered.json`, `plugin_files_longrun.tar.gz`, `role_longrun_*.log` | the 16x8 long runs, see below |
| `role_*.log` | role logs |

The `bench.py` result JSON of the two long runs was written inside the container to an unmounted directory and is
lost. `throughput_16x8_longrun_recovered.json` holds the rates `bench.py` printed and the long-run rate and CPU per
event recomputed from the per-worker plugin files in `plugin_files_longrun.tar.gz`.

The stock layout results carry the commit `06aa381-dirty`: the working tree had uncommitted changes to
`docs/benchmarks/reproducibility.md` only.
