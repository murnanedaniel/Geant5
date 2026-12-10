# Slab walk in the HCal

Candidate 2 of the [ranking](what_is_left.md), X28 in the [idea register](../ideas.md). The [walk](integrate_out.md) lets photons and neutrons cross the ECal slabs without a Geant4 step per plane. With
`--hcal-walk on` it does the same in the HCal. The option is off by default and needs `--slab-walk`. The code of the walk is unchanged. The HCal staves are added to its table, after the same checks as
for the ECal. The [geometry check](short_tests.md) passed before.

## How much could it save?

The steps it can replace are those of photons and neutrons that end at a boundary. The step pass of job 62959784 has their number and their CPU time, for 512 events:

| Steps in the HCal that end at a boundary | Thousand per event | CPU time per step | % of the event-loop CPU time |
|---|---|---|---|
| photons | 232.9 | 1.32 µs | 1.57 |
| neutrons | 68.6 | 2.02 µs | 0.71 |
| both | 301.5 | - | 2.28 |

So the walk can save at most 2.3%. The true saving is smaller. The walk still asks the processes for each slab, and steps that leave the side of a layer stay. The time includes the cost of counting the steps. The
steps were recorded with the 25.5 ns limit and the 25 ns window. In the ECal the walk replaces 5.6 million planes per event, 19 times as many.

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
