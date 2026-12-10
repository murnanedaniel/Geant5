# Slab walk in the HCal

Negative result. The walk in the HCal gives bit-identical events, but it saves only 0.2 ± 0.1% of the event-loop CPU time. The criterion was 1%, so we stopped and the option is not in main.

It was candidate 2 of the [ranking](what_is_left.md), X28 in the [idea register](../ideas.md). The [walk](integrate_out.md) lets photons and neutrons cross the ECal slabs without a Geant4 step per plane. For the test
an option `--hcal-walk on` added the HCal staves to its table, after the same checks as for the ECal. The code of the walk itself did not change. The tested code is commit `e0137e1` of the branch `wp10/hcal-walk`. The [geometry check](short_tests.md) passed before.

## How much could it save?

The steps it can replace are those of photons and neutrons that end at a boundary. The step pass of job 62959784 has their number and their CPU time, for 512 events:

| Steps in the HCal that end at a boundary | Thousand per event | CPU time per step | % of the event-loop CPU time |
|---|---|---|---|
| photons | 232.9 | 1.32 µs | 1.57 |
| neutrons | 68.6 | 2.02 µs | 0.71 |
| both | 301.5 | - | 2.28 |

So in this configuration the walk can save at most 2.3%. The true saving is smaller. The walk still asks the processes for each slab, and steps that leave the side of a layer stay. The time includes the cost of counting the steps. The
steps were recorded with the 25.5 ns limit and the 25 ns window, and the timing below is without them. Without them the walk replaced 553,000 steps per event, so there the bound is higher. With the same limit and window the walk replaces 5.6 million steps per event in the ECal.

`python3 bench/telemetry/boundary_time.py HCal plugin_steps/w*.json` makes the table.

## Criteria, written before the first run

| Test | Passes if |
|---|---|
| shadow mode on 256 golden events: each walk is predicted and compared with the stock steps | no field differs, the step after the walk is the predicted one |
| planes crossed in the HCal | more than zero for photons and neutrons |
| whole events with and without the option: 256 golden events and 4,096 new events at 16 x 16 | 0 events differ |
| CPU time of the event loop, pools in the order off, on, on, off and again, on two nodes | saving of at least 1% |

The comparison is against main without the constant field and without changed settings in the absorbers. A setting that reduces the steps in the absorbers could reduce the gain.

Below 1% the option is not worth a switch, and we stop. One differing event stops the change until it is understood.

## Results

| Test | Job | Result |
|---|---|---|
| predicted walks, 256 golden events | 62962098 | 192 million walks in ECal and HCal, no field and no next step differs |
| 256 golden events | 62962098 | 0 differ |
| 4,096 new events | 62962304 | 0 differ |

The time is from job 62962304, with 1,024 golden events per pool. Both sides have the slab walk in the ECal, the lean e-/e+ step and the zero-field shortcut:

| Node | CPU s per event, off | on | Saving, CPU time | Saving, node time |
|---|---|---|---|---|
| nid005096 | 26.71, 26.72, 26.67, 26.62 | 26.65, 26.77, 26.60, 26.68 | 0.0% | 1.1% |
| nid005097 | 26.92, 26.97, 26.99, 26.90 | 26.92, 26.88, 26.91, 26.66 | 0.4% | 1.2% |
| both | | | 0.2 ± 0.1% | 1.1 ± 0.4% |

The errors are from the spread of the eight pairs. The node time alone would be near the criterion, but the criterion was set on the CPU time, and the CPU time does not show a saving of this size. As for the
[constant field](constant_field.md), the pools have the same input events but other random numbers.

## Why so little?

The counters of the walk in the 4,096 new events show that the walks in the HCal are short:

| | HCal, photons | HCal, neutrons | ECal, photons | ECal, neutrons |
|---|---|---|---|---|
| planes per walk | 2.6 | 2.1 | 15.5 | 17.6 |
| walks per event, thousand | 116 | 121 | - | - |
| planes per event, thousand | 295 | 258 | - | - |

The steps left out are exactly the planes crossed. Every walk has a fixed cost. At its start the track is moved into the frame of the slab, and after at least one plane the touchable is built and Geant4 locates the track again. In the last slab the
processes are asked twice, once by the walk and once by the Geant4 step. Steps in the HCal that end in the same slab pay for the start and for this second question, without any plane crossed. In the ECal 15 planes share the
fixed cost, in the HCal two or three. The steel plates there are 30 mm thick, which is a likely reason for the short walks. We did not count why they end.

This fits the small saving, but we did not measure the fixed cost by itself.
