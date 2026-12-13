# GPU-native ODD electromagnetic showers

## Findings so far

The full target remains open. With the corrected photon sampler
job 63107372 took 10.13 ms per event on four A100s in the
[first synchronized measurement](gpu_native_experiments.md#first-corrected-node-timings).
This includes hit scoring and delivery to host memory. Geant4
still has work to do after delivery.

Job 63107032 found a [photoelectron
angular error](gpu_native_experiments.md#rejection-before-running-the-larger-production-gate)
in the earlier implementation timed in the following table. I rejected that version and corrected
the energy supplied to the angular distribution. With identical
random draws, the corrected CPU sampler and installed Geant4
matched in job 63107284. The largest difference in one direction
component was 2.232e-14. This check covers the angular law alone.

The [first independent production gate](gpu_native_experiments.md#independent-production-gate)
returned no passes in job 63104136. The fastest bank timing leaves
Geant4 work outstanding. The [matched DD4hep comparison](gpu_native_experiments.md#same-bank-comparison-with-celeritas)
favors Celeritas, with different coverage of the physics processes.

| Scope, four A100 | Job | ms per event |
| :--- | ---: | ---: |
| Device transport and scoring at ideal balance | 63104775 | 8.23 |
| Same bank with transfers, slowest partition | 63104775 | 9.06 |
| Native through DD4hep with compact callbacks | 63104700 | 1,230.11 |
| Celeritas through DD4hep at the same CPU concurrency | 63104378 | 453.47 |

The first two rows project throughput using copies of a batch. The
last two rows measure actual event loops including processing outside
the calorimeter, starting from the same bank. Neither pair is a full
golden production passing the physics gate.

The [experiment log](gpu_native_experiments.md) contains the
predictions, controls that failed, power estimates and manifests.
The time allowance is 9.3 ms per golden ttbar PU0 event on four
A100s, including calorimeter hits and hand-back. The test of
[complete showers](gpu_step_ceiling.md#b-complete-showers) also
requires the [physics gate](physics_gate.md). The implementation
remains experimental.

## Which work is on the GPU

The first [shower implementation](gpu_showers.md) returned to the
CPU between steps. In the new implementation a CUDA graph repeats
while either species has work left. Each A100 can advance many
events together. The event, track ancestry and step select the
random stream. Thread order and the position in the queue do not
select physics outcomes.

Electrons and positrons carry the scattering history and the
interaction depths left over from the last step. They keep the
Geant4 ionisation and bremsstrahlung rate bounds across steps in
the same material. This is the [rate reuse](gpu_showers.md#charged-step-corrections)
that explained the earlier tungsten shift. The charged update calls
G4HepEm and uses placement-specific limits. It includes single
scattering above the configured transition. A separate navigation
kernel finds the next boundary and the distance available for
a scattering displacement.

A photon carries a sampled optical depth across material boundaries.
Its energy does not change between collisions. The graph can reuse
a bracketing interval from the Geant4 tables, then apply the specific
opacity of each material. At a collision it selects the process and
sends the particle to the appropriate final-state kernel. Nuclear
interactions go to Geant4. No fitted shower or stopping model is used.

The navigator uses the ODD placement tree exported by job 63090933.
A crossing well inside a shared face can go directly to its neighbor.
The other rays use the actual solid boundaries, including inclined
faces, staves and gaps. The optimized search rejects distant layers
using their local coordinates. It retains both neighbors of a point
near a boundary. The tests compare the selected face and distance
with the general navigator on the same export. That comparison
alone cannot establish agreement with the CPU physics.

## Cost of the device work

| Experiment | Job | One A100, ms/event | Four A100s, ideal ms/event |
| :--- | ---: | ---: | ---: |
| Earlier packed control, charged and photon | 63094594 | 148.4 | 37.1 |
| Packed photon flights and final states | 63102194 | 10.79 | 2.70 |
| Packed charged steps including grouping | 63102402 | 21.13 | 5.28 |
| Graph, one charged step per thread | 63104020 | 404.12 | 101.03 |
| Graph, separate navigation and buffered photons | 63104718 | 36.09 | 9.02 |
| Graph, append to the deferred photon array | 63104775 | 32.91 | 8.23 |

The first three rows replay recorded inputs on different samples.
They do not have to generate and drain the next generation. The last
three transport all descendants until termination or return and sort
the hit contributions. Those rows use the corrected bank from job
63103922. They differ in the number of events per device and the
schedule. The times are medians of warm passes per GPU, combined
before rounding. No processing of a returned state is included.

Job 63104080 found that retries at irregular boundaries dominated
the early graph. Separating those rays, reducing the layer search
and accumulating enough work before launching the photon kernels
reduced that cost. After those changes, batching too many charged
steps per thread became expensive. Stopped particles left lanes
idle and surviving particles entered different materials. Regrouping
the charged tracks after each step worked well at high occupancy.
[The scheduling tests](gpu_native_experiments.md#irregular-flight-controls)
include the variants that were slower.

### What remains at hand-back

Job 63104775 began with 576,530 roots in 16 bank events. It produced
2,587,083 contributions. The output has a cell ID, energy, time,
location, particle, parent and step. Contributions are sorted within
each event and cell before summation. The graph checks track closure,
rest masses, deposits, energy removed by the approved electron drop,
late tracks and the energy of every returned state.

| Job 63104775, dispositions in one copy of the bank | Count |
| :--- | ---: |
| Track ends | 9,056,993 |
| Exit to another detector region | 140,118 |
| Ambiguous navigation or other fallback | 72,415 |
| Nuclear interaction | 2,042 |
| Recoil ion | 14 |
| All returns | 214,589 |

For example, the transfer of a nuclear interaction is complete when
the host has the particle state and the request. Geant4 must still
generate the final state. An escaping track can return to the
calorimeter later. The standalone clock stops before this occurs.
It also does not run the full DD4hep particle handler.

## Event output and Celeritas

The live path returns step and birth records to the Geant4 tracking
manager. Geant4 assigns the track numbers. Its sensitive detectors
and DD4hep establish the truth links. Geant4 handles returns and
re-entries. In job 63104700 the GPU omitted playback of daughters
only after transporting them completely and establishing that they
had no sensitive response, daughter, return or truth record.
[Job 63104702](gpu_native_experiments.md#empty-playback-result)
checked every collection and contribution against the original
callback path.

| Four A100s, one CPU thread per card, same bank | Job | Full event-loop ms/event |
| :--- | ---: | ---: |
| Celeritas | 63104378 | 453.47 |
| Original native graph callbacks | 63104378 | 1,733.70 |
| Group the step records on the GPU | 63104615 | 1,606.24 |
| Also skip empty histories during playback | 63104700 | 1,230.11 |

Each row uses the bank from job 63103922 repeated six times. The
clock runs from the earliest event begin to the last event end.
The native path also writes verification records. The standard
Celeritas control uses its field map, omits Coulomb scattering and
does not enable the optional photonuclear extension. The runs with
the extension produced non-finite positions in jobs 63101994 and
63102133. Celeritas serves as a throughput comparison only.

## Checks against Geant4 steps

Job 63102402 included tungsten electrons from 1 to 10 MeV. The first
draw gave a +0.0938% change in the mean true path.
Job 63106267 reproduced that path on the CPU, then repeated the
same conditional calculation with 64 fresh random streams. The
[ensemble shift](gpu_native_experiments.md#testing-the-residual-tungsten-shift)
was +0.0293% with a two-standard-error half-width of 0.0473%
across events. This does not exclude a larger effect for the
subset of first steps in the interior.

For photons, job 63103922 restored the walks between calorimeter
entry and the first recorded step. The integrated exposure differed
from the count of interactions by −0.009% with a two-standard-error
half-width of 0.058%. Job 63106469 evaluated the conditional
[process probabilities](gpu_native_experiments.md#conditional-photon-process-check)
at the interaction points. The photoelectric count differed by
−0.026% and the Compton count by +0.021%. The photonuclear count
is too small for that precision. These tests constrain the step
proposal and process selection. They do not establish equivalence
of complete showers.

## Physics decision

The first candidate failed. Job 63104136 reconstructed all 128
pairs from job 63104132. The comparison used the official CPU Geant4
reference with the decision 0012 electron drop. It found four individual
failures, none surviving family-wise correction, and 62 unresolved
quantities. No quantity passed. The result retains the time window,
protected hits and the full truth rule. The readback in job
63104136 compared DD4hep with a host calculation from the GPU
step records. A [separate check](gpu_native_experiments.md#direct-hit-readback)
reads the device contribution array directly.

Job 63105524 projected the observed paired variance to the size
of the available reference. Only 13 of 66 quantities reached 90%
projected power at zero shift. More precise tracking or a coupled
random stream may reduce the variance, but this requires measurement
on a new sample. The optimized graph has a [separate test plan](gpu_native_experiments.md#independent-test-of-the-optimized-graph).

## Reproduction

The code is in `bench/gpu/native`. The source of each prediction and
its Slurm submission time are in `results/gpu-native-2026-12-13/chronology.csv`.
The [data inventory](gpu_native_experiments.md#data-inventory) gives
the manifests for files kept outside Git. The [cross-build comparison](gpu_native_experiments.md#cross-build-check)
explains why the schedule checks use a control in the same executable.
