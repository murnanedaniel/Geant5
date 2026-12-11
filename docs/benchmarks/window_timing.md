# Late-track limit and readout window on top of all exact options: time and output size

WP2, measured on 2026-12-10. The limit with the rule for late hits (arm finish) and the readout window have since been accepted in decision
[0011](../decisions/0011-late-track-limit.md). The figure of that arm was the official one in the [hill climb](../hill_climb.md) until a [new compiler profile](retrained_profile.md) replaced it.

| Arm | Options |
|---|---|
| plain | all exact options: track arrays, slab walk, lean step loop for e- and e+, zero-field driver |
| window | the same, with tracks stopped after 25.5 ns and the 25 ns [readout window](readout_window.md) inside the job |
| finish | the same as window, and a late track first completes its tracker and muon hits (`--late-finish hit`) |

Each arm ran one pool on each of two nodes, in opposite order (jobs 62961683 and 62961686). A pool has 16 processes x 16 threads, each
process pinned to its own cores, and 1,024 events per process. All arms use the same build and the same plugin. The job script is
`bench/jobs/window_timing_node.sh` and the result files are in `results/window-timing-2026-12-10/`.

## Time

Node time includes the start, the exit and the wait for the last process.

| Job and pool | Arm | Node time, node-ms per event | Event loop, node-ms per event | CPU time in the loop, s per event |
|---|---|---|---|---|
| 62961683, first | plain | 119.1 | 115.4 | 28.53 |
| 62961683, second | window | 92.6 | 89.4 | 22.03 |
| 62961683, third | finish | 94.7 | 90.3 | 22.33 |
| 62961686, first | finish | 93.0 | 90.0 | 22.18 |
| 62961686, second | window | 92.2 | 89.2 | 21.99 |
| 62961686, third | plain | 118.2 | 114.9 | 28.36 |

| Arm | Node time, mean of the two nodes | Half the difference of the two nodes |
|---|---|---|
| plain | 118.6 | 0.4 |
| window | 92.4 | 0.2 |
| finish | 93.8 | 0.8 |

| Ratio | Node time, each job | CPU time, each job |
|---|---|---|
| window over plain | 0.778 and 0.780 | 0.772 and 0.775 |
| finish over plain | 0.795 and 0.787 | 0.783 and 0.782 |
| finish over window | 1.023 and 1.009 | 1.013 and 1.009 |

- The limit and the window together take 22% off the node time of Geant4. With the rule for late hits it is 21%.
- The rule costs about 1% of CPU time. The node time of the two jobs differs too much to give its cost better than 1% to 2%.
- The rule adds about 270 steps per event, out of about 11 million in stock Geant4. With the rule on,
  every step also does some bookkeeping, which is a likely reason for the cost. We did not profile it, and the arms don't follow
  the same tracks.
- Threads waited about 0.1 s per event in all pools, and no process waited more than 0.12 s (`waiting.txt` of the result files).
- The plain arm agrees with the [pinned long pools](thread_waits.md#long-pools), which gave 118.5 with an earlier plugin.

The arms don't simulate identical events. A stopped track draws no more random numbers, so later tracks of the event differ. Small
differences between the arms are therefore partly statistical.

## Output size and memory

| Arm | Geant4 output, MB per event | Summed RSS, GiB |
|---|---|---|
| plain | 6.32 | 83.9 |
| window | 4.97 | 75.9 |
| finish | 4.97 | 76.3 |

The output is 21% smaller with the window, and the rule doesn't change its size. This is the EDM4hep file of Geant4 and not the
published data. The stages after Geant4 were timed with the smaller files later, on [another page](after_geant4_window.md).

## The rule together with the exact options

The slab walk and the lean step loop replace step loops of Geant4, so the bookkeeping of the rule could have been left out there. Job 62960967
tested this before the timing, with full pools on the DD4hep with a seed per event. Each comparison has 1,024 new events, and all pools have
the limit and the window.

| Comparison | Events that differ | Collections |
|---|---|---|
| with the rule: stock step loops against the exact options | 0 | 37 |
| without the rule: stock step loops against the exact options | 0 | 37 |
| exact options: with the rule against without it | 830 | 37 |

Both sides of the first comparison count 1,986 kept tracks and 273,490 added steps. So the rule acts in the same way with the exact options.
`bench/gate/window_arms.py` checks the options of every pool in the logs of its workers, and it gives the verdict of this comparison.

In the last row most events differ, in 35 of the 37 collections. We expect this from the random numbers that the added steps draw, and did
not test it. With and without the rule, runs can then be compared by distributions only. The physics tests of the rule are on the
[readout window](readout_window.md) page.

## Limits

- One pool per arm and node.
- The plugin is from the final commit of the rule, `3727cc3`. It was built at `76da112`, which has the same plugin and steering code. Later
  changes to the plugin in main, such as the constant field in the solenoid (#98), were not timed.
- The profile of the profile-guided build is from before the exact options and the window.
