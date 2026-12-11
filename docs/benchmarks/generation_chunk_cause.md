# Why larger chunks used less CPU

WP3, 2026-12-11. The question comes from Astra's list of next directions (rank 5), approved by Daniel. It reads the channel logs that job 62941020 kept, so it needed no new job.

## Result

- The work per event doesn't depend on the chunk size. In the five channels the number of integrand calls per event agrees between the three chunk sizes to within a few percent.
- The CPU time of one call depends on how busy the node was while the job ran. A real-emission call costs about 30% less CPU on a node 50 to 80% busy than on a full node.
- At equal node load the three chunk sizes cost the same per call.
- At chunk size 200 the long jobs of these five channels ran most of their CPU on a node less than 80% busy, at the smaller sizes a minority (table below). This explains the 10% lower CPU.
- The node time doesn't follow the CPU. It was lowest at size 25 (71.0 node-ms per event) and highest at size 50, one pass each on one node, set by when the last jobs ended.
- Larger chunks therefore give no saving to use. The lower CPU is a property of the half-empty node at the end of a pack.

The plan asked for a written prediction before the measurement. We read the logs before we wrote one, so this result has no prediction.

## The question

[Generation on the whole node](generation_packed.md#chunk-size-and-the-fixed-cost-of-a-channel-job) measured 16 runs of 6,000 requested events with three chunk sizes (`nevt_job`) on one node. At 200 events per channel job the CPU was 10% lower than at 50. Five channels of `P0_gg_ttxgg` held 85% of the difference. They are the five in `per_channel.txt`. The number of jobs didn't explain it.

## Counters per event

`jobs.py` reads the log of every channel job from the archives of job 62941020: the integrand calls, accepted events, points above the bound, the points and precision of MadLoop, and MadLoop's timers. The kept archives hold the logs of all 48 runs.
`agg.py` sums them per chunk size and channel (`per_channel.txt`). Channel 81:

| Chunk size | Jobs | Events | Calls per event | CPU per event | ms per real-emission call |
|---|---|---|---|---|---|
| 25 | 98 | 2,285 | 359 | 16.8 s | 10.5 |
| 50 | 52 | 2,285 | 372 | 15.8 s | 9.7 |
| 200 | 16 | 2,285 | 372 | 10.8 s | 8.3 |

The other four channels show the same pattern. The calls per event differ by at most 6% between the sizes, with no common direction. The CPU per real-emission call is lower at size 200 in all five channels (`per_channel.txt`).
The loop matrix elements cost less per point at size 200 as well. MadLoop needed quadruple precision for about 1% of its points at every size, and no initialisation points.

## Node load

`load.py` takes the busy share of the node during each job from the CPU counters that the pack recorded every 5 s (`by_load.txt`). The CPU per call is weighted by the CPU of the job:

| Node busy during the job | ms per real call, size 25 | size 50 | size 200 |
|---|---|---|---|
| 50 to 80% | 7.21 | 7.34 | 7.53 |
| 80 to 95% | 7.44 | 8.73 | 9.17 |
| above 95% | 10.71 | 10.91 | 10.29 |

| Share of the CPU of the five channels | size 25 | size 50 | size 200 |
|---|---|---|---|
| node less than 80% busy | 20% | 40% | 73% |

With 256 hardware threads on 128 cores, a thread on a full node shares its core with a second one, and the clock may also be lower. CPU time counts the time a thread holds a hardware thread, so the same work costs more CPU on a full node. We didn't separate these two effects.

The long jobs of these channels are the ones that end a pack. At size 200 they are longer, so a larger part of them runs after the other jobs have ended.

## What follows

- Chunk size stays a question of the node time at the end of a run, as in [generation on the whole node](generation_packed.md#chunk-size-and-the-fixed-cost-of-a-channel-job).
- CPU seconds of channel jobs aren't a measure of cost when the node load changes during a pack. Comparisons of builds should use node time or jobs at the same load, as the paired channel jobs of the [Born page](generation_born.md) do.
- A check with new jobs isn't needed for this answer. If wanted, the same channel jobs on a full node and on a half-empty node, with the same seeds, would measure the CPU ratio directly in about one node-hour.
