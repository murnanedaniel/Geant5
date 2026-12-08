# Results

Result files of the benchmark suite, one directory per measurement campaign and, inside it, one per Slurm job.
Every JSON file names the job, the git commit, the image digest and the host. `bench/report.py` turns a campaign
into the tables and plots under `docs/benchmarks/`.

## baseline-2026-12-08

The as-shipped baseline of the golden unit (deliverable D0.1), discussed in `docs/benchmarks/baseline.md`.

| Job | QOS, nodes | Content |
|---|---|---|
| 62875347 | interactive, 4 | throughput repeats, another seed, pinned run, thread scaling, memory, packing, single thread, cost map, reproducibility, single particles, geantinos, output sizes, fingerprints, gate samples |
| 62875653 | debug, 2 | cross-check on the input and layout of the imported ledger row |
| 62876004 | debug, 1 | `perf` profile, Geant4 and DD4hep from source with bit-identity checks |
| 62876519 | interactive, 2 | event generation, one long run of the production layout |

Large files are compressed. `plugin_files.tar.gz` holds the per-worker files of the benchmark plugin, which
`bench/report.py` reads for the tail-free rates and the event-time fits; unpack it next to the JSON files.
`equivalence_seed1001_vs_seed2002.*` in job 62875347 was recomputed from the two gate samples after the
equivalence tool gained primary quantities and a multiplicity correction (commit history of `bench/gate`).

To regenerate the tables and plots:

```bash
cd results/baseline-2026-12-08
for j in 62875347; do (cd $j && tar xzf plugin_files.tar.gz && gunzip -k *.json.gz); done
stack/run_in_image.sh python3 bench/report.py 62875347 62875653 62876004 62876519 --out /tmp/report
```

Two caveats on provenance. The benchmark plugin binary used in job 62875347 was built one commit before the two
time-stamp fields for `perf` were added to its source; nothing else differs. The pinned run of that
job started after `bench/bench.py` gained the `long_run` fields, while the job recorded its starting commit.

Units: result fields named `..._mb` and `..._gb` hold MiB and GiB.

## telemetry-2026-12-08

Call tree, step phases, hardware counters, scaling and allocations of the golden unit, discussed in
`docs/benchmarks/telemetry.md`. `telemetry.json` (schema `geant5-telemetry/1`, `bench/telemetry/schema.json`) is
assembled from the job directories with `bench/telemetry/assemble.py`.

| Job | QOS, nodes | Content |
|---|---|---|
| 62882401 | interactive, 3 | frame-pointer builds and their bit-identity checks, call graphs with and without the step context, `perf stat` and sampled counters, allocation counts, full-node counters |
| 62882069 | interactive, 2 | single particles without and with the step profiler (its golden-unit runs failed: input directory not mounted) |

`perf.data`, the symbol trees, the step context logs and the allocation dumps are not kept here (about 2 GB); they
are on the scratch file system of the job. The call trees were recomputed from them after the phase and component
rules were refined (twice, the second time after review of PR 24). `stacks.folded.gz` are folded stacks for any flame graph tool.
