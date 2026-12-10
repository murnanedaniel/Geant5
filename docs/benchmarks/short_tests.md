# Two short tests before the next exact changes

Candidates 2 and 5 of the [ranking](what_is_left.md) each depend on one fact that a short test can settle. The criteria here are written before the runs.

## Is the HCal a stack of slabs? (X28)

The [walk](integrate_out.md) crosses the ECal slabs in one go. In the HCal it could save at most about 2% of the event loop. The ODD code builds the HCal with the same constructors as the ECals. The
run action `--slab-check HCal` applies the checks of the walk to the HCal, then places 20 million random points with random directions in a box around the detector. It uses
a navigator of its own.

| Quantity | Passes if |
|---|---|
| staves in the barrel and in the endcaps | at least one each |
| checks of the walk: no rotation, only boxes and trapezoids, no gap or overlap above 1e-9 mm, every slab volume placed once | no problem |
| points of the HCal regions that are in a slab of the table | at least 90% |
| lines that leave a slab through a plane, away from the sides: next volume | the neighbour of the table in every case |
| the same lines: distance from the navigator against the solid of the slab | equal within 1e-9 mm in every case |

The same test on the ECal, where the walk is in use, is the control and has to pass first.

If one line fails, the walk is not extended to the HCal in this form. The test measures no time.
