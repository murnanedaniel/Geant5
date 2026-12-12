# Distinct events in every process

WP6, started on 2026-12-11, after a question of the external review. The official pools run with `--same-events`: all 16 processes simulate
the same 1,024 golden events, each with its own seed. A production gives every process events of its own. The work then differs more
between processes, and the node waits for the slowest one. This page measures the official configuration both ways. The prediction and the
rules date from before the first job.

## Arms

| Arm | Input | Events of process w |
|---|---|---|
| same | `ttbar_pu0_1024.hepmc3`, with `--same-events` | the 1,024 golden events |
| indep | `ttbar_pu0_16x1024.hepmc3`, without `--same-events` | events w x 1,024 to w x 1,024 + 1,023 |

Both arms have the build, the plugin and the options of the official command in the [hill climb](../hill_climb.md). They run 16 processes x 16 threads,
pinned, with seeds 3001 to 3016. The new file holds the first 1,024 events of each of the gate input runs 1000, 1002, and so on up to 1030. These
are ttbar events without pileup from the same production as the golden file. The golden file is the first 1,024 events of run 1000, so process 0
simulates the same events in both arms. The file has the SHA-256 `e714e39e...dc7fc`.

The job script is `bench/jobs/independent_inputs_node.sh`. `bench/jobs/independent_inputs.py` checks the first event and the seed of
every process, and splits the node time as on the [drop profile page](drop_profile.md): work, idle threads at the end of each process,
start and exit, and the wait for the last process.

## Prediction

In the official pools of job 63025170 the wall times of the processes differ by 1.1% to 1.3% (standard deviation), with the same events. Within
one process the time of an event has a coefficient of variation of 0.405, so the mean over 1,024 distinct events varies by about 1.3% between
processes. Together that is about 1.7%. The last of 16 processes ends about 1.8 standard deviations after the mean.

| Quantity | Same events | Distinct events | Difference, node-ms per event |
|---|---|---|---|
| standard deviation of the process wall times | 1.2% | 1.7%, between 1.4% and 2.2% | |
| wait for the last process, and idle threads | | | +0.9, between +0.3 and +1.8 |
| work per event | | | 0, between -1.1 and +1.1 |
| node time | | | +0.9, between -1 and +3 |

The work differs because the golden events are one sample of 1,024. Their mean differs from that of 16,384 events by about 1.3% (one standard
deviation), in either direction. That part is a question of the input sample. The convention of `--same-events` affects the wait and the
idle threads.

## Rules

1. Two nodes, each with both arms in one job, in opposite order.
2. Before a pool counts, its logs have to show the libraries of the build, the options of the official command, the electron drop in all 16
   processes and single events. The first event and the seed of every process have to be those of the arm.
3. The difference is node time of indep minus node time of same, per node. If it is above 1 node-ms per event on both nodes, the ledger
   convention should change, and this page proposes how. If it is below 1 on both nodes, the convention stays. If the two nodes disagree,
   one more pair runs, if the budget allows. Otherwise the page reports no decision.
4. The page reports the parts of the difference: work, idle, wait, and the work of process 0, which simulates the same events in both arms.
5. Regular queue, at most 4 node-hours.

## Results

Job 63035079 ran same, then indep, and job 63035080 the reverse. Each took 48 minutes, about 1.6 node-hours in all. Every pool
passed the checks of rule 2: the libraries of the build, the options of the official command, the drop in all 16 processes, single events, and
the first event and seed of each process. The table and the files are in `results/independent-inputs-2026-12-11/`.

| Job | Pool | Node | Work | Idle | Start and exit | Wait | SD of process wall times |
|---|---|---|---|---|---|---|---|
| 63035079 | 1 same | 83.46 | 80.04 | 0.67 | 2.07 | 0.66 | 0.50% |
| 63035079 | 2 indep | 83.80 | 79.76 | 0.61 | 2.08 | 1.35 | 1.00% |
| 63035080 | 1 indep | 83.79 | 79.36 | 0.59 | 2.06 | 1.78 | 1.44% |
| 63035080 | 2 same | 83.43 | 79.55 | 0.67 | 2.04 | 1.18 | 1.02% |

Times are node-ms per event. Indep minus same, per node:

| Part | 63035079 | 63035080 | Prediction |
|---|---|---|---|
| node | +0.35 | +0.35 | +0.9, between -1 and +3 |
| wait and idle | +0.62 | +0.52 | +0.9, between +0.3 and +1.8 |
| work | -0.28 | -0.20 | 0, between -1.1 and +1.1 |
| start and exit | +0.01 | +0.02 | |

The node time rises by 0.35 node-ms per event on both nodes, below 1 on both, so by rule 3 the convention of `--same-events` stays. The rise
comes from the wait for the last process, as predicted, and is smaller than the central prediction. The work of the distinct events is a
little lower, within the predicted band. A difference of this size is also within the noise
between pools that process 0 shows below, so it says little about the cost of the two event samples.

Process 0 simulates the same events in both arms. Its work differs by 0.3% and 0.5% between the arms, which gives a scale for the noise
between two pools on one node. The spread of the process wall times with distinct events, 1.00% and 1.44%, lies below
the predicted 1.7%. With the same events the spread is 0.50% and 1.02%. The first lies below the range of job 63025170.

On these two nodes and these two input samples, distinct events cost 0.35 node-ms per event more than the golden events, about 0.4%.
The same arm differs by about 0.02 node-ms per event between the two nodes. The difference between the arms stays below the 1 node-ms
of rule 3.
