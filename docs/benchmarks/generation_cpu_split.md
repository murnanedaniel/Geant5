# Event generation: where the CPU goes after four helicities per call

The question is how much of the official generation, now 18.5 node-ms per event, other parts could save with the
same four-lane helicity vectorisation as screen A (`generation_helicity_simd.md`). No new job was run. The source is
the paired official run, job 63078822, packs `hv24_n0` and `hv24_n1` (the official build with helicity reuse A and
four helicities per call), with the logs of every channel job kept.

## Method

`bench/generation/gen_task_split.py` sums MadGraph's own task timers (`Time spent in <task>` in every `log_MINT2.txt`,
CPU time) by subprocess and task. `bench/generation/gen_cpu_split.py` groups them and divides by the CPU of all processes
of the node. It stops unless each channel log holds each of the 21 timers of MadGraph 3.5.9 exactly once.

The timers use `CPU_TIME` but are not strictly exclusive: `Integrated_CT` is its timer less the virtual one, and
`Other_tasks` is the total less all the others, so the parts add up to the total by construction. Within each
subprocess the parts and the total agree to rounding.

| Part | Timers |
|---|---|
| Real emission | `Reals_evaluation` |
| Virtual | `Virtuals` |
| Born and colour-linked Born tasks | `Born`, `Nbody_prefactor`, `N1body_prefactor`, `Counter_terms`, `Integrated_CT`, `MCsubtraction` |
| MINT, phase space and the rest | `PS_Generation`, `Applying_cuts`, `Adding_alphas_pdf`, `AlphaS_dependencies`, `Sum_ident_contr`, `Pick_unwgt`, `Write_events`, `Other_tasks` |
| FxFx clustering | `FxFx_cluster` |

The shower is outside the channel jobs. Its CPU is bounded by the wall time of the shower phase of every run times
its shower jobs.

- The node-ms are share times 18.5, as in the earlier screens. About 19% of the node time has idle cores at the ends of
  the runs, so a CPU saving shortens the node time by less. In the official run the CPU fell 19.4% and the node time
  17.0% on node 0.
- The limit assumes that the whole part speeds up by the replay ratio of screen A, 2.56: saving = share x (1 - 1/2.56).
  It is a limit only for parts with a sum over helicities. In the official run the real-emission timer of
  `P0_gg_ttxgg` fell by 2.28 and 2.31, below the replay ratio, because the timer also holds work outside the matrix
  element.

## Result

Packs `hv24_n0` and `hv24_n1` together (`results/generation-cpu-split-2026-12-12/parts_hv.txt`):

| Part | Share of node CPU | node-ms per event | Limit of the saving, node-ms |
|---|---|---|---|
| (a) Real emission, other subprocesses | 2.8% | 0.52 | 0.32 |
| (b) Born and colour-linked Born tasks | 47.7% | 8.82 | 5.37 |
| (c) Virtual | 17.1% | 3.16 | 1.93 |
| (d) MINT, phase space and the rest of the channel jobs | 4.2% | 0.77 | none |
| (e) FxFx clustering | 6.7% | 1.23 | none |
| (e) Shower phase (Pythia), upper limit | 0.3% | 0.06 | none |
| Real emission, `P0_gg_ttxgg`, already four helicities per call | 20.3% | 3.76 | done |
| Runs outside the channel jobs, and the node outside the runs | 1.3% | 0.23 | none |

- Three parts are above 1 node-ms: (b) the Born and colour-linked Born tasks, (c) the virtual and (e) the FxFx
  clustering. The real emission of `P0_gg_ttxgg` also keeps 3.8 node-ms after screen A.
- (b) is a group of tasks. It holds the Born matrix element (most of it in `Nbody_prefactor`,
  which calls the Born up to four times per point), the colour-linked Born routines, and the arithmetic of the
  counterterms around them. The colour-linked Born routines alone were 2.7 node-ms of CPU in job 63077993
  (`generation_colour_born.md`), and helicity vectorisation does not change them. They contract saved amplitudes and
  compute no helicity amplitudes. So the limit of 5.4 for (b) is well above what the Born matrix element alone could
  give; separating it needs a profile with call stacks.
- (c) sums over helicities in MadLoop, but the work is loop reduction with Ninja. The replay measured the HELAS
  routines, so 1.9 is a formal limit.
- (e) has no sum over helicities, so the vectorisation does not apply. The shower and merging in Pythia are in the
  18.5, but take at most 0.06 node-ms of CPU per event; this is part of the 0.23 of the row of the runs outside the
  channel jobs.
- (d) is mostly `Other_tasks` (64% of it), the remainder of the total. The timers cannot show whether it holds
  helicity work, so it has no limit in the table. All of (d) is 0.77 node-ms, so any limit is below 0.5.
