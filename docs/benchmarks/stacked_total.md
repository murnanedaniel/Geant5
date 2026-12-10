# Stacked run: three exact changes together

WP2, measured on 2026-12-10. Three changes that keep the output bit-identical were each measured alone: the
[track arrays](truth_track_arrays.md) of the truth handler (X19), the [lean step loop](electron_step.md) for e- and e+ (X25) and the
[zero-field driver](zero_field_steps.md) (X34). The official build gave node times between 140.0 and 147.2 node-ms per event in
different jobs, which is as much as one of these changes saves. This run times all three together against the official build on
the same nodes. Result files are in `results/stacked-total-2026-12-10/`, the job script is `bench/jobs/stack_total_node.sh`.

| Side | Build | Options |
|---|---|---|
| reference | full stack (`pgo-tls-name`) | `--slab-walk both` |
| all | full stack with the track arrays (`pgo-tls-name-tracks`) | `--slab-walk both --electron-manager lean --zero-field on` |

Both sides have no limit on late tracks and no null field. The processes were not pinned in this run.

## Identity

All three changes together against the reference, 16 processes x 16 threads, on the DD4hep with a seed per event (job 62951432):

| Events | Compared | Differ | Collections |
|---|---|---|---|
| golden events 0 to 255 | 256 | 0 | 37 |
| new events, files 1002, 1004, 1006 and 1008 | 4,096 | 0 | 37 |

For every file `bench/gate/same_options.py` read the options from the logs of the workers: the lean step loop and the zero-field
driver differ between the sides and nothing else does. The track arrays are a property of the build and have no option line in these logs. The job therefore also checks that
every worker loaded the libraries of the build of its side.

## Time

Long runs of 1,024 events per process, one pool of each side on each of two nodes, in opposite order. Node time includes the
start, the exit and the wait for the last process.

| Job and pool | Side | Node time, node-ms per event | Event loop, node-ms per event | CPU time, s per event | Waiting, s of thread time per event | Summed RSS, GiB |
|---|---|---|---|---|---|---|
| 62951109, first | reference | 140.9 | 136.5 | 33.53 | 0.21 | 84.9 |
| 62951109, second | all | 121.2 | 116.8 | 28.74 | 0.14 | 83.9 |
| 62951110, first | all | 123.2 | 118.1 | 29.01 | 0.26 | 84.0 |
| 62951110, second | reference | 142.1 | 138.7 | 34.24 | 0.14 | 84.5 |

| All over reference | Node time | Event loop | CPU time |
|---|---|---|---|
| job 62951109, reference first | 0.860 | 0.855 | 0.857 |
| job 62951110, all first | 0.867 | 0.852 | 0.847 |
| both jobs | 0.864 | 0.854 | 0.852 |

- Waiting is the time of an event without CPU time, mean over the 16 processes. The largest value of one process is 0.59 s. No pool
  has a process above 1 s, so the node times are not distorted by waiting as in the
  [long runs of the track arrays](truth_track_arrays.md). The values of every process are in `waiting.txt` of the result files.

| Change | CPU time saved when measured alone |
|---|---|
| track arrays (X19) | 3.4% to 4.4% |
| lean step loop (X25) | 1.9% |
| zero-field driver (X34), with the lean step loop on both sides | 6.6% |
| product of the three | 11.5% to 12.4% |
| all three together, this run | 14.8% |

The saving of the three together is a little larger than the product of the single ones.

Geant4 takes 122.2 node-ms per event with the three changes, the mean of the two nodes. The reference is 141.5 in the same jobs.

## What was timed

- The benchmark plugin is zf4, the one of `wp10/zero-field-study` at `baf1f6b`, from before that branch was merged with main. The plugin of
  main has the same zero-field and step-loop source and one more file for the readout window. It was not timed here. On 256 golden
  events its output with the zero-field driver is bit-identical to the output without (job 62952106, [zero-field page](zero_field_steps.md)).
- The profile of the profile-guided build is from before the three changes.
- The processes were not pinned. [Pinned long pools](thread_waits.md#long-pools) take 118.5. The official figure is lower since then, because it includes the limit on late tracks ([hill climb](../hill_climb.md)).
- The chain total with this unpinned figure was 164.9 node-ms per event. It is a sum of separate measurements ([hill climb](../hill_climb.md)).
- One pool per side and node, so there is no estimate of the spread between pools on one node. The two nodes differ by 1.7% for the side with all changes and by 0.8% for the reference.
