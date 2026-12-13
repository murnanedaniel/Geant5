# GPU-native ODD electromagnetic showers

## Predictions and acceptance rules before the first measurement

The allowance for all electromagnetic transport, hits and hand-back is
9.3 ms per golden ttbar event on four A100. That permits 37.2 ms of work
on one A100 at perfect balance. In the [previous study](gpu_showers.md), job 63094594
took 96.06 ms per event for packed photon updates and 52.30 ms for charged
ones. It used a kernel that could handle either particle and transported
one boundary at a time. This study starts with a new photon flight kernel.

1. For the photon test I predict 12 ms on one A100 per event, range 6 to
   30 ms, for packed flights including final states. I expect 95% or more of
   internal plane crossings to avoid a full relocation. I expect no discrepancy
   in material or destination for a certified interior crossing. Check the
   fast navigation against full location in the original Geant4 export and
   the flight record against the Geant4 step log. Include time to classify
   and compact work in the flight cost. Report fallbacks and exact coverage.
2. For charged steps I predict 22 ms per event on one A100, range 15 to
   45 ms. Keep the recorded placement and the Geant4 rate reuse rule that
   explained the tungsten shift in job 63090822. Check against Geant4 paths,
   rates, processes and zero-length boundaries before interpreting the cost.
3. With device queues and multiple events resident I expect 14 ms per event
   on four A100 for transport from the root bank through scoring. I expect
   20 ms including transfers and hand-back. Count the cost of draining tails
   and all work on either side of the interface.
4. I predict Celeritas will take 35 ms per event on four A100 on the same
   input bank. Measure it directly and state any differences in routing,
   output, models and cuts. Compare like clocks only.

Use job 63085096 as the development input. Reconstruct photon flight starts
from the beginning of each visit and from continuations after interactions,
including the planes walked between callbacks. The input record supplies
no sampled outcome to a kernel. Keep a separate reference. Check the counts
against the original CPU counters. Check all material and placement maps
against the Geant4 records. The geometry, photon and charged data are the
export verified by jobs 63090933, 63089993 and 63089643.

For timings use one warm-up, then at least five passes over the same states.
Report the median time, event count and work per device, and distinguish
component costs at ideal balance from four-device wall time. Check energy
including rest masses, transfer requests, identities and queue counts.
A shortcut that disagrees with the exact decision is discarded. Test
reorderings with fixed counters and compare the returned fields. New physics
algorithms need direct tests against Geant4.

A result qualifies only after the [physics gate](physics_gate.md) on independent
full events, with the official cuts, electron drop, readout, late-hit protection
and truth rules. Require every paired interval at two standard errors to lie
inside 0.1%, with power at zero shift reported. Unresolved quantities cannot
pass. Report family-wise failures separately. Keep development separate from
any validation. The [step B requirements](gpu_step_ceiling.md#b-complete-showers)
still apply.

### First Celeritas comparison

Job 63101747 prepared `roots.bin` from the starts of kinds 1 and 2
in the Geant4 record. Its SHA256 is
`0c456486880733eac4b359dbb0993403b1044023bff957d2c91b071bc72894e8`.
The file uses the standard second-pass format, with float directions,
double energy, position and time. Each engine normalizes the direction on
entry. The bank measures transport starting at the calorimeter. It lacks
the full generator ancestry needed for the downstream test.

First run four processes on four A100, four independent bank events per
process, one event per thread. Check all four event counts, the actual
offload and the output. I expect the initial event loop to be slower
than the predicted warm rate because the first events include setup.
Use the installed Celeritas DDG4 implementation as an external control.
Record any omitted processes separately. Keep the default physics list
and do not raise the multiple scattering transition energy.
