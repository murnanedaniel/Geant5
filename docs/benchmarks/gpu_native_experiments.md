# GPU shower predictions and measurements

See the [result and scope](gpu_native.md) for a comparison of the clocks.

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

## First packed photon measurement

CPU job 63101747 matched the original callback counts and found the
correct starting material for every photon. GPU job 63101920 used build
63101918 after a failed compile in job 63101879. The kernel follows the
exponential interaction depth across physical layers, then sends particles
to queues by process. It uses G4HepEm for final states where available.
It records nuclear requests and atomic vacancies for later host processing.

| Job 63101920 | Result |
| :--- | ---: |
| Recorded flights | 11,340,140 |
| Device steps including internal planes | 75,502,545 |
| Direct crossings | 42,990,599 |
| Direct crossings with wrong distance or destination | 0 |
| Rate disagreements with the full interpolation | 0 |
| Invalid outcomes or unresolved locations | 0 |
| Time on one A100 per event | 86.12 ms |
| Of which, flight and classification | 84.09 ms |
| Ideal cost on four GPUs | 21.53 ms |
| Largest partition divided by all events | 37.28 ms |

The unit is a flight up to interaction or exit, which can include many
planes. The 8.23 million flights per second per A100 cannot be compared
directly with the two official step rates. The full components exceed
the 9.3 ms target even before charged particles. The phase 2 control of
job 63094594 took 96.06 ms on another sample. Job 63101920 missed both
my time prediction and the expected coverage of interior crossings.

I initially accepted only the inscribed rectangle of each trapezoid.
The endcaps lose useful width at larger radius. I predict that testing the
inclined faces, and separating tracks that need the full navigator, will
reduce the time below 30 ms per event on one A100. Require the same
interactions and returned states for each fixed input. For charged particles
compare the full navigator with direct neighbors and with energy and
material grouping. I expect the grouped kernel to save at least 20%
including the grouping cost.

The field-map run in job 63101994 failed on all four devices.
Celeritas reported non-finite coordinates in the Geant4 hand-back.
The next external control uses the straight-line option of the installed
plugin on the same bank. I predict the calorimeter calls will finish in
this mode. Any propagation outside the calorimeters with that option
cannot serve as a reference for the field or the downstream physics.
The native candidate still has to return such tracks to Geant4.

Job 63102133 failed even with the straight-line option. Both failures
occurred in the optional photonuclear extension of the local Celeritas
build. For a throughput comparison use the standard Celeritas process
selection without opting into that extension, with the field map.
I expect this run to finish. It is an external timing control. Its
default omissions disqualify it as a test of the official physics.

## Full trapezoids and the next checks

Job 63102194 used build 63102182. All 63,611,366 direct crossings agreed
with full location. Of the flight starts of job 63101747 none required
a host fallback. Both scheduling variants gave identical terminal flight
records including the path and interaction. The first packed kernel took
86.12 ms per event on one A100 in job 63101920. The full cross section of
the trapezoid brought that to 13.98 ms. Deferring the remaining irregular
rays to a separate queue brought it to 10.79 ms, or 2.70 ms at perfect
four-way balance. The slowest partition divided by the event count took
3.39 ms. These are component times and the control has no daughter drain.

In CPU job 63102215 I checked the reconstructed ionisation and
bremsstrahlung bounds against the following recorded mean free paths.
There were 1,137 differences in 36,094,744 comparisons. All were in air
on tracks that had already taken steps before entering the recorded
regions. The input lacks the earlier energy at which Geant4 evaluated
the bound. Keep these steps in the cost, report this limitation and
require the live host interface to transfer the actual bound.

Celeritas job 63102241 finished all 16 events of the common bank with
the field map and standard offload. The interval from first begin to
last end across the four processes was 144.99 ms per event. Even if
synchronized at start the longest process took 128.82 ms per event of
the global sample. This is a first-fill event-loop time. The device
log reports that Coulomb scattering is omitted and warns that the
imported particle list and the offload list have different sizes.
This control does not enable the optional photonuclear extension.

Before propagating daughter showers check the actual availability of
atomic deexcitation in every Geant4 material and cut couple. I expect
no active fluorescence in the default list. If active, retain the
vacancy and binding energy for Geant4. Check the standard benchmark bank
in a longer run with five measured repeats after a complete warm-up
pass. I expect a smaller clock than in job 63102241.

## Charged step and complete loop prediction

Job 63102402 used build 63102376. Direct navigation passed the field
comparison on all 32,591,458 charged records. Including material, charge,
boundary and energy grouping gave 21.13 ms per event on one device.
Direct navigation alone took 32.08 ms, against 39.91 ms with full location.
The control in job 63094594 took 52.30 ms on a different input set. Grouping
cost 10.37 ns per charged state including sorting. The specialized
cross-section variant changed 13,565 records and was discarded.
The cost includes 151,536 hand-back requests. No zero exits were lost.

The sum with the photon component in job 63102194 would take 7.98 ms
on four A100 at perfect balance before scheduling and output.
Neither component timing includes resolution of host requests.

For the first end-to-end device run use the 16 bank events of job
63101747 in four groups of four on distinct devices. Retain daughters,
deposits, ancestry, track ends and all returns. Use a device-controlled
loop, separating charged work by material and photons by interaction.
Check each input and output disposition. Fail a batch on overflow,
invalid decisions or unexplained energy change. I expect the first
implementation to exceed the original 14 ms device prediction due to
the tail of the queue. Report the longest partition separately. Compare
the four partition times against the same bank in Celeritas. Measure the
complete hand-back and the downstream quantities after integration.

### Interface and validation prediction

Job 63102599 checked the initialized Geant4 atomic process. Fluorescence
was off in every calorimeter couple. The graph adds the vacancy energy
to the deposit there and keeps a hand-back for active materials.

Celeritas job 63102862 verified all 3,459,180 staged roots against job
63101747. Its four-process event loop cost 134.60 ms per event including
startup of the first group. The mean warm cycles would take 98.69 ms per
event at perfect balance across the 16 threads. That is an estimate,
since the threads did not synchronize between event groups.

Test the device loop with DD4hep next. Preserve the generator and particle
handlers. Return transport records in one transfer per bank and let Geant4
supply the track numbers, hit owners and nuclear final states. Transfer
the actual cached rates and Urban history at entry. This first integration
check favors complete records over bandwidth. I expect the time in host
callbacks to exceed 500 ms per event. Require the same window and contribution
checks as in phase 2. Use only development events for debugging.

For the independent screen of this algorithm take the first 32 events of
each even production run from 1008 through 1014. Pair with the unchanged
reference of job 63015064. The decision rule requires every quantity to
pass. I expect insufficient power to establish equivalence on this sample.
Any further test after a change prompted by those events must use a new
sample. Keep the same field, cuts and settings as the official CPU production.

### First full queue check

Job 63103241 rejected all four warm-ups at the per-step energy check.
Job 63103556 printed the first failure. A recoil ion from single scattering
was put in the positron queue, so that after stopping it produced two
annihilation photons. Return recoil ions at birth and require every item
in the charged queue to be an electron or positron. I expect this to remove
the half-MeV error and preserve all recoil kinetic energy in the hand-back
record. Keep the original tolerance and budget prediction.

## Development comparison and flight-length test

Job 63102194 used the Geant4 flight inputs of job 63101747. The total
flight length per event shifted by +0.507% with a two-standard-error
half-width of 0.155%. The plane and step total shifted by −0.094% with a
half-width of 0.097%. The unadjusted photon energy column also counts
energy passed to a nuclear process as outgoing on the device. Geant4 has
already run that process. Do not interpret it as a final-state comparison.

Job 63102402 gave −0.010% with a half-width of 0.048% on mean charged
path excluding hand-back requests. This inclusive result cannot resolve
the individual material and energy bins. For example, take electrons in tungsten
from 1 to 10 MeV. Their shift was +0.094% with a half-width of 0.070%.

I predict the photon length comparison will depend on where the recorded
flight starts. Integrate the device opacity over the actual Geant4 flight,
checking the material at its endpoint against the independent Geant4
label. Compare the sum of the optical depths with the number of interactions,
including the depth accumulated by particles censored at a boundary.
For an initially exponential depth, the expected observed optical depth
is the probability of an interaction before the censoring point. Check
separately by energy, material, entry and continuation. I expect the largest
relative deviations in rays entering from outside the record. The test
uses no parameters fitted to a validation event.

Job 63103856 integrated over the recorded flights, with no missing
endpoints or wrong interaction materials. The difference between summed
depth and interaction count was −0.357% with a two-standard-error
half-width of 0.082%. The predicted mean path exceeded the recorded path
by 0.525% with a half-width of 0.111%. The depth difference was within
two standard errors for all three groups that started inside the record
or followed a previous interaction.

| Start, job 63103856 | Depth difference (%) | Two standard errors (%) |
| :--- | ---: | ---: |
| Calorimeter EM daughter | −0.004 | 0.097 |
| Other birth | +0.025 | 0.369 |
| First entry | −52.78 | 1.29 |
| Re-entry | −17.24 | 3.00 |
| After interaction | −0.018 | 0.081 |

The recorder takes the entry position from the first stepping callback
inside the region. For a photon that callback can follow a walk across
a number of layers. I predict that replacing the entry by the beginning
of that walk will put the total optical exposure within two standard
errors of the number of interactions. Match the end of the walk to the
recorded point and the track step number before applying any correction.
Repeat the bank comparisons on the corrected starts.

## Wave scheduling test

On the same roots, try multiple consecutive charged steps per thread.
My prediction is that most savings will come from reducing the number
of almost empty final waves. I expect at least 10% less device time
when the remaining charged queue fits in 8,192 slots. For an additional
control use four steps per thread across the entire shower. Keep the
same optical depths and the same counter sequence on each surviving
track. Compare complete particle records and sorted contributions to
the one-step schedule. Discard any variant that changes the returned
fields or fails energy or ancestry checks. This tests scheduling only.
It cannot supply the independent physics gate.

Job 63103922 matched 44,296 walks by event, track, step, time, direction
and endpoint. Restoring 10,702 first entries and 33,594 returns changed
the exposure. The difference fell to −0.009% with a half-width of 0.058%.
The expected path shift was +0.034% with a half-width of 0.078%.
All endpoints remained in the correct material. The earlier bank is
useful for a controlled speed comparison but starts some entering
photons too far along their trajectories.

Job 63103730, build 63103726, completed the original 16-event bank.
It returned 12 recoil ions and closed every track history. The mean
number of queue waves was 327. Transport alone cost 100.83 ms per
event on four A100 at ideal balance. The maximum partition cost
including transfers was 113.06 ms per event. Neither includes resolving
the hand-back requests.

For the scheduling test use the corrected bank from job 63103922.
Instrument the wave boundaries separately from timing and attribute
the device time to charged stepping, photon propagation, final states
and queue maintenance. I expect the sparsely populated photon tails
to account for at least one third of execution time. Measure Celeritas
again using the identical bank in the same six-pass configuration.

Job 63103742 failed while replaying the graph's records into DD4hep.
The callback requires a current physical volume even at an exit.
The photon flight supplied the destination after its last crossing,
which is outside the calorimeter for an exit. Preserve the placement
before the last crossing separately. I expect this to remove the
invalid pre-step placement without changing device trajectories.
Check the incoming and outgoing steps of every track and reject any
unclaimed child or unfinished history.

Job 63104020 and Celeritas job 63104018 read the corrected bank from
job 63103922. Its SHA256 is
`07596c2224e6621c676a1627e4a5c5e75f7ad3553b6b167f22a35a446ffb7747`.

| Job 63104020, four events per GPU | Mean waves | Device ms/event, ideal balance | Wall ms/event, slowest rank |
| :--- | ---: | ---: | ---: |
| One charged step per thread | 332.50 | 101.03 | 113.25 |
| Up to 16 steps for the small tail | 171.75 | 90.66 | 101.99 |
| Up to four steps throughout | 89.25 | 44.39 | 49.41 |

I checked the sorted contributions bit for bit, and all terminal particles
and hand-backs by event and track. The checks passed on both changed
schedules. The wall clock includes copying output to the host. It ends
before Geant4 processes the returns. The 44.39 ms already exceeds 9.3 ms.

Celeritas job 63104018 took 120.29 ms per event from the earliest worker
begin to the last end over six passes. Under ideal balance its warm
worker cycles give 97.81 ms per event. Its clock includes DD4hep and
processing outside the bank. These results cannot establish which
complete engine is faster.

### More resident events

Increase from four to sixteen input events per device. All four devices
will process the same event set, with no increase in statistical power.
The measured time divided by the number of processors assumes an
independent supply of new events with this mix. I predict that at least
one of the longer charged schedules will cost less than 25 ms per event
at that occupancy. Compare four, sixteen and up to sixty-four steps per
thread, and measure the effect of reducing grid size on the sparsely
populated stages. Check keyed outputs before adopting any change.

### Cost of crossing irregular boundaries

In the first measured pass of job 63104080, 763,446 of 9,983,582
photon flights left the adjacent-slice path. Retrying those rays took
310.73 ms per event on one A100. Charged steps took 42.12 ms and
the first photon pass took 33.45 ms. These are device markers in the
one-step diagnostic graph. Of the 310.73 ms, 166.72 came from waves
with at least 8,192 incoming photons. Focusing only on the tail would
miss most of the cost.

Test two changes. First use the local stack coordinate to restrict
the candidate layers. Test point containment before clipping a ray
against a solid. Keep the existing intersection at grazing surfaces.
Then accumulate irregular flights across waves before launching them.
I expect the first change to cut the retry cost by at least half, and
the second to reduce total time by another 5% at four events per GPU.
Compare candidate intersections with the general search over the
Geant4 export before timing and require identical outputs on job
63103922. Retain the full search as the control.

## Independent production gate

The first candidate failed the gate. Job 63104132 used build 63104044 from revision fc329e42.
It ran the first 32 events of each even run from 1008 to 1014.
These were separate from the calibration sample and the development
events used to repair the hand-back. Job 63104136 compared them
with the official Geant4 reference with the approved electron drop.
Only 128 of the 102,400 reference events enter the paired test.

| Job 63104136 | Shift (%) | Two standard errors (%) | Decision |
| :--- | ---: | ---: | :--- |
| Tracker simulated hits, detector 8 | +6.500 | 5.525 | Fail |
| Tracker hits, detector 8 | +6.730 | 5.372 | Fail |
| Truth track hits | −1.224 | 0.898 | Fail |
| Hits per track | −0.594 | 0.429 | Fail |
| Calorimeter energy | −0.374 | 0.927 | Unresolved |
| Calorimeter cells | −0.454 | 1.203 | Unresolved |

None of the four individual failures stood at family-wise 5%.
The other 62 quantities were unresolved. No quantity had 90% power
at zero shift. The narrowest half-width was 0.318% for the matched
fraction, the widest 9.802% for the relative momentum residual.
At the observed paired variance, reducing that last half-width to
0.1% would require about 1.23 million events by inverse square root
scaling, even before allowing for power. This is an extrapolation
from job 63104136. The [individual results](https://github.com/murnanedaniel/Geant5/blob/ab1dc39b9892969e8a3aa7b3e65b8e46057a6173/results/gpu-native-2026-12-13/63104136/verdicts.csv)
include the intervals. A second calculation checked the weight
derivatives against all 128 pairs.

In job 63104136 all 26,725,212 device contributions were found in
the output. Checks of cell centers, duplicate steps, time window
and truth links passed. They establish internal consistency only.
The [manifest](https://github.com/murnanedaniel/Geant5/blob/ab1dc39b9892969e8a3aa7b3e65b8e46057a6173/results/gpu-native-2026-12-13/63104136/production.sha256)
lists the SHA256 of large production files relative to
`/global/cfs/cdirs/m4958/usr/danieltm/Geant5_work/gpu/astra/`.
Its SHA256 is `487ade9e2e5116f178b55ca1a9b98f044321b2be15778726a57f6fe33bdef470`.

Job 63104132 used the one-step graph on four A100 with one host
worker each. Elapsed time from the first begin to the last end was
2,397.02 ms per event, including other particles and verification
output. At perfect balance the graph cost 317.48 ms, the whole
exchange including the graph 341.92 ms, and the drain including
both and the callbacks 1,036.85 ms per event. These clocks overlap.
The graph sent 86.92 GB to the host in 128 events to reproduce the
tracking callbacks. Job 63104132 recorded 1,778,427 exits
and 1,478,716 re-entries. It also reported 820,113 fallbacks.
Only measured fields are in the [event records](https://github.com/murnanedaniel/Geant5/blob/ab1dc39b9892969e8a3aa7b3e65b8e46057a6173/results/gpu-native-2026-12-13/63104136/live.csv).
The legacy log has placeholders for uninstrumented drop and mass sums.

### Matched event-loop clocks

For a timing control use the identical 16-event bank and event
assignments from job 63104018, six passes, now with a single host
thread per A100 for each engine. Include the Geant4 work after a
return and writing hits. Keep the exported physics and default
Celeritas settings of the earlier comparison. I expect the native
callback path with four charged steps per thread to exceed 600 ms
per event on four devices, and Celeritas to finish below 400 ms.
These bank times exclude upstream transport and cannot validate
the rejected candidate or the external control.

## Irregular flight controls

Job 63104334 (build 63104333) used the restored bank from job 63103922
with four events on each device. I checked the slab extents and local
axes against the Geant4 export for all 96 stacks. In the warm-up the
device compared every exceptional crossing with the full search.
None changed distance or destination. All 32 comparisons of terminal
states, hand-backs and contributions agreed.

| Job 63104334, four charged steps | Device ms/event, ideal | Wall ms/event, slowest rank |
| :--- | ---: | ---: |
| General search | 44.51 | 49.46 |
| Layer pruning and point tests | 24.73 | 26.46 |
| Also defer up to 4,096 rays | 22.05 | 23.95 |
| Also defer up to 32,768 rays | 21.72 | 23.12 |

These costs include scoring. The wall clock includes transfer to the
host. Host processing is still outstanding at the end of that clock.

### Next tests

Time the stages of the four-step schedule with deferral at 32,768
and repeat with sixteen events per device. I expect the exceptional
queue to cost less than half the time of its unpruned counterpart
and charged work to exceed 35% of the improved total. Test resuming
an exceptional ray with its actual position and remaining optical
depth. Then distribute the energy accounting across multiple counters
and reduce once after the last wave. I predict at least a further 10%
combined reduction in device time. Keep exact output checks, including
the ordered contribution sums, and the total energy audit.

Job 63104279 (build 63104278) used the general search on 16 events
per GPU. All 32 output checks passed.

| Job 63104279, steps per thread | Device ms/event, ideal | Wall ms/event, slowest rank |
| :--- | ---: | ---: |
| Four | 24.66 | 25.56 |
| Sixteen | 24.32 | 25.21 |
| Sixty-four | 29.74 | 30.66 |
| Sixteen with smaller grids | 25.27 | 26.15 |

The four GPUs
ran copies of the same inputs. The cost assumes a steady supply of
independent batches with this mix. The sample size is still 16.

In job 63104406 the first measured diagnostic pass took 57.93 ms
per event on one A100 for charged work. The direct photon pass took
12.04 ms, and irregular flights took 5.75 ms. The latter includes
deferral. This is a different charged schedule from job 63104080, so
the difference in marker intervals cannot all be attributed to the
new navigator. Grouping four charged steps leaves lanes idle when
their tracks stop and mixes the materials of the surviving tracks.

### Regrouping charged work

Compare one, two and four charged steps with the indexed photon path
and sixteen events per device. Keep four steps in the sparse tail.
Use point and slab tests on charged relocations only when the current
volume has no children. In this case all the needed safety information
comes from the current volume. Check each new result against the complete
navigator before timing, including the safety. I expect two charged
steps with the new search to save at least 15% relative to four with
the original charged search. As a separate experiment, launch particles
below the multiple-scattering transition in their own kernel. Require
the same charged proposal and full identity checks.

Job 63104446 (build 63104444) applied both changes to the entire
restored bank on every A100. All 32 output comparisons agreed.
Together the changes saved 3.6% of device time, below the predicted 10%.

| Job 63104446 | Device ms/event, ideal | Wall ms/event, slowest rank |
| :--- | ---: | ---: |
| Indexed flights, deferral, four steps | 17.36 | 18.19 |
| Also resume the interrupted path | 17.05 | 17.89 |
| Also separate energy tallies | 16.74 | 17.59 |
| Extend the last variant to sixteen steps | 20.63 | 21.50 |

### Host reconstruction prediction

Replace the CPU scan that groups every step by hashed track key.
Instead give each track a distinct slot at birth, link its packets
on the device and send the head offset for each track. Geant4 still
consumes the steps and creates each track in the same order. Compare
the step keys, deposits and EDM records on the same development
events, before proceeding to any new gate. I expect at least a
10% reduction in host drain time with the four-step schedule. Keep
the control and candidate on identical inputs, with the same number
of CPU threads. Keep the longer schedules out of the live comparison.

## Same-bank comparison with Celeritas

Job 63104378 ran both engines successively on one four-A100 node.
It checked all 3,459,180 records after staging the six repetitions
of job 63103922. Each process used one CPU thread and one GPU.
Both used the same Geant4 bank reader, the same seeds and the same
event ranges, including all residual CPU work in the event loop.
Each process wrote EDM4hep output. The baseline used Celeritas 0.7.1
with the field map. The native engine used the four-step graph in
build 63104366, without the later indexed navigation.

| Job 63104378, ms/event on four A100 | Celeritas | Native |
| :--- | ---: | ---: |
| First begin to last end | 453.47 | 1,733.70 |
| Median of the slowest worker in each warm block | 457.79 | 1,728.43 |
| Mean warm time at perfect balance | 399.65 | 1,561.76 |

Celeritas was faster on this workload. The comparison includes the
cost of the native verification records. The Celeritas process
omissions described above still apply. Neither is the CPU
reference for the physics gate. The [clocks](https://github.com/murnanedaniel/Geant5/blob/ab1dc39b9892969e8a3aa7b3e65b8e46057a6173/results/gpu-native-2026-12-13/63104378/times.json)
include the duration of each four-event block per worker. Each warm
block estimate divides its longest worker time by 16. There was no
barrier between blocks. The first row measures the full interval.

Job 63104491 (build 63104489) improved the device time. Its 40
comparisons against its internal control all passed, including the
split below the scattering transition. However the control's own
contribution checksum differed from job 63104446. I have withheld
these schedules pending a comparison across builds.

| Job 63104491 | Device ms/event, ideal | Wall ms/event, slowest rank |
| :--- | ---: | ---: |
| Original charged search, four steps | 16.77 | 17.66 |
| Leaf search, four steps | 13.32 | 14.20 |
| Leaf search, two steps | 11.75 | 12.63 |
| Leaf search, one step | 11.40 | 12.28 |
| Leaf search, two steps with energy split | 11.91 | 12.79 |

Rebuild the two controls with a dump of sorted contributions.
Compare the event, track, step, cell, energy, position and time
separately. I suspect that contraction of floating point expressions
changed with compiler inlining. I expect the two controls to agree
when built with contraction disabled. Do not count the timing of a
different binary as the cost of that check.

### Cross-build check

Job 63104593 reproduced both original checksums with diagnostic
builds from job 63104590. Job 63104600 compared all fields of the
2,587,083 contributions. It found 24 differing energies. The largest
absolute difference was 1.46e-11 GeV. The midpoints also changed,
by at most 1.68e-7 mm along any axis. All cell IDs, times, steps and
particle identities agreed.

With floating-point contraction disabled the two builds matched on
every field. That arithmetic changed the sample to 2,587,124 hits.
This implicates contraction, but changing arithmetic cannot validate
either earlier result. The default builds remain different. Use the
same executable for control and reordered schedules, and require a
fresh physics gate before selecting a new executable.

Job 63104600 also produced the [output manifest](https://github.com/murnanedaniel/Geant5/blob/ab1dc39b9892969e8a3aa7b3e65b8e46057a6173/results/gpu-native-2026-12-13/63104600/large.sha256)
for the paired clocks and the diagnostic dumps under the Astra directory
above. Its SHA256 is `c4a3f72bfbeb9abc5a2bb5f332de3fc4777b0f7e2ccbae57a3874e376d79fdf4`.

### Photon queue occupancy

Delaying only irregular photons helped in job 63104334. Now hold small
direct queues while there are enough electrons and positrons to make
progress. Test the one-step schedule with different photon thresholds,
then increase the number of steps taken in the charged tail. I expect
a saving of at least 5% in device time. Measure stage times again on
the complete resident bank. I expect work on charged tracks to exceed
half the device time.

### Grouping by energy

In the same one-step configuration group the photon queue by the
exponent of the kinetic energy, material and direction along the
stack. Separately refine the charged groups, and combine the two.
Only the schedule uses these groups. I expect the photon grouping
to reduce divergence between short and long flights, with at least
a 5% reduction in total device time. Also try grouping just by
energy. Retain a variant only if every track end, hand-back and
contribution agrees with the control in the same binary. Use the
first measured pass of the diagnostic graph for stage attribution.

### Suppressing empty callbacks after transport

The steering uses the full DD4hep truth handler with a kinetic energy
threshold of 100 MeV and keep-all off. A secondary below threshold
without tracker or calorimeter hits is absent from the truth record
wherever it was born. Test an even narrower case. Require an electron,
positron or photon produced on the GPU, no sensitive deposit at any
time, no daughter, no late step, no request for host transport and a
terminal state on the device. All transport, energy accounting and
production cuts run before this test. Keep the Geant4 birth and stack
assignment. Skip playback only for the already finished empty history.
Reject a track carrying user information or a missing termination.

I expect a reduction of at least 15% in host drain time compared with
the original callback control from job 63104378. Compare each EDM4hep
collection with that job, including truth and parent links. Require
the same contribution files byte for byte. No physics acceptance can
come from matching the rejected control.

## Indexed callbacks and larger photon batches

Job 63104615 used device-linked histories from build 63104610.
The full clock was 1,606.24 ms per event. The host part of the
drain, at ideal balance, fell from 725.31 ms in job 63104378 to
597.56 ms. Job 63104618 checked all 37 collections on all 96 event
assignments. Every collection and contribution file matched. The
[manifest](https://github.com/murnanedaniel/Geant5/blob/ab1dc39b9892969e8a3aa7b3e65b8e46057a6173/results/gpu-native-2026-12-13/63104618/large.sha256)
relative to the Astra directory has SHA256
`3aca3977a9452f9242200b15d54708961b732bab84a044b603880373bda31ad6`.

Job 63104641 used build 63104640. The largest photon batches reduced
device time by 10.1%. All 48 identity checks passed. In diagnostic
pass zero, rank zero spent 25.49 ms per event on charged updates and
10.01 ms on direct photon flights on one A100. On rank one with the
32,768 threshold, those costs were 25.50 and 7.29 ms respectively.

| Job 63104641, minimum photon batch | Steps in charged tail | Device ms/event, ideal | Wall ms/event, slowest rank |
| :--- | ---: | ---: | ---: |
| No minimum | 4 | 11.41 | 12.25 |
| 8,192 | 4 | 11.02 | 11.88 |
| 32,768 | 4 | 10.52 | 11.36 |
| 131,072 | 4 | 10.26 | 11.10 |
| 32,768 | 16 | 10.50 | 11.34 |
| 32,768 | 64 | 11.06 | 11.90 |

Job 63104662 (build 63104661) compared four ordering policies against
the unbuffered control. All 40 checks matched. Ordering by photon
incidence and energy, photon energy alone, finer charged energy groups
and the combined ordering all cost more. Device times ranged from
11.41 to 11.52 ms against the 11.36 ms control. Discard all four.

### Charged navigation prediction

In the largest photon batch configuration, try separating charged
navigation from sampling to keep the register and memory cost of
the two stages apart. Also test an interior shortcut that computes
the exact safety against six planes without clipping a second time.
Validate every distance, safety and destination with the full search
in the warm-up. I expect a gain of at least 5% from the shortcut.
The separate navigation launch may erase that saving. Compare each
combination with the same binary on the full resident bank.

### Reusing photon interpolation intervals

Photon energy is constant between collisions. Check that the general
gamma vectors in the Geant4 export use the same energies across
materials within each band. Reuse the bracketing interval and fraction
through the flight. Also test caching the exact opacity when a material
recurs along the path. Recompute on each scattered photon. Check every
opacity bit for bit against an independent lookup in the warm-up,
including the element contributions at low energy. I predict at least
a 20% reduction in the direct flight stage. Test the two changes
separately and together.

### Increasing the batch to 64

Try four replicas of the sixteen input events per GPU from job 63103922.
Keep every initial particle but use distinct Philox event keys for the
replicas within a batch. Run the same batch on each card for throughput
measurements. This still represents only sixteen distinct generator events.
Use a maximum of 32 GB per device and a limit of ten seconds for the
latency of a batch including transfers. Reject overflow. Test the
131,072 threshold, a larger threshold and two block sizes. I predict
one configuration below 10 ms for device work including scoring and
above 9.3 ms after transfer of all the records. The Geant4 processing
of returns will still be outside that clock. Require all outputs and
energy checks in this batch as well.

## First device measurement below the line

In job 63104718 (build 63104717), moving the navigation query into
its own kernel saved more time than simplifying the six-plane
safety calculation. On one A100 the combined navigation and charged
update stage took 20.48 ms per event in diagnostic pass zero on rank
three. It took 24.95 ms in the control on rank zero. All 32 checks
against the control agreed.

| Job 63104718 | Device ms/event, ideal | Wall ms/event, slowest rank |
| :--- | ---: | ---: |
| Single kernel | 10.11 | 10.98 |
| Interior safety calculation | 10.07 | 10.94 |
| Separate navigation | 9.07 | 9.92 |
| Both changes | 9.02 | 9.88 |

The last row includes sorting and summing 2,587,083 contributions
in 16 events from job 63103922. It includes forming 9,056,993 track
ends and 214,589 hand-backs. The wall time includes transferring all
of those to the host. It excludes Geant4 processing of the returns.
The GPU measurement assumes four equally loaded devices repeating
the same input set. It does not meet the full target.

### Avoiding copies between charged generations

In job 63104718 the queue setup of the fastest configuration took
2.23 ms per event on one A100 in the first diagnostic pass. Keep the
input photon array in place during deferral and append new births at
the end. Change buffers only when the queue is actually read. Compare
the earlier threshold with larger batches. I expect at least a 1 ms
reduction per event on one A100 from avoiding the copies. Verify all
identities and the final counts as before.

Job 63104728 (build 63104727) verified the common energy grid and
every opacity against the full Geant4 table calculation in the
warm-up. All 32 comparisons of output records agreed. Reusing both
the interval and the material opacity reduced direct flight time from
5.78 ms on rank zero to 4.54 ms on rank three in diagnostic pass zero,
per event on one A100. Device time at ideal balance fell from 10.33
to 10.00 ms. This experiment used the combined charged kernel.

### Empty playback result

Job 63104700 (build 63104697) omitted playback of 32,474,952 histories
after transport. The event loop took 1,230.11 ms per event on four A100
against 1,733.70 ms in job 63104378. The host part of the drain fell
from 725.31 to 388.78 ms per event at ideal balance. Job 63104702
found all 37 collections identical in all 96 assignments, including
the duplicate-copy checks. The contribution files were byte-identical.
The [manifest](https://github.com/murnanedaniel/Geant5/blob/ab1dc39b9892969e8a3aa7b3e65b8e46057a6173/results/gpu-native-2026-12-13/63104702/large.sha256)
relative to the Astra directory has SHA256
`9558a8ed80e37a7958a8d08d6b2ca41088f7b66270734968a0554933fad9e00a`.
This change preserves the reference callback output on the bank.
The first production gate remains failed.

### Common node clock

Combine separate charged navigation, in-place photon queues and
interpolation reuse. Use one 16-event partition per A100, four sets
of random keys on the same bank of job 63103922. A single A100 must
run all four partitions serially. Measure the same work across four
A100 from a common host clock, including input and all track ends
and hand-back records. Run with and without scoring. Keep the
32 GB device and ten second partition limits. Compare keyed results
with the original single-step schedule in the same executable before
timing. I predict 9.4 ms per event with delivery to host memory,
range 8 to 12 ms. I expect at least 3.5 times the single-device throughput.
This measures transport to the return queue. Remaining Geant4 work
will be reported separately.

### Persistent photon buffer

In job 63104775 (build 63104773) the direct queue stayed in place
until the next photon launch. In diagnostic pass zero, queue setup
dropped from 2.27 ms on rank zero to 0.19 ms on rank one per event
on one A100. All 32 output comparisons matched.

| Job 63104775, photon batch | Device ms/event, ideal | Wall ms/event, slowest rank |
| :--- | ---: | ---: |
| Copy, 131,072 | 9.05 | 9.90 |
| Append, 131,072 | 8.54 | 9.38 |
| Append, 262,144 | 8.25 | 9.08 |
| Append, 524,288 | 8.23 | 9.06 |

The last row is a projected rate from concurrent copies of one
bank. It includes transfers and stops before Geant4 resolves the
hand-backs. The synchronized clock specified above uses the earlier
131,072 threshold and includes interpolation reuse. Also repeat
it at the larger thresholds. I predict at least one of those will
deliver the output to host memory within 9.3 ms per event.

### Parallel live control

Use the indexed, compact callback route with four CPU threads per
GPU. Compare the same repeated bank and concurrency as Celeritas
job 63104018. Use Geant4's event number for the stream key so that
a worker thread cannot affect the choice of stream. Compare with
one thread per GPU on the same native build. Preserve every
callback that can affect the readout or truth record. I expect a
full native clock of 400 ms per event, range 250 to 700 ms with
four threads. Use a 32 GB device limit and fail on any overflow.
The new executable will need its own physics check.

Job 63104758 (build 63104754) ran the larger batch with copied photon
queues. Each A100 reported 26.26 GB allocated at setup. The warm
latencies were within the ten second allowance. All 32 output
comparisons passed. These measurements precede the use of separate
navigation in the large batch.

| Job 63104758, threads per block | Photon threshold | Device ms/event, ideal | Wall ms/event, slowest rank |
| :--- | ---: | ---: | ---: |
| 128 | 131,072 | 8.97 | 9.85 |
| 128 | 524,288 | 9.40 | 10.29 |
| 32 | 131,072 | 9.18 | 10.06 |
| 32 | 524,288 | 9.61 | 10.50 |

Compare the one-thread and four-thread native output event by event
on the bank of job 63103922. I expect identical contributions if the
threads use the same per-event seeds and incoming track numbers.
Separately check all stored collections. Reject the scheduling change
if either comparison differs.

For the larger-threshold timing, assign the partition offset in the
input kernel. That avoids a serial CPU pass through every uploaded
record. Take a copy of the returned counts before issuing a second
asynchronous copy into the same host buffer. The earlier driver read
unchanged fields of that buffer while the second copy could be active.
Recheck the counts and all outputs. I expect a combined saving of at
least 0.2 ms per event against the smaller threshold on the common clock.

### Workload and energy bookkeeping

Use the 128 development events of the Geant4 profile in job 63091925.
Count all charged steps and photon flights, their walked planes,
daughters, energy, sensitive responses, process shares, random draws
and the live stack. For this measurement retain the callbacks of
empty tracks so the stepping action sees the full workload. Record
the populations in the device queues independently. The sum of
wave populations can count deferred photons repeatedly and is not
a step count. Close the energy balance for each submitted batch,
including rest masses and the energy of returned tracks. I expect
the live host stack to differ by more than 20% because the device
processes the shower before Geant4 stacks its daughters. I expect
the total deposited energy and number of charged steps to agree
within 5%. This is a development screen, separate from a new gate.

One boundary case needs explicit treatment. If the navigator asks
Geant4 for help partway through a photon flight, the host must
resume at the last completed boundary. Replaying from the previous
interaction would sample a second free path over already traversed
material. Job 63104775 recorded no such case in the diagnostic
partition. Check the resumed step and count any occurrences.

The first audit build (63105104) used the smaller per-thread packet
buffer of the 16-event bank. In job 63091925 the largest development
event had 9,978,612 charged and photon updates. The largest event
in job 63104132 had 12,272,871. A bank can be smaller than an event
but the allocation could not guarantee room for either full history.
I withdrew pending jobs 63105150 and 63105255. Allocate 33,554,432
packets for the single-worker audit and retain the memory check.

## Independent test of the optimized graph

Take the first 256 events of each even run from 1016 to 1022.
These files are separate from both the first production test and the
development events. Use the serial Geant4 production layout of job
63104132 with one worker per GPU, the enlarged audit graph, the
rate and geometry checks, the full-truth handler and compact callbacks.
Keep the same Geant4 event seeds and upstream input checks.

This gives 1,024 pairs, eight times the first sample. At fixed
simulation variance the expected half-widths are 0.35 times the
previous values. I expect less than ten percent of the quantities
to reach 90% power and the gate to remain unresolved or fail.
Use all 66 individual decisions and the family-wise correction.
Do not pool these events with the earlier candidate. I expect a
complete production clock above one second per event, including
non-EM transport, Geant4 returns and instrumented output. This is
a separate measurement from the device-bank throughput.

### Interrupted flight regression and power estimate

Deliberately interrupt a photon after zero, one, two and three
crossings at the centers of layers in the Geant4 geometry export.
Exercise the packet writer on the CPU. Require the new boundary,
step number, travel time and material placement to match the
geometric walk. This isolates packet encoding from the probability
of an actual fallback.

For the first production gate, project power to the available
102,400-event reference size assuming the observed variance per
pair stays fixed. I expect fewer than half the quantities to reach
90% power at zero shift. Report the paired counts needed for that
power. Keep these projections separate from the observed decisions.

Job 63105524 checked the packet writer in 4,032 layers with four
interruption points in each. All matched the placement, time
of travel, step count and path checks. This is a CPU regression of
the writer on the exported geometry. It does not measure the rate
of real fallbacks.

Job 63105524 used the paired variance from job 63104136. Only
13 of 66 quantities reached 90% projected power at the full reference size. For the absolute relative residual of
charge over momentum, the projected half-width is 0.347%. It would
take about 1.23 million pairs to make the half-width less than 0.1%.
Obtaining 90% power at zero shift would take about 4.08 million. The
per-quantity figures are in `63105524/projection.csv` under the
results directory. The assumption of the same variance is uncertain,
especially in tails measured on just 128 events.

### Host-only change to the callback control

Keep the device library from job 63104853. For histories already
classified as empty, avoid setting up a new navigator before consuming
the completion record. The track still goes through stacking and
receives a number from Geant4. For the other particles reuse the
frame vector between calls. Cache the three EM species pointers
after checking the Geant4 particle table. Keep the same host scoring,
actions, step numbers and random draws. I expect another 10% reduction
in host time. Use the same bank and thread count as the multiworker
control and reject any change to its event output.

### Data inventory

The small records and prediction times are in
`results/gpu-native-2026-12-13`. Job 63105524 produced
`63105524/large.sha256` for 170 files in the Astra directory.
The manifest SHA256 is
`5eaeed18dba98256334e17b48b236fa44d9955feebb2aab83f0a3a5757f0bbb6`.
This covers the flight and charge inputs, standalone executables,
DD4hep libraries, Celeritas outputs and the cleaned ROOT files from
the first production test. The source and build identifiers appear
next to the measurements. The chronology uses UTC author and
committer times from Git and UTC submission and start times from
Slurm. The script checks ancestry of each prediction and requires
both Git times to precede submission.

## Synchronized transfer tests

Job 63104811 gave the following diagnostic clocks across distinct
random streams. It used build 63104809 before the counter snapshot
correction. All 28 preflight comparisons agreed. During delivery
the host could read the counts while a second DMA updated the same
buffer. The counts being read were unchanged. Keep this run as a
diagnostic and use the corrected driver for conclusions.

| Job 63104811 | One A100, ms/event | Four A100s, ms/event | Speedup |
| :--- | ---: | ---: | ---: |
| With hits | 37.26 | 10.32 | 3.61 |
| Without hits | 36.05 | 9.81 | 3.68 |

### Overlapping output and transport

Use a second set of track ends, returns, contributions and cells.
Copy the output of one bank while computing the next. Wait before
reusing a buffer. Keep five banks of host output until their contents
are checked. Time the first upload through the final download for
each group. Use one warm-up and five measured groups. Include filling
and draining the pipeline. I predict a median below 9.3 ms per event
on four GPUs with scoring and transfers, before processing the
hand-backs in Geant4. Each GPU must stay within 32 GB, with at most
ten seconds of latency per bank. Keep the corrected clock as a control.

### Variant records

The files `variants.csv` and `ptxas.csv` in the results directory
link the individual schedules to the build revision and compiler
resource reports. The archive is also under `evolve/` in the Astra
directory. All schedules were proposed by hand. The parent column
records design lineage. The comparison column records the control
in the same executable, including the case where a control checks
repeatability against itself. Zero in the physics-pass column means
there is no passing independent gate.

For example, in build 63104773 the charged sampling kernel used
207 registers per thread and had a 2,128-byte stack frame. The
navigation kernel used 82 registers and had a 48-byte frame.
The compiler reported zero spill loads and stores for both kernels.
This still allows traffic to local memory for the stack.

### Comparing with four host workers per GPU

Job 63104857 used build 63104853 with four worker streams on each
of four 80 GB A100s. The node clock was 354.94 ms per event on
the same repeated bank as Celeritas job 63104018. The Celeritas
run took 120.29 ms on 40 GB A100s. Both used the same Geant4 seeds
and bank assignments. Repeat the comparison within a single
allocation, as in job 63104378, to remove the GPU configuration
difference. I predict the native route will take at least twice
the Celeritas event-loop time. Verify output counts, elapsed time
and per-thread assignments. The initial build from job 63104853
is the fixed native control for this test.

### Reproducibility of the worker comparison

On the first card the first event had 283,236 contributions in
job 63104857. Job 63104859 recorded 284,604. The check already fails
on that event. Both loaded the stock DD4hep from the image.
The [seeding study](reproducibility.md) shows that wrapper seeds
alone do not guarantee the same Geant4 stream across worker counts.
The bank path needs its own check. The full production gate uses
the patched stack.

I withdrew the pending stock follow-up jobs 63105786 and 63105791.
Repeat with the production DD4hep seeding patch and Geant4 build
from job 63104132. Run the original native route on one and four
threads per GPU, the host-only change on four, and the Celeritas
control on four. Keep the same node, file order and seeds.
I predict that the native worker comparison will recover identical
event records with the patch. Require independent bitwise checks for
both worker count and host-only optimization. If either fails, report
the difference and discard the change.

The stock serial wrapper in job 63104859 failed after all four
workers completed. I edited the shared launcher during execution,
which caused a shell parse error after the worker loop. Each log
has a successful exit for 24 events. Applying the clock reader to
the completed files gives 1,122.08 ms per event. I retained the
files for diagnosis. Job 63106059 replaces the cancelled dependent
comparison 63104869.

## Testing the residual tungsten shift

The tungsten path result in job 63102402 is close to the acceptance
limit and its interval excludes zero in the development sample.
Test how much of this difference comes from the device draws.
Use a CPU build of the same conditional model and the same inputs
as job 63102402. Check the original Philox keys first. Compare with
an ensemble of independent keys on the same 16 events. Preserve
the depths and rate bounds carried into each recorded step. Split
by steps starting on a boundary, new tracks and other steps.
I expect the original means to reproduce to within 0.001% and
the ensemble path difference to be smaller than 0.05%. Estimate
the uncertainty across generator events separately from the spread
across keys. Repetitions of one state are not independent Geant4
reference events.

Job 63106059 found different event records and different numbers of
contributions in all 96 assignments of the stock thread comparison.
Reject that comparison as evidence of unchanged physics. The raw-file
manifest is `63106059/large.sha256`, with SHA256
`d3b579a0a0574ac7f8adc19f7a540bf077b5f0e2543b0bb00734246c5deca995`.

Job 63106155 failed to compile. Job 63106195 caught my incorrect
assumption that the worker file number equaled the event number.
Job 63106267 verified the permutation and used the event number
in each recorded state. This is also how job 63102402 keyed its
original GPU replay. The CPU implementation reproduced the mean
Geant4 and GPU paths from that job within 1e-10% with the original
keys. It measured 3,709,512 accepted records and excluded the same
16,658 fallback requests.

| Job 63106267, tungsten electrons from 1 to 10 MeV | Original shift (%) | Ensemble shift (%) | Two event standard errors (%) |
| :--- | ---: | ---: | ---: |
| All | +0.09377 | +0.02932 | 0.04729 |
| Started on a boundary | +0.02996 | +0.03838 | 0.05622 |
| First step inside | +0.15052 | +0.05970 | 0.08412 |
| Continuing inside | +0.07758 | +0.01982 | 0.05250 |

The standard deviation of the shift across the 64 new streams was
0.02321 percentage points. The Monte Carlo uncertainty on their
mean was 0.00290 percentage points in job 63106267. Uncertainty
from the small Geant4 sample was larger. The original draw gave
a larger shift than any of the replications. The ensemble interval
for the full group includes zero. It cannot exclude shifts over
0.1% for the first interior step.

## Direct hit readback

The live files checked in job 63104136 were generated by re-evaluating
the scoring function on the host from GPU step records. They verify
the DD4hep callback output, but they do not independently check the
actual contribution array in device memory. The standalone checks
use that array directly.

Give each recorded hit a link from its generating packet. Transfer
the actual device records and match each exactly once to a played
step. Keep Geant4's track identity for the final output. Require
identical cell, time, deposit, center, step and pre-remapping track
key. Check the resulting contribution files against the EDM4hep
collections. I predict zero changed cells on four development
events, with no unmatched device records. Repeat the test on the
development workload if the smoke test succeeds.

## Conditional photon process check

To separate process selection from the sampled free path, use the
energy and final material of each recorded Geant4 photon interaction
from job 63103922. Evaluate the candidate process probabilities at
that point and sum them instead of drawing a new process. Exclude
censored flights. Compare Geant4 counts with their expectations by
event and by energy band. I expect photoelectric and Compton totals
within 0.1% of the expected counts. I also expect no unsupported
interaction and no predicted muon-pair rate for this physics list.
Use the dispersions across events. The sum of the Bernoulli
variances is a separate conditional diagnostic. These are development
records and cannot count toward the independent gate.

Job 63106469 evaluated all 11,167,829 recorded interactions. None
had an observed outcome assigned zero probability. The table uses
the Geant4 count as denominator and the dispersion of paired event
differences for the half-width. The muon-pair expectation was zero.

| Job 63106469 | Geant4 count | Candidate expectation | Difference (%) | Two standard errors (%) |
| :--- | ---: | ---: | ---: | ---: |
| Rayleigh | 577,717 | 577,696.5 | −0.0036 | 0.1804 |
| Photoelectric | 4,232,009 | 4,230,914.6 | −0.0259 | 0.0533 |
| Compton | 5,923,413 | 5,924,662.8 | +0.0211 | 0.0300 |
| Pair production | 432,562 | 432,412.7 | −0.0345 | 0.1614 |
| Photonuclear | 2,128 | 2,142.4 | +0.6767 | 4.6357 |

This checks relative process rates at the recorded interactions.
It does not test outgoing spectra or shower propagation.

## Sharing GPU workspaces

Allocate four GPU workspaces per process. Give a CPU worker exclusive
use of one during transport and return it to the pool when the
download is complete. The worker retains its own packet and daughter
vectors until Geant4 finishes the callbacks. This permits more CPU
workers without multiplying the GPU allocation by the number of
threads. Keep the limit of 32 GB per card.

Try four and sixteen threads per A100 using the patched DD4hep
configuration and identical event assignments. Compare all output
fields to the unpooled control. I predict at least a factor of
two in full event-loop throughput at sixteen threads relative to
four, and no event changes. The higher concurrency has only 24
events per process and a substantial fill cost. Report the complete
interval and the distribution across workers. Keep the comparison
to Celeritas at matched concurrency separate.

For this higher-concurrency test also run Celeritas on the same
node with sixteen threads per GPU, using the same bank, Geant4
seeds and Celeritas settings as the four-thread comparison. I
expect the native calculation to remain slower. The measured
quantity is the complete event loop across 96 assignments. Do
not infer a steady-state rate from the small number of events
per thread. Verify Geant4 particle, hit and link identity between
the native controls independently of the external comparison.

### Complete birth records for the bank

Job 63104775 transferred end states and returns. While the end
records identify the parent and root of each secondary, they do
not contain its initial momentum. The live Geant4 path also receives
daughter records. For the bank test add the initial position,
time, energy, direction, polarization, weight, placement, parent
step and ordinal to each secondary identity. Include final direction
and polarization with each end. Transfer these data even with
scoring off. Verify birth records by identity, link every device
birth to its parent in the same event, and match every hit to
a track. The upstream generator record and DD4hep truth selection
are still outside this bank test.

I predict less than 15% additional time with overlapping copies.
Use the same group and latency protocol and compare with a serial
download control. Check memory including the second output set.
Discard the variant if any birth is missing, duplicated or changed.

## Applying the live charged selection to the step A records

Use the 112 events of job 63087865 as a regression sample. The
earlier attribution in job 63090822 used later recorded mean free
paths as an intervention. Check the deployed rule instead. Rebuild
the interaction bounds from prior states in the record, use only
the current and earlier states to advance, and compare with a
control clearing the bremsstrahlung bound on each step. Build the
same charged algorithm and indexed navigator for the CPU. Use the
original selection of tungsten electrons near the boundary and
four sets of Philox draws. I predict less than 0.05% shift with
rate reuse, over 0.1% without reuse and zero lost moving boundary
steps. Check every available next placement for those steps. This
sample was already used for diagnosis and is separate from the
independent shower test.

## Conditional photon final states

In job 63106469 I checked the probability of choosing each process.
Now hold the chosen Geant4 EM process, material, energy and direction
fixed and sample its final state eight times in a CPU build of
the same implementation. Use the interaction records of job 63085096.
Check the actual placement against the material mapping. Include
the recorded Geant4 secondaries before stacking. Count removed
electrons and their energy on the model side without disabling
the approved drop. Compare electron angles only above the drop
threshold. Exclude photonuclear requests, which are resolved on the
host, from this conditional test.

I expect the emitted multiplicities to agree within 0.1%.
I expect the photoelectric deposit and the mean Compton energy
fraction to agree within two event standard errors. Compare angles
and the energy carried by daughters as additional diagnostics.
Keep the event as the unit of uncertainty. These measurements
do not replace any part of the independent physics gate.

## A larger set of distinct generator events

Use the same golden file as jobs 63085096 and 63087865. Their
input ranges are adjacent. Reconstruct the first sixteen events
independently from the track and walk records. Require identical
bytes to job 63103922 before adding the next 112 events. Match the
first entries to their true pre-walk positions by event, track and
step. Check the combined number of roots against the Geant4
counters and verify the event and track keys.

I predict 5,181,324 roots from the two CPU records. The larger
sample should cost more per event. The charged count in job
63087865 averaged 2.57 million per event. Job 63085096 averaged
2.04 million. I expect over 9.3 ms per event for the combined
sample even before Geant4 handles returns. Measure one full pass
over 128 different generator events, warm up once, and repeat five
times on the same inputs. Report the actual node interval, maximum
bank latency, hit and hand-back counts, and whether each output
agrees with the unoptimized schedule. Keep the same 32 GB per
device and ten second bank limits. Use ordered groups of eight
events per GPU, four groups per card. Compare native and external
event loops on the same larger bank as a separate check.

### Rejection before running the larger production gate

Job 63107126 reconstructed 5,181,324 roots from the two input files.
It restored 10,702 entries in the first part and 91,845 in the second.
The first part was byte-identical to the bank of job 63103922.
The file `p3-golden-63107126/roots.bin` under the Astra directory
has SHA256 `c0ccf2e52dbc498003d296b393a92e761b404e9bebde9b1a0827714c4f1e0f53`.

Job 63107032 exposed an angular error in the first photon sampler.
Every one of 11,165,701 EM interactions matched its recorded material.
I summed one minus the cosine of the angle from the incident photon
for electrons with kinetic energy at least 0.3 MeV. The relative
difference for photoelectrons was +9.094% with two standard errors
of 0.221%. Photoelectric multiplicity agreed, and the mean deposit
shift was +0.027% with a half-width of 0.055%. Rate checks alone
could not have found the angular error.

The configured Geant4 Livermore model calls the Sauter-Gavrila
angular distribution with the incident photon. The distribution
uses its energy. I supplied the emitted electron kinetic energy
to the G4HepEm angular sampler. This subtracts the binding energy
before calculating the angular distribution and spreads the
photoelectrons too widely.

I rejected that candidate and withdrew the pending measurements,
including production jobs 63105395 and 63105403, before allocation.
Their 1,024 events remain untouched. The earlier timings are
engineering controls only.

### Correction and repetition plan

Use the photon energy for the angular sampler with the same floor
and forward limit as the initialized Geant4 distribution. Retain
the actual kinetic energy for transport and the drop. Repeat job
63107032 with the same streams. I expect the photoelectron shift
to be under 0.25% and the original multiplicities and energy
deposits to be unchanged.

For the corrected executable repeat the direct hit audit, work
comparison, common clock, pipeline with ancestry and same-node
Celeritas control using the thresholds, configurations and cost
predictions above. Use the reserved independent sample only after
the direct readout screen. The expected power and acceptance
criteria remain those of the original independent test plan.

### Measuring the angular correction

Job 63107184 repeated the conditional test of job 63107032.
The angular shift became +0.306% with a two-standard-error
half-width of 0.186%. This missed my 0.25% forecast. I withheld
GPU measurements and withdrew jobs 63107227 and 63107229 before
allocation. The photoelectric deposit and multiplicity estimates
did not change.

The forecast alone cannot determine whether the sampling laws
agree. Use the same uniforms in the installed Geant4 angular
generator and in the CPU build of the corrected photon code.
Compare draw counts and outgoing unit vectors at the recorded
energies and directions. I expect equal draw counts and maximum
absolute component error below 1e-9. Also compare the recorded
angular sum against a fresh sample from the installed generator,
using the actual recorded secondary energies for the selection.
This distinguishes a difference between generators from a
fluctuation of the original Geant4 sample. The independent
downstream rule remains unchanged.

### Near-boundary result with no future information

Job 63106818 stopped at a placement check. The recorder stores
candidate next volumes outside the calorimeter in its placement file.
Job 63106912 kept the material and placement check on every
incoming record and allowed external next volumes. It read
287,650,722 charged records over 112 events. The CPU build used the
same indexed navigator and charged step as the new engine.

| Job 63106912, moving zero-length boundary steps | Count |
| :--- | ---: |
| Recorded | 987,090 |
| Committed with no change in energy, time or position | 978,509 |
| Handed back to Geant4 before sampling | 8,581 |
| Available destinations checked | 977,444 |
| Wrong destinations | 0 |

Job 63106912 found 14,272,554 states in the original near-boundary
tungsten selection. It excluded the same 75,903 hand-backs on
both sides. Averaging four sets of draws gave the following
paired true-length comparison.

| Job 63106912 | Shift (%) | Two event standard errors (%) |
| :--- | ---: | ---: |
| Rebuild the bound on each step | +0.17053 | 0.02355 |
| Retain the bound as in Geant4 | −0.00000068 | 0.02343 |

The shift is consistent with zero after the correction. The new
calculation reproduces the earlier explanation using only the
history available during transport. It does not use the recorded
next mean free path to set a proposal.

Job 63107284 linked the installed Geant4 11.3.2 angular distribution.
With identical uniform draws it agreed with the CPU build of the
corrected sampler on 1,467,862 emitted photoelectrons. The largest
difference in a direction component was 2.232e-14. The number
of uniforms consumed always agreed. With the original recorded
secondary selection and 32 fresh sets of draws, Geant4 itself gave
a +0.247% difference against the recorded angular sum, with two
event standard errors of 0.205%. This supports interpreting the
residual as sampling variation. It does not turn the forecast into
a pass or establish agreement on shower observables.

I used the coupled comparison to release corrected GPU tests.
Jobs 63107208 and 63107212 built the live and standalone versions
from the corrected source. The check also verifies that all the
other entries of the conditional final-state table were unchanged.

## First corrected node timings

In job 63107372 all 28 identity checks and every timing pass at
the 262,144 threshold completed. It used four 40 GB A100s and
build 63107212. The first half of the job is usable. The launcher
failed while setting up the second half because it created a
directory relative to the first output directory. I kept the first
measurements and repeated both configurations in job 63107445.

| Job 63107372 | One A100, ms/event | Four A100s, ms/event | Throughput ratio |
| :--- | ---: | ---: | ---: |
| With hits | 36.10 | 10.13 | 3.56 |
| Without hits | 34.89 | 9.59 | 3.64 |

The clock includes input, output and hand-back records, with
different random streams on each card. It stops before host processing.
This path does not transfer full secondary birth kinematics.

The first paired-engine launch, job 63107364, failed mounting
the data directory before either simulation. I corrected the site
path and used job 63107414 for the new comparison.

### Alternate buffer correction

Job 63107377 rejected the overlapping implementation in preflight.
The first 28 graph comparisons agreed. The second output slot
then had 28 record differences on rank zero. The graph for that
slot wrote its returns to the second buffer. The input kernel
still sent returns from particles outside the recorded geometry
to the first buffer. The mismatch would also allow writes to
a bank being copied to the CPU.

Route the input kernel through the same output slot as the graph.
Count the initial location requests independently and require exact
agreement of both output buffers. I expect all differences to
disappear. I withdrew the pending job 63107419 which shared this
code. No timing from the rejected version is used. Keep the
original clock, ancestry and distinct-event predictions.

## Larger bank through both engines

Use job 63107126's 128 distinct events, in file order. Assign
32 events to each GPU and four Geant4 workers per GPU. Give
the native workers two shared workspaces per GPU with enough
capacity for the longer events. Use the corrected model of
job 63107184. Preserve the patched Geant4 configuration, bank
reader, seeds, field and Celeritas settings of job 63107414.
Compare the full interval and publish counts by worker. I
expect the native route to take above 250 ms per event and
remain slower than Celeritas. This timing has the same
physics coverage limitations as the smaller comparison.

### Synchronized repeat with corrected output paths

Job 63107445 repeated the node measurements on four 40 GB A100s.
All 56 preflight checks matched across the two runs. Each card
reported at most 10.01 GB allocated before the calculation.
The larger threshold alone did not bring the full delivery interval
inside the allowance.

| Job 63107445 | Hits | One A100, ms/event | Four A100s, ms/event | Speedup |
| :--- | :--- | ---: | ---: | ---: |
| 262,144 | On | 36.10 | 10.14 | 3.56 |
| 262,144 | Off | 34.88 | 9.60 | 3.63 |
| 524,288 | On | 36.01 | 10.12 | 3.56 |
| 524,288 | Off | 34.85 | 9.60 | 3.63 |

The reported medians include every input and return record and
the final download. The five measured four-device intervals with
scoring at the larger threshold ranged from 10.10 to 10.13 ms
per event in job 63107445. No Geant4 processing of the returned
records is included.

### Direct hit and workload results

Job 63107348 used the readout build of job 63107208, with all
callbacks enabled for the workload counters. Job 63107353 used
the same development events as Geant4 profile 63091925. The
G4 tracking stack, callbacks and process shares include the work
that remained on the host. Device draws count the sampled flights.
A deferred photon can appear in several device populations. Those
counts are neither steps nor the host's urgent stack.

| Job 63107353, mean per event | Geant4 | Native | Difference (%) | Two standard errors (%) |
| :--- | ---: | ---: | ---: | ---: |
| Charged steps | 2,685,612 | 2,719,516 | +1.262 | 1.428 |
| Photon callbacks | 1,303,710 | 988,226 | −24.199 | 1.908 |
| Walked planes | 4,858,818 | 5,248,926 | +8.029 | 2.709 |
| Photon callbacks plus planes | 6,162,528 | 6,237,152 | +1.211 | 1.734 |
| Sensitive deposits | 223,057 | 226,376 | +1.488 | 1.847 |
| Visible energy (MeV) | 17,960 | 18,159 | +1.109 | 1.245 |
| Total deposited energy (MeV) | 776,850 | 782,561 | +0.735 | 1.083 |
| Recorded secondaries | 1,335,752 | 823,413 | −38.356 | 0.788 |
| Secondaries before the electron drop | 1,335,752 | 1,341,995 | +0.467 | 1.113 |

Job 63107353 failed the workload test. Only 24 of 38 comparisons
were within 20%.
All ten live-stack checkpoints failed. So did the photon callback
count, transportation share, photon draws per callback and recorded
secondary count. Combining a flight across several planes reduces
the number of photon callbacks. The device removes electrons before
the host stepping action, whereas Geant4 counts them before stacking.
Including those electrons reconciles the count. The original
workload decision still fails.

Job 63107348 formed 63,750 GPU waves with at most 137,158 queued
tracks. The largest local energy residual was 2.91e-11 MeV.
There were 820,353 fallbacks, 2,158,738 exits and 1,768,640
re-entries. No interrupted photon flight was observed.

The direct check matched each GPU hit to one step before the host
assigned its final track identity. Job 63107353 found all 28,196,743
contributions in the EDM4hep files of 128 distinct events. The time
window, cell sums and link checks passed on all stored copies. The
serial files contained a second copy of each event. The readback
first checked the copies by collection and counted each event once.
The manifest `63107353/large.sha256` under the results directory
has SHA256 `9fa25356485c01bacc2508677f354c51c03fa7e5ad61f7fb999229aec8b4e1bf`.

## Matched Celeritas test with the corrected photon model

Job 63107414 used the same four 40 GB A100s, Geant4 installation,
DD4hep seeding patch, event order and repeated bank for all six
layouts. The clock spans the earliest event begin and the last
end, including the initial events. Every simulation ran 24 events
per process, totaling 96 assignments across four processes. With
sixteen workers per card each thread processed only one or two
events. These are short event-loop measurements.

| Job 63107414 | CPU workers per card | ms/event on four A100s |
| :--- | ---: | ---: |
| Native, dedicated workspace | 1 | 858.34 |
| Native, dedicated workspaces | 4 | 270.29 |
| Native, shared workspaces | 4 | 260.24 |
| Celeritas | 4 | 98.52 |
| Native, shared workspaces | 16 | 126.36 |
| Celeritas | 16 | 84.55 |

Celeritas was faster at both matched worker counts. The high
concurrency native run used four independent CUDA workspaces in
each process. Its CPU workers retained their own downloaded
records while the next bank ran. Native times include writing
the extra contribution files for verification. Celeritas used its
standard physics coverage, as in job 63104018. Neither the bank
nor the comparison establishes downstream physics acceptance.

### Submitting the next graph before the previous download

In the first executable in job 63107504, the two output slots
each returned 28 initial location requests per partition and the
preflight checks matched. Serial delivery took 10.193 ms per event.
With separate streams it took 10.187 ms. This missed the prediction.

Try a different submission order. Save the counts and submit the
next input and graph before enqueueing the previous download.
Issue the count transfer for the new graph last. Measure the
time between the start of one bank and completion of the previous
copy on the device as well as the node clock. A positive time in
which both are in flight is necessary for a gain. I expect at
least 50 ms of overlap per pair of adjacent banks, and below
9.3 ms per event on four GPUs for the repeated input with scoring
and transfers. Repeat with complete birth records and on the
128 distinct generator events. Recheck all output and ancestry.

## Parallel production check

Job 63107416 found all 96 events identical in each native comparison
with the production seeding patch in job 63107414. This includes
moving from one to four workers, sharing GPU workspaces and moving
from four to sixteen workers. The comparison includes every stored
collection except the event time stamp, plus a byte comparison of
the original contribution files.

Before considering more workers for the full event gate, test the
same 128 development events as job 63107348. Keep the direct
GPU hit checks. Compare a four-thread version sharing one enlarged
workspace per card against the serial version, with the empty
callbacks omitted as planned for production. Require identical
particles, hits, links and raw contributions. Check that the
multithreaded output can be reordered by the original HepMC
event numbers without losing or duplicating any event.

I predict a full development loop below 1.0 s per event across
the four cards. If it passes the identity test and the measured
time leaves enough margin for a 30 minute allocation, use this
layout in GPU debug if the longer serial job is still pending.
Keep exactly the reserved 1,024 inputs and Geant4 seeds. Run the
production sample once only. The independent acceptance rule is
unchanged.

### Corrected transfer and genealogy results

Job 63107504 used build 63107502. Both output slots returned
28 initial location requests in each partition. All 36 checks
in each executable agreed with the corresponding control. Each
reported clock includes the last transfer of a five-bank group.
The banks repeat the same set of 16 generator events. The four
cards have separate random streams.

| Job 63107504, ms/event | One GPU | Four GPUs | Four GPUs, no hits | Speedup with hits |
| :--- | ---: | ---: | ---: | ---: |
| End and return records | 36.59 | 10.19 | 9.69 | 3.59 |
| Also births and final directions | 41.40 | 11.51 | 11.12 | 3.60 |

Job 63107511 used all 128 different generator events from job
63107126. The work on each card came from four disjoint groups of
eight events. No event from one card ran on another card. The
largest memory check gave 22.97 GB. The maximum measured bank
latency was 657.17 ms in the overlapping configuration with hits.
All 72 preflight comparisons matched.

| Job 63107511 | Median ms/event | Minimum | Maximum |
| :--- | ---: | ---: | ---: |
| Serial transfers | 18.62 | 18.61 | 18.63 |
| Separate streams | 18.63 | 18.61 | 18.63 |
| Separate streams without scoring | 18.06 | 18.02 | 18.07 |

Job 63107511 returned 90,861,884 end records and 2,223,547 requests
for host processing. There were 25,163,807 contributions in
2,976,590 cells. At this batch size and with this sample the
cost up to delivery alone exceeds the full allowance. The change
in event mix and the difference in batch size both matter. These
measurements do not isolate one of those effects.

Job 63107416 stored the identity results under `63107416/` in
the results directory. The four files for each comparison list
the checks on the particle, link, hit and other collections.

| Comparison in job 63107416 | Manifest | SHA256 |
| :--- | :--- | :--- |
| Worker count and seeder | `seeds/large.sha256` | `9bddc4c0c31527922562ca6b65c528b05fb400a409dcf6bc9b8dfd667e9388c2` |
| Workspace sharing | `worker/large.sha256` | `7b5c85f001b1ad4649ac8e6cb7d1bd9097407483c88e4264c21c9bf64404b776` |
| Sixteen workers | `host/large.sha256` | `027650f99d0d520c18a70242e202f8d998d8788cfc8311d29a90c58628f16393` |

The external file hashes in the same directory are in
`external.sha256` and `external16.sha256`.

## Diagnosing the larger live bank

All four Celeritas workers in job 63107609 completed. Three
native workers completed. The fourth stopped with a missing
calorimeter placement. I withheld the production run. No native
rate is available from that comparison.

At the original failure point, check whether Geant4 gives a
daughter born at a boundary a starting volume outside the graph.
Record the actual position, incoming direction, birth volume,
initial touchable and first packet. Use the same device library
and event assignments. I expect the new daughter to be on a
surface with no material step completed. If this happens, require
Geant4 to transport that case at birth instead of applying a
sequence in the wrong volume.

### Preventing copies in opposite directions from competing

Job 63107708 recorded overlapping banks in the first executable,
yet in measured repeat zero on rank zero the upload duration
increased from about 11 ms to over 100 ms on the middle banks.
Test a dependency from the previous output stream to the event
after the new upload. This permits the previous download to run
during the next compute interval instead of the next upload.
I predict less than 20 ms upload time and less than 9.3 ms per
event through host delivery on the small output format. Repeat
with full birth records and the disjoint input. Keep the complete
timing interval and all preflight checks.

### Initial location at a surface

Trace job 63107896 reproduced the exception in event three of
worker three. The daughter photon from annihilation pointed out
of the calorimeter. Geant4 put it in the world volume. The
independent location on the export also returned outside. Its
GPU packet held a zero-length exit from the inner face at
1,250 mm, with no subsequent packet. The callback reader tried
to turn the world position into a calorimeter input.

Keep the original GPU binary. For a photon already outside in
Geant4, require exactly one transportation packet, a zero path
and exit, no deposit or child, and the same position, direction,
time and energy. Have Geant4 start in the volume it located.
Count this case separately. Reject other outside mismatches.
I expect the large bank to complete and the 128 full development
events to be unchanged. Repeat the larger Celeritas control
and the full-event identity check before using the new reader
on the reserved production inputs.

Job 63107759 completed the full development events with the shared
workspace. The event-loop interval fell from 2,179.98 ms per event
with the serial diagnostic in job 63107348 to 542.35 ms. Job 63107770
found all 128 events and all contribution files identical. The
reference kept all callbacks, while the four-worker version suppressed
empty ones. These measurements change both factors together.

At the rate of job 63107759, 1,024 events would take about 555 s
plus setup. Use GPU debug with a 30-minute limit for the parallel
version. Replace the held serial production job and its dependent
comparison. Require the surface fix to pass the repeated larger
bank and development checks first. Keep the exact production
files, Geant4 seeds, Philox keys and reference selection committed
in `81fcc418`. Sort the output by the generator file order and
check every collection before and after sorting.

## Event grouping with complete ancestry

Job 63107708 reduced the time with complete output on the larger
sample from 18.58 to 16.41 ms per event by changing the submission
order. This still left time idle at barriers between different
amounts of work on each GPU. Try two groups of sixteen distinct
events on each GPU. Test the original order and balance the
groups using only the incident energies. Order events by decreasing
incident energy and give each event to the non-full group with
least energy so far. Keep event keys unchanged. This affects
scheduling alone.

I predict that the least costly grouping will take less than 15 ms
per event through delivery with all birth records. State the cost
to form the groups separately. Use the same 128 events, five
warm passes, memory limit and ancestry checks as job 63107511.
Check the counts and per-event contributions across the two
groupings and compare every record against the control for its
own partition. A difference in the shower disqualifies a schedule.

### Readback of the larger paired-engine files

Job 63107968 completed both engines with all 128 bank events.
Check the stored run and event IDs and particle, cell and
contribution counts against each worker's readout log. For the
native workers, look up each stored contribution file by event
number, since multiple workers write in completion order. I
expect unchanged counts in the file and no missing native
contribution. The log already indicates different particle
multiplicities between the engines. This is a timing control
with different truth coverage.

### Result of the surface correction

In job 63107896 the photon on the inner surface was track
1,002,196 from parent 950,139. The trace in
`63107896/changes.txt` includes the position, angle, both location
decisions, first packet and path. Job 63107964 rebuilt only the
CPU readers. A byte comparison against their original device
libraries passed. Job 63107968 then completed all 128 distinct
events from job 63107126 through both engines.

| Job 63107968 on four 80 GB A100s | Event-loop ms/event | Particles written | Contributions written |
| :--- | ---: | ---: | ---: |
| Native | 314.78 | 503,386 | 26,952,238 |
| Celeritas | 147.47 | 98,865 | 26,704,204 |

The totals are from each worker's readout log. Each engine had
four host threads per GPU. Both read the same Geant4 particles
from the bank. The output multiplicities differ, so these are
times for different coverage of physics and truth. The comparison
does not imply equivalent output or equal work.

## Results with opposite copy directions separated

In job 63107919 I let each input transfer finish before the prior
output used the copy stream. The two slots agreed with the
reference. There were 36 preflight comparisons in each repeated
bank executable and 72 in the distinct-event executable.

| Four A100s, median ms/event | Original order, job 63107504 or 63107511 | Early submission, job 63107708 | Delay download, job 63107919 |
| :--- | ---: | ---: | ---: |
| Repeated input, end states and hits | 10.19 | 10.03 | 8.83 |
| Repeated input, including birth records | 11.51 | 10.08 | 9.06 |
| Distinct input, including birth records | 18.63 | 16.41 | 15.13 |

For the first format job 63107708 increased the median intermediate
upload time to 106.62 ms. Job 63107919 brought it down to 13.25 ms,
with 121.59 ms of overlap between adjacent banks. These intervals
come from events on the same card and describe one bank transition.
They are not wall times per event. The four-card wall times above
include the final download. The repeated and distinct inputs differ
in both batch size and event mix. No row includes resolving a return
request in Geant4.

Job 63108188 verified the two sets of written counts for job 63107968
from the saved files. It also matched 26,176,623 native contributions
by cell, energy and time. The bank check uses host scores from GPU
step records. The full development comparison in job 63107353 checked
device scores directly. The checksum file `63108188/large.sha256`
has SHA256 `930f5eeef4bd8c0e2486d72432fa3b8a971463b0db0a6c195c3353557b1b5ffe`.

## Independent GPU submission threads

In the first measured repeat of the ordered, larger groups in job
63108094, time between the compute and score markers varied from
6 to 133 ms. Each host wait for one card can leave the next one
idle. Give each GPU a CPU submission thread. Before reusing either
output slot, wait for its copy and check its hit digest. Retain
the event-energy grouping and all output fields. Compare a single
pass over the 128 events to a continuous group of five passes,
including the first upload and last download. Count only 128
distinct events.

I predict 11 to 13 ms per event for the continuous group, faster
than the single pass but above the allowance with full birth
records. Time from the start of the first worker to completion of
the last, including slot handover. Keep the previous memory,
latency, cell sum, closure and ancestry checks. The CPU checks
on the timed path add work and cannot be subtracted.

### Grouping results

Job 63108094 used build 63108086 on four 40 GB A100s. For the
second pass I assigned each event to a group according to its
initial energy, preserving its random key. Every one of the
25,163,807 contribution records matched byte for byte across
the groupings. The preflight also checked all track ends, returns
and secondary birth records against the control for each group.

| Job 63108094, 128 distinct events | Original order | Balanced |
| :--- | ---: | ---: |
| Serial transfers, ms/event | 16.37 | 15.39 |
| Overlapped transfers, ms/event | 14.12 | 12.80 |
| Overlapped without hits, ms/event | 13.74 | 12.47 |
| Maximum bank latency with hits and overlap, ms | 1,087.90 | 1,006.08 |
| Assignment and packing per 128 events, ms | 253.63 | 255.68 |

These are delivery rates after input packing. The method uses
the sum of kinetic and rest energy at entry. It never uses the
recorded shower outcome. Charged and photon counts were unchanged.
The improved rate still exceeds the allowance before resolution
of returns.

### Corrected development validation

All four Geant4 workers completed in job 63107979. The wrapper
failed because four device summaries appeared at the end of
another thread's occupancy output. They each contained the
complete counters. I changed the parser to require unique
event keys and complete summaries wherever they appear on
the line. Job 63108297 verified all 128 keys, all EDM4hep
collections and each contribution file against job 63107348.
The manifest `63108297/large.sha256` has SHA256
`f1da7a3fb52f67240202165e8ba7887ac020359b2bf2c0cdacbdec54076cb312`.
The original dependent jobs had no allocation. The replacement
production and comparison are jobs 63108307 and 63108309.

## A dedicated charged kernel for dense waves

The general charged kernel in build 63108086 used 208 registers
per thread. With a dense queue the navigator has already produced
the distance, destination and safety. Use a kernel with no
relocation fallback inside the sampling call for those waves.
The navigator still performs all the original checks. Keep the
current kernel for the tail. Compare a version with two resident
blocks requested at compile time with one requesting three. Record
registers and any spill instructions. Use exactly the same full
identity check and reject a candidate on any discrepancy. I
predict a reduction of at least 5% in the five-pass interval for
one of the variants against the generic control.

## Lossless transmission of inherited fields

In job 63108094 the median full bank latency with the new grouping
was 985 ms. Cut output volume by transmitting the child track key
and the parent slot once at birth, a slot reference at the end and
a separate vector only for nonzero polarization. Reconstruct
inherited fields from the initial state and the birth sequence.
Transmit prompt returns and deposits without this encoding.
Keep every stored energy, coordinate and direction at its original
precision.

Compare both formats in one executable on the balanced 128 events.
Recover all birth and terminal fields on the CPU before measuring.
Require bit equality, including signs of zero, plus identical
contributions and the original graph checks. I expect at least
25% fewer bytes in the combined birth and end records. I predict
a saving in the single pass. The steady rate may not improve if
transport already hides the copy. Record the cost of the wire
format separately from CPU reconstruction.

## Large bank at full worker concurrency

The bank of job 63107126 has enough assignments for two events
per Geant4 worker at sixteen workers per GPU. Repeat the job
63107968 comparison on this layout with the same two native
workspaces per card. Also try the host-only optimization of
skipping initial navigation for an already transported empty
track, with the same GPU binary. Compare the two native outputs
with each other and with job 63107968. Require all 128 events
and every contribution file to agree. I expect the native clock
to fall below 175 ms per event and the host change to save at
least 5% at this concurrency. Keep the same Celeritas settings
and compare on the same physical node.

## Supplying the original bank records

Job 63108094 spent 255.68 ms grouping and packing the input on
the CPU before the transport clock. The source record has 80 bytes.
Expanding it on the host before transfer copies the representation
of an active track, including state initialized identically for
every new track. Test dispatch directly from the original bank.
Compute the same energy ordering on the unexpanded events. Assign
each record exactly once. Check every field of the expanded track
on the device against the CPU version before transport, then
check full histories and contributions against the serial control.

I predict a reduction of at least half in the time preparing
the host groups, and less than 10 ms per card to upload a group
of sixteen events. Test the cost on the 128 distinct inputs and
include the expense of grouping, separate from reading the bank
from disk. Keep the same fields on output.

### Additional retained artifacts

Job 63108697 recorded the sizes and SHA256 checksums of 217
additional files in the Astra directory, including the corrected
service libraries, binaries and diagnostic output. The manifest
`63108697/retained.sha256` has SHA256
`f762213df712e37852d55033f25619b5a600c0eea319c6904c005b2109ce0f76`.

## Additional checks on photon samplers

Job 63107284 isolated the photoelectron correction with shared
random draws. Test the corresponding calls for scattered photons
and pair directions. For Compton interactions feed the same
incident energy, direction and uniforms to the installed Geant4
Klein-Nishina model and the CPU build of the candidate. For pair
production hold the two sampled kinetic energies fixed and compare
with Geant4's Modified Tsai distribution. Use job 63103922 for the
initial states and final material. Do not change the physics lists
or detector cuts.

I expect equal consumption of uniforms on the recorded sample.
Report the maximum and mean absolute direction component error,
large outliers and the maximum absolute relative energy error.
The pair angular library uses a rounded mixture coefficient, so
I expect small finite differences even on identical draws. This
is an implementation check. It does not test the pair energy law,
detector propagation or the downstream gate.

## Thirty-two distinct events per GPU

The larger set in job 63108094 had 90,861,884 end records.
Use the same energy grouping but combine each card's two
16-event banks into one. Reuse the preflight reference storage
as the second output slot during timing. Compare the two slots
against each other before starting, without aliasing the two
sides of the comparison. Use a 32 GB device limit and reject
overflow. Each transfer must include every birth and end.

I predict that the larger banks will reduce the share of small
waves but increase the initial copy latency. Measure one and
five passes over the 128 distinct inputs and use the same keyed
checks, latency bound and five measured repetitions. My estimate
is 10 to 13 ms per event for the five-pass rate on four cards.
This would still miss the target.

Job 63108759 linked Geant4 11.3.2 and tested the CPU build of the
candidate on the same random draws. The calls used the incident
energy and direction of every recorded Compton and pair interaction.
There were no differences in draw count. Compton stopping decisions
matched, and the maximum scattered energy difference divided by the
incident energy was 3.58e-16.

| Job 63108759 | Vectors | Mean maximum component error per vector | Maximum error |
| :--- | ---: | ---: | ---: |
| Scattered photons | 5,923,413 | 7.20e-18 | 2.71e-13 |
| Pair daughters | 865,124 | 8.83e-11 | 5.10e-8 |

For the 432,562 pair interactions I used the same daughter energies in
both implementations. The rounded mixture coefficient in the
G4HepEm angular sampler permits finite differences. These tests do
not measure how accurately the energy is shared between the two
particles.

### GPU use in the balanced run

Job 63108094 used at most 23.04 GB per GPU in the balanced layout.
Within the timed groups the sum of the compute intervals divided by
the four-card wall capacity was 76.2%. The copy intervals were
41.3% on the same scale. The intervals overlap. The whole-program
monitor reported 17.9% to 18.7% mean GPU use depending on the card.
This includes the serialized initialization, identity checks and CPU
analysis outside the throughput clock. See `63108094/resources.json`
for the per-card counts and build 63108086 for compiler resource use.

| Build 63108086 | Registers per thread | Stack bytes | Spill loads and stores, bytes |
| :--- | ---: | ---: | ---: |
| Charged update | 208 | 2,128 | 0 |
| Charged navigation | 82 | 48 | 0 |
| Direct photon flight | 112 | 144 | 0 |
| Irregular photon flight | 132 | 144 | 0 |

## Reading the production verdict

For the interval plot show the tracker hit count, reconstructed
tracks, matched fraction, truth particles, calorimeter cells and
energy, cluster energy, particle-flow count and energy and energy
per particle-flow object. Include every additional individual
failure in the plot. The complete decision still uses all 66
quantities. Repeat the fixed-variance projection of job 63105524
on the new pairs. The projection is a planning calculation only.

## Failure during release of the production sample

In job 63108307 the run 1022 process stopped after 54 event
summaries. A Geant4 track address was reused while still associated
with a GPU daughter's history. Reject this sample. Never count
the other workers as a passing validation. Trace the decision of the
official electron drop and the late-track rule for the unclaimed
daughter using the same executable on the GPU. My first hypothesis
is a difference between the range or surface distance in the
native and Geant4 versions of the electron stacking cut. A future
validation needs a separate input sample.

## Separating preflight from pipeline timing

Job 63108389 rejected the five-pass warm-up at the ten-second
latency check. The CPU validated every parent link between two
consecutive transfers. This left a bank already submitted waiting
for its download during that validation. Jobs 63108432 and 63108503
were still pending and were withdrawn. Check every partition in
a separate preflight before starting the clock. Keep the same
latency limit and digest and cell checks on all measured passes.
I expect both slots to pass all checks before measuring the
original trial conditions.

## Testing the electron cut at birth

Job 63108925 reproduced the missing callback at event 56 of run
1022. Geant4 killed electron 319017 in placement 12764. The range
was 2.1222665000630205e-6 mm for 60.71317511002067 eV. The CPU and
exported geometry both gave a clearance of 2.5276446649069584e-6 mm.
The GPU instead kept the electron and finished a history with no
observable descendants. Discard that version for physics.

I predict that below the first knot of the energy loss table
the stacking range falls as the square root of kinetic energy.
Export the Geant4 range curve separately for every active material
and cut couple. Require relative error below 1e-10 against the
official range manager at the witness, grid points, adjacent
floating point values and a logarithmic sweep down to 3e-13 MeV.
Check the original geometry, couples, loss and photon inputs before
using this file. I expect the existing GPU procedure to return
a range greater than the clearance at this energy.

### Rechecking the rejected production prefix

For both ionization and photon interactions evaluate the Geant4
range using the original couple of the birth volume. I expect the
GPU range for the witness to agree with Geant4 within 1e-16 mm,
to change the previous decision and to eliminate the lost callback
in the first 64 events of each file of job 63108307. Require all
256 event keys, energy closure, complete hit and callback accounting
and zero rejected device histories. This is a regression test.
Keep the official stack rejection diagnostics installed.

Job 63109035 checked 66,160 range values against Geant4 with
maximum relative error 3.61e-16. For tungsten the first grid
point was 100 eV with range 2.7236948267e-6 mm. The extrapolated
value matched job 63108925. The geometry, material list, photon
and loss tables matched job 63090933 byte for byte.

### Applying the same cut to the performance trials

Repeat the 128 distinct event comparison on the same node with
16 threads per GPU for both engines and the faster native reader.
Job 63108548 measured Celeritas at 88.62 ms per event before the range fix.
Native took 180.21 ms and the faster reader took 154.46 ms. Job 63108557 verified all 37 collections and contribution
files across both native reader versions and both thread counts.
I predict 130 to 190 ms native. For Celeritas I expect 75 to 110 ms on
this clock. Retain the same three controls for delivery of full
records, with Geant4 stacking ranges in the preflight and the
measured kernels. I expect the wire format and the raw input
layout each to stay within 10% of the new uncompressed control
on five passes. The prediction for 32 simultaneous events per
GPU remains 10 to 13 ms. No timing can qualify a physics failure.

## Independent decision after correcting the range

Reserve events 0 through 255 from the four files below.

| Runs | Selection |
| :--- | :--- |
| 1024, 1026, 1028, 1030 | First 256 events in each file |

Require the full regression in the preceding section before
release. Compare only these 1,024 new pairs against the official
CPU decision 0012 sample. Preserve the per-file seeds, the four
worker threads per A100, all callback and rejection guards, the
energy and timing checks, event fingerprints and independent
readback. Use the exact same binaries as for the regression.

Predict a full event clock between 400 and 800 ms on the four
cards. I expect zero readback mismatches. At fixed paired variance
the standard errors would be about 35% of those in job 63104136.
I predict fewer than seven quantities with 90% power and an
unresolved or failed result. Report every verdict and the
family-wise outcome. The 0.1% condition applies to all 66.
A rejection or an unfinished test disqualifies this version.

## Independent submission results before the range fix

Job 63108936 used the same 128 events from job 63107126 for each
pass. The five-pass measurement therefore covers 640 submissions
but still only 128 distinct events. The control passed 40 checks
of keyed records. It returned 90,861,884 track endings, 2,223,547
hand-backs and 25,163,807 hits per pass. Increasing the minimum
resident block count changed 32,239 records in the first comparison
for each alternative. Both alternatives were rejected before timing.

| Job 63108936, four A100s | Median ms per event | Range over five trials |
| :--- | ---: | ---: |
| Single pass, through host delivery | 13.32 | 13.30 to 13.34 |
| Five passes, through host delivery | 11.09 | 11.07 to 11.10 |
| Five passes, hits off | 10.19 | 10.19 to 10.20 |

This control used the rejected electron range. It cannot qualify.
The output files are in the results directory under the job number.
For the 16-thread comparison, job 63108557 recorded manifests in
the Astra directory under `p3-edm-63108557/`.

| Relative path | SHA256 |
| :--- | :--- |
| `reader/large.sha256` | `45760d034833ee24667403ef9b7da9f49e77587bc3c26e3c9e5a227be9608637` |
| `threads/large.sha256` | `ef5d4834d946bae553eaeeb729f431e08a8ae8f4d022a72f4b93987418fb5549` |
| `external.sha256` | `592c4d113b04044b6dffaa4284789392ac86be3cd9d0c82082b4ac9bb74831fb` |

The new table from job 63109035 is
`geo-63109035/geometry.bin.loss.range` in the Astra directory,
SHA256 `1da92503a2de749c40d8bcf567fd7e8004a6651dde8ab2d27a762ecafea69f83`.
The results directory contains the eight material checks and the
diagnostic from job 63108925.

## Transposing the charged queue within a warp

In job 63108936, the control is still above the target even with
scoring off. Adjacent lanes write large charged states with a
stride of a whole state. Store the records in groups of 32 lanes
and transpose the 16-byte pieces inside each group. Aggregate
the bin reservations within each warp. Write the permutation
during the navigation pass. Keep the same sorting keys and
all floating point fields.

I expect a 3% to 8% reduction on the five-pass clock if more
efficient stores offset the sorted gathers. Compare linear and
transposed layouts on the 128 events of job 63107126. Use the
official stacking range, the same occupancy and latency limits,
keyed record checks, full ancestry validation, warm-up and five
repetitions as in the continuous trial. Reject the layout before
timing if any key, hit or field changes.

## Concurrent particle species in a conditional CUDA graph

Photon flights and charged updates read different parts of the
active bank. Births for the next wave use atomic reservations.
Place photon flights in a separate graph branch after queue setup.
Either join before photon interactions, or run through interactions
and join just before advancing the wave. The latter schedule needs
separate energy accumulators. Provide them to all three schedules
including the serial control. Keep all category kernels in order.

I predict a 2% to 6% saving on five passes from hiding the last
few charged blocks and part of the photon navigation. The full
overlap may cost more if both species compete for memory. Use
the same 128 inputs, range correction, fixed clocks and record
checks as the transposed queue trial. Inspect the graph structure
before removing any edge. Require a join on every wave.

### Regression and output checks

Job 63109079 with build 63109077 completed all 256 regression events.
On each card the original GPU query returned 2.7236948267e-6 mm,
the first knot. The corrected value was 2.1222665001e-6 mm, as
in Geant4 job 63108925. The instrumented reader matched 60,173,009
device contributions to the host steps. This counts the contributions
inside the event loop, before writing EDM4hep. The measurement is
separate from the independent production comparison.

For the new comparison, check particle and cell totals in the saved
outputs of both engines. Verify the individual native contributions
against the corresponding files. I expect no lost links or unmatched
native deposits. As in job 63108188, I expect different numbers of
stored particles in Celeritas and native.

### Repeat the workload screen on the same development events

Use the service of job 63109079 with all callbacks retained for
the workload observer. Keep the original Geant4 reference of job
63091925, the assigned seeds, the draw count definition, and the
profiled events of job 63107348. Run the original 38 comparisons
with the same 20% tolerance. I expect all in-window contributions
to match saved records. I also expect the original workload check
to continue to fail on photon callbacks, the host stack and
secondaries. The range correction only changes the outcome of
a cut near a plate surface. State the diagnostic before-drop and
full-flight counts separately from the unchanged decision.

## Removing redundant charged queries

The placed-volume model sets both electromagnetic rate bounds
from Geant4 after the initial G4HepEm proposal. The earlier
specialization in job 63102402 changed outputs when it also
divided the population into two different kernels. Leave the
population and kernel fixed. Use a runtime switch in the same
binary to avoid requesting the two discarded rates. Keep the
G4HepEm range, annihilation and nuclear lookups. A second switch
uses a six-face clearance query for convex leaves during lateral
displacements. Compare it against the generic solid query at
every such call in preflight. Keep the generic code for all
other placements.

Test each switch and their combination against neither. I
predict the first switch will save less than 3% because the
compiler can remove some dead calculations. I expect a 2% to
5% improvement from the second. Keep the same 128 events,
buffer limits and five-pass timing definition. Check every
combination against the original proposal and full geometry in
the same executable before recording a clock. Require the same
bits in the complete record checks.

### Separating graph cost from delivery time

Use the submitted replays to estimate how much of the five-pass
clock could be recovered by overlapping more of the final copy.
For each measured repetition report the longest per-card sum of
upload, transport and sort times divided by the full event count.
Report the difference from the common wall clock. The difference
includes final copies, host checks and launch gaps. The sum can
already include contention with earlier downloads. Neither number
bounds another implementation. I expect transport alone on the
busiest card to exceed 9 ms per event on the plain control. Also
record registers, spill traffic, full-program GPU use and peak memory.

### Reading a completed bank during the next graph

Job 63108936, prior range control, spent 9.82 ms per event in
transport on the busiest card over five passes. The largest
per-card sum including upload and sort was 10.08 ms. The wall
clock exceeded that sum by a median of 1.01 ms per event.
Moving the check of a downloaded slot to the interval when the
other slot is computing should hide part of that difference.

Keep the event marking completion of the entire copy. Check the
hit hash and all cell sums before recycling a slot as before.
Start those checks immediately after submitting the copy, while
the graph for the next bank is running. I expect at least 0.3 ms
per event saved on the five-pass clock compared with the same
binary using the original schedule. Test both graph branch
policies on top of this arrangement. Keep the final download,
validation and drain inside the clock. Use the official range
and the same preflight and record checks as before.

## Serving two live event requests together

Job 63109128 ran the faster native reader with the range
correction. Native took 183.45 ms per event. Celeritas took
91.58 ms on the same node, with the same bank of 128 events.
The host plugin and standalone timing measure very different
amounts of work. In the live run the graph normally handles
one worker request at a time.

When two requests are already waiting, combine up to 65,536
incident particles from two different events in one graph. Do
not wait to form a pair. The GPU identifies the owner of each
packet and counts compacted records by event. Each reader has
a separate set of roots and retains the shared immutable arrays
until playback is complete. The workers keep their Geant4 track
IDs and run their own callbacks. The shared graph time, bytes
and number of waves count once per pair. The live clock covers
the full event loop of both workers.

I expect at least 10% less time per event with this policy,
compared with individual requests in the same executable. Require
a paired request on every card, every packet consumed, and
identical contributions and saved collections for every event.
Reject the policy on any mismatch. Keep the 16 threads per
card and original seeds of job 63109128.

## Range-corrected delivery and engine comparison

Job 63109131 used the wire build of job 63109091. That build
job compiled three standalone programs successfully but failed on
a separate live plugin. The diagnostic referenced an optional
packet field. Build 63109118 fixed that plugin for job 63109128.

In job 63109131 both delivery layouts passed all 40 fixed-input
record checks. They delivered 25,163,807 hit contributions and
2,223,547 returns per pass. Preflight decoded the compact records
for each input partition and checked the fields against the full
copies. This decoding check ran outside the throughput clock.
The complete bank had 90,861,885 track endings. The 128 events
were repeated with fixed streams. They supply no additional
independent physics pairs.

| Job 63109131, five passes with hits | Full | Compact |
| :--- | ---: | ---: |
| Birth and end bytes per pass | 26,445,535,856 | 16,601,561,744 |
| Median delivery (ms/event) | 11.151 | 10.940 |
| Minimum to maximum (ms/event) | 11.126 to 11.154 | 10.929 to 10.959 |
| Median busiest-card transport (ms/event) | 9.853 | 9.919 |
| Median longest upload, transport and sort sum (ms/event) | 10.130 | 10.158 |
| Maximum measured bank latency (ms) | 1,044.19 | 891.13 |
| Maximum allocated memory (GB/card) | 23.03 | 29.44 |

Job 63109128 and output audit 63109231 matched 26,176,787 native
EM contributions by cell, energy, time and multiplicity against
the saved events. Other tracks can also deposit energy. See the
[complete event counts](gpu_native.md#after-the-range-fix-only).
The detector output differs between engines. The native route is
slower on this test.

The files under `p3-bankread-63109231/` in the Astra directory
are copied to the small results directory under the job number.

| Manifest in job 63109231 | Contents | SHA256 |
| :--- | :--- | :--- |
| `large.sha256` | Comparison ROOT files and native contributions | `fc35d3ea6415439a97d75db6916e105a369453b06864d64d22b850b21923e069` |
| `development.sha256` | Failed release, diagnosis, regression and binaries | `0e4e97ee511434f294e7c937e7efde57f6d4f233b7abd4bacc09cabca7d15d64` |

## Fixed-work scaling on distinct events

Measure one and four A100s on the same 128 events from job 63107126.
Put all eight input groups on the first GPU for its single-card run.
Distribute two groups per GPU for the four-card run. Reuse exactly
the same assignments, event keys and grouping in each experiment.
Use the range correction, encoded records and early validation.
Preflight every input on every card that handles it. Require the
keyed record checks, field round trips, lineage closure and matching
delivered digests across card assignments. The 32 GB per-card
limit and ten-second bank latency limit still apply.

After warm-up alternate the two widths for five repetitions of
five passes each. Repeat with hits off. Report the ratio of medians.
I expect at least 3.5 times the throughput on four cards. I expect
10 to 11 ms per event with scoring at that width, through delivery
but before decoding or Geant4 handling.

## A positron stopped at the late boundary

Reject the test in job 63109120. Run 1030 failed in event 165.
The error was exactly one positron rest mass, 0.51099891 MeV.
The positron in placement 5857 deposited its remaining kinetic
energy of 0.4590023962 MeV on step 19. This was the first step
past the late limit. The device overwrote the pending at-rest
status with a terminal one, losing the annihilation. The energy
guard caught it. The sample is now for diagnosis only.

In the pinned CPU plugin the window action only stops a track
that is alive. The electron manager continues a stopped positron
with a Geant4 at-rest step. Leave the GPU track in that state
until annihilation and keep the existing window, hit protection
and energy tests. Predict two annihilation photons carrying
1.02199782 MeV in total. Neither photon should enter transport.
Require the actual Geant4 stack to reject both on time. Replay
the first 176 events in each of the four files of job 63109120,
including the failure. Check energy, callbacks and all keys
and rerun the development profile before using the result.
No file from this set can enter the next gate.

### Independent decision after the late positron fix

Use events 0 through 255 of every even file in the following
new set. Require the prior regression to show the original
positron reaching rest and its two photons rejected by the
Geant4 late stack. Also require completed development readback
and the unchanged workload report.

| Files | Events per file | Total |
| :--- | ---: | ---: |
| 1032, 1034, 1036, 1038 | 256 | 1,024 |

My forecast remains 400 to 800 ms per complete event on four
cards, no missing deposits, fewer than seven quantities with
90% power and a failed or unresolved gate. Keep the original
decision on all 66 quantities and the same independent checks
of pair identity, uncertainties and verdicts. The time window,
truth handling, physics models and cuts stay fixed.

Repeat the engineering tests on the corrected model. Use the same
inputs, acceptance rules and forecasts for the common Celeritas
bank, joined requests, transposed queue, query switches, early
reader, concurrent graph and scaling. The earlier performance
records remain controls for a rejected version.

## Larger resident banks with compact records

Job 63109135 was running on the previous model when job 63109120
failed the energy check. Exclude both compiler variants from
physics acceptance. They still give a development measurement of
input and output costs. Each handled the same number of roots and
produced the same total hit count.

| Job 63109135, four A100s | Raw input | 32 events per GPU |
| :--- | ---: | ---: |
| Single pass (ms/event) | 13.23 | 13.41 |
| Five passes (ms/event) | 11.02 | 10.63 |
| Five passes without hits (ms/event) | 10.09 | 9.86 |
| Transport on the busiest card (ms/event over five passes) | 9.81 | 9.30 |

The raw input loader checked all 5,181,324 roots before timing.
Assignment took 23.99 ms, included in 43.99 ms of input preparation
outside the clock. In the
larger resident run, transport alone nearly used the allowance.

Combine the larger banks, lossless encoding and host verification
during the next graph. Use the corrected at-rest handling. Compare
serial device scheduling to concurrent photon and charged paths.
In job 63109135 the largest observed population of track ends
in one such bank was 23,082,365. Set the track limit to 23,900,000
and the hit limit to 6,650,000 per bank to hold both encoded and
original arrays. Keep a power-of-two hash table for identity checks.
Any overflow rejects the timing. Keep the 32 GB device limit and
the ten-second bank latency test.

Measure one and five passes as before and add a 20-pass trial with
hits to estimate sustained throughput with a smaller fraction of
time spent on the last copy. Only 128 events are distinct in all
cases. I expect 9.6 to 10.6 ms per event on five passes with
the encoded records. My forecast is 9.2 to 10.0 ms over twenty
passes. The combined changes must still satisfy every field and
lineage check against uncompressed control output.

### Planning calculation from the new pairs

Use the previously specified fixed-variance projection for each
quantity. I expect the least precise quantity to need more events
for 90% power than the entire Geant4 reference supplies. Report
the required paired standard deviation reduction at reference
size and the equivalent number of events. Translate that event
count into two conditional time estimates. First assume the
entire test simulation takes 9.3 ms per event. Then use the
observed full production clock. Exclude reconstruction, initial
packing and the cost of any additional reference events. These
are sensitivity calculations at zero shift and fixed variance.
They cannot convert an unresolved comparison into a pass.

### Cost accounting for the joined requests

Keep the full event-loop clock for acceptance. For diagnosis,
compare worker time spent waiting for and running a graph to time
spent in playback and other work in the drain. The exchange timer
starts before borrowing the GPU workspace. Report the sum of
worker intervals divided by event count. These durations overlap
and are not four-card event times. My prediction is that sharing a
launch reduces mean exchange time but leaves callback time roughly
unchanged. Include the complete host work and distinguish shared
graph executions from requests. Measure the individual-request
control in the same binary.

### Late annihilation regression result

Job 63109476 ran build 63109475 and completed all 704 development
events. The in-process check matched 156,519,528 GPU contributions
to host steps. These inputs include the failed sample and are
excluded from the independent test.

| Job 63109476, file 1030, event 165 | Track | Step | Energy (MeV) |
| :--- | ---: | ---: | ---: |
| Kinetic energy deposited while reaching rest | 271626 | 19 | 0.4590023962 |
| Annihilation energy in the two photons | 271626 | 20 | 1.02199782 |
| First daughter rejected at stacking | 904247 | | 0.51099891 |
| Second daughter rejected at stacking | 904248 | | 0.51099891 |

The regression observer saw exactly one such late annihilation.
Job 63109120 used a different, rejected version. I withdrew its
pending queue experiment 63109228, concurrent trial 63109331 and
profile 63109404. Dependencies cancelled jobs 63109122 and
63109406 without a run. The new profile is job 63109488.

## Celeritas after both physics corrections

Job 63109514 used the wide service from build 63109495, with
Geant4 range curves and the restored positron at-rest step.
The two engines used the same 128 events, the same production
Geant4 and DD4hep libraries and the same four 40 GB A100 cards.
They used 16 CPU threads per card. Native took 151.04 ms per
event against 106.83 ms for Celeritas. Clock the event loop
between the first begin and the last end across the four
processes. Exclude shared library and geometry initialization.

The native reader received 65,076,074,096 bytes in job 63109514.
Mean worker time per event was 5,251 ms, including 1,130 ms
inside the graph service and 1,601 ms in other drain work.
The service includes waiting for one of the two workspaces on
each card. The drain includes the CPU tracking callbacks. These
worker timers overlap across threads. Do not add them to the
event-loop time.

## Keeping placements in L2

Job 63109035 exported 29,574 placement records. They compete
with large streaming arrays of track state and output. Request
a persisting L2 cache window covering just those contiguous
records. Check the granted capacity on every card and read back
the kernel attributes on the captured graph. Keep all geometry,
arithmetic, input and output fields unchanged.

Compare a control with the normal policy in the same binary.
Use 16 events per card at a time and the compact delivery and
early validation of the scaling trial. I expect no more than a
3% improvement on the five-pass clock. Reject any change of
keys, field round trips, contributions or track dispositions.

### Saved outputs after both corrections

Job 63109522 checked every event in the files from job 63109514.
It matched 26,176,787 native contributions to the calorimeter
collections. There were no lost truth links. The detector and
particle counts were unchanged from job 63109231. This applies
only to the development bank. The independent test is separate.
The full files are under the Astra directory, indexed by these
two manifests in `p3-bankread-63109522/`.

| Job 63109522 | Files | SHA256 of manifest |
| :--- | ---: | :--- |
| `large.sha256` | 136 | `e8288fef874b0c7de421f8091687bdfa7dea8d691640d251359872087f349b47` |
| `development.sha256` | 1,660 | `39d2ee7b2149d698fdb61571f2edb54d31096bb9bdb299f4bfc94abeebb74aa9` |

## Workload after restoring annihilation

Job 63109488 ran the instrumented reader on the development files.
Job 63109490 compared the workload to CPU profile 63091925.
The result was **24 of 38 inside the required 20%**. All ten
host stack checkpoints failed. The other failures were photon
callbacks, the fraction of transportation steps, mean photon
draw count per callback and recorded secondary count.

| Job 63109490, mean per event | Geant4 | Native | Difference (%) | Two standard errors (%) |
| :--- | ---: | ---: | ---: | ---: |
| Charged steps | 2,685,612 | 2,719,521 | +1.263 | 1.428 |
| Photon callbacks | 1,303,710 | 988,237 | −24.198 | 1.908 |
| Walked planes | 4,858,818 | 5,248,924 | +8.029 | 2.709 |
| Sensitive deposits | 223,057 | 226,373 | +1.487 | 1.846 |
| Visible energy (MeV) | 17,960 | 18,159 | +1.109 | 1.245 |
| Total deposit (MeV) | 776,850 | 782,561 | +0.735 | 1.083 |
| Recorded secondaries | 1,335,752 | 823,418 | −38.355 | 0.788 |
| Photon callbacks plus planes | 6,162,528 | 6,237,160 | +1.211 | 1.734 |
| Secondaries before dropping electrons | 1,335,752 | 1,342,002 | +0.468 | 1.113 |

The last two rows are diagnostics. Counting crossed planes
explains much of the callback difference. Geant4 counts a secondary
before the stack can kill it. The GPU has already applied the drop.
Neither row replaces the original test. The backlog of deferred
tracks is real. At the first stack checkpoint in job 63109490,
the host held about 56,502 tracks in the hybrid run versus 174
in the CPU reference.

For job 63109490 all 28,196,658 GPU contributions agreed with
the in-process observer and the independent file check. All 128
events passed the window and truth checks. The graph recorded
2,158,812 exits and 1,768,724 re-entries. The largest absolute
step energy residual was 2.91e-11 MeV. The queue peaked at
137,158 tracks. This development measurement retained all callbacks
and is separate from the performance tests.

The files from job 63109488 are indexed by
`p3-work-63109490/large.sha256` under the Astra directory, SHA256
`594bf2f3082f349c42d281febaa34a15f6482b47ee4a25503386621e46c9f281`.
The small results under job 63109490 include both draw distributions
and every workload ratio. The separate file `continuous.csv` in
the results directory records the manual variants, code revisions,
design parents and delivery clocks. A successful record check alone
cannot set its physics pass flag.

### Joint submission result

Job 63109734 grouped 176 of 980 requests into pairs. The policies
consumed the same 301,187,169 callback packets. Job 63109754
verified all 37 collections and all contribution files across
the 128 inputs. The elapsed difference of 3.14% was smaller
than the predicted 10%. There is a single measurement per policy.
The exchange timer increased despite fewer GPU submissions. The
observed wall-time change cannot be assigned to the exchange.

| Job 63109734, ms/event | Separate | Joined |
| :--- | ---: | ---: |
| Full DD4hep event loop | 151.29 | 146.54 |
| Mean service interval per worker | 1,007.15 | 1,038.42 |
| Mean other drain time per worker | 1,714.04 | 1,563.68 |

The output manifest is `p3-edm-63109754/large.sha256` in the
Astra directory, SHA256
`6f78e971837dca785bc8d062242b30b402fd3e02b1f8d3c6881b690afd28d6a8`.
The source and time tables are in the results directory under
the producer and check job numbers.

## Writing only the encoded records

The compact transfers in job 63109131 still produced full arrays
on the GPU for comparison. Avoid those duplicate writes. Keep
the same allocated memory for independent preflight. Disable
only the uncompressed birth and end stores during the trial,
then reconstruct every original field from the downloaded
buffers before timing. Upload the reconstructed records for
keyed comparisons to the full control. Also check ancestry,
returns, hits and closure. Time both output policies with the
same single device path, early host validation, larger banks,
latency limit and pass counts as the combined trial.

I predict a 1% to 4% reduction in the 20-pass median if the
additional writes compete for bandwidth. Reject the change if
any decoded field differs.

## Fixed-work scaling result

Job 63109545 used the strong scaling build from job 63109495.
All 64 record checks passed. Each full pass started with 5,181,324
roots. It delivered 87,904,108 births, 90,861,885 track ends and
2,223,547 returns. With hits enabled, the device check covered
25,163,807 contributions to 2,976,590 cells. Decoding, ancestry
checks and comparison against the full records ran before timing.
The timed loop waits for the complete transfer and verifies all
cell sums and delivered hit digests.

| Job 63109545 | Median ms/event | Min to max | Longest bank latency (ms) |
| :--- | ---: | ---: | ---: |
| One A100 with hits | 40.706 | 40.692 to 40.710 | 769.77 |
| Four A100s with hits | 10.411 | 10.394 to 10.414 | 848.29 |
| One A100 without hits | 40.063 | 40.051 to 40.066 | 745.94 |
| Four A100s without hits | 10.151 | 10.150 to 10.166 | 802.56 |

The largest allocation in job 63109545 was 29.44 GB per GPU.
The monitor saw 63.0% mean utilization on the first GPU and
12.6% to 12.8% on the others. This includes preflight and every
one-card trial. In build 63109495 the charged kernel used 209
registers and a 2,128-byte stack frame. The compiler reported
no spill traffic in the charged, navigation and two flight kernels.

The program and output digests are separate. The standalone
executable is `build-63109495-strong/replay` in the Astra
directory, SHA256
`3cee06613e2dd6aaa653bf9ec78d82ac69d57f85e7247f1ba51297cd8d259b09`.
The rates, checks and telemetry are in the small results
directory under job 63109545. The [plot](gpu_native.md#scaling-with-both-corrections)
shows the observed range of the warm trials.

## Combining the input and queue layouts

Combine raw root upload with the transposed charged queue and
32 events per card. The input records for paired groups must
concatenate in exactly the same order as their reference arrays.
Each event still selects the original random stream. The control
and optimized graphs run sequentially on each card, so reuse
the allocated charge storage in both layouts. Require identical
root states on unpack and all preflight checks against the
untiled graph before timing.

Time full plus encoded stores and encoded-only stores in this
binary. Retain the 20-pass trial, clock limits and decoded field
checks of the larger-bank experiment. I predict less time in the
upload stage and a median of 9.1 to 9.9 ms per event for the
longer stream with only encoded stores. Count the full input
preparation time separately. This trial still excludes final
decoding and CPU processing of the returned tracks.

## Transposed queue result

Job 63110093 on four A100s compared the two storage layouts in
the same executable. Both passed 40 keyed checks and delivered
the same numbers of births, ends, returns, contributions and cells.
The wall time over five passes fell by 2.20%, below the prediction.
The largest per-card transport interval divided by the event count
fell by a similar fraction.

| Job 63110093 | Linear | Transposed with warp reservations |
| :--- | ---: | ---: |
| Single pass (ms/event) | 13.54 | 13.31 |
| Five passes (ms/event) | 11.26 | 11.01 |
| Five passes without hits (ms/event) | 10.40 | 10.18 |
| Transport on the busiest card (ms/event) | 10.02 | 9.79 |
| Maximum allocated memory (GB/card) | 23.03 | 24.24 |

The executable `build-63109708-tile/replay` under the Astra
directory has SHA256
`8e5749a21ab5857669b966134a9bb4b7a30c5a2ab4b16e6eee91a15064822fde`.
Both layouts carry the corrected range and at-rest behavior.

### Counting the development events

Job 63109490 saw 64 EDM entries per worker and 32 distinct
event headers per worker. The raw window audit checks every entry.
The contribution check first verifies identical collections for
repeated event headers and then counts each header once. This
gives 128 development events across the four workers. Repeated
entries give no extra statistical power. In the production path
the ordering check verifies the same fingerprints before and
after selecting one entry per event.

### CPU work in the two bank loops

Read the process CPU clocks saved by job 63109514, which
cover all threads in each of the four processes. Sum those
intervals and divide by distinct events. I expect more than
one CPU second per event in the native run. Even if the graph
becomes faster, delivering each event every 9.3 ms at that
CPU cost would require more than 107 logical processors in
continuous use. Report the equivalent demand for each engine
and the observed concurrency from the actual wall clock.
This calculation assumes unchanged CPU work and does not
predict the behavior of a different implementation.

### Measured CPU work

Job 63109514 had 128 logical CPUs in its Slurm allocation. The
process CPU clocks come from the first and last event boundaries
in the pinned benchmark plugin. Sum the four process intervals.
They include user and system CPU time, including work in the
runtime and any active waiting. The result does not isolate
tracking callbacks.

| Job 63109514 | CPU seconds/event | Mean logical processors used | Equivalent at 9.3 ms/event |
| :--- | ---: | ---: | ---: |
| Native | 4.588 | 30.37 | 493.31 |
| Celeritas | 3.472 | 32.49 | 373.28 |

At unchanged CPU work neither live loop can fit the target on
that node. Even with perfect use of the allocation, an event
would have a CPU allowance of 1.1904 seconds. The native result
would require a 74% reduction in process CPU time per event.
The required reduction can include less waiting as well as less
work. The [process counters](gpu_native.md#after-both-physics-corrections)
are in `63109514/host.json` in the results directory.

## Blocking host waits on the completed transfer

Job 63109514 spent 1.130 seconds of worker time per event in
the exchange, including waits for GPU time. To test the active
waiting contribution, record a CUDA event after each group of
asynchronous response copies. Wait for it with a blocking host
synchronization instead of synchronizing the stream with the
default policy. Each workspace owns the event and has only one
caller until transfer completion. Neither the device computation
nor the set of copied fields changes.

Compare to the default policy within one binary on the 128
distinct inputs. Keep both workspaces and 16 threads per card.
Require identical contributions and every saved collection.
I predict at least 5% less process CPU time and an event-loop
clock within 10% of the default policy. This can isolate some
active waiting, but the runtime can still wait inside the copy
calls, and workers can wait for other resources.

## Placement cache result

Job 63110522 requested 5,205,024 bytes of persisting L2 per
device. CUDA granted 5 MiB on each of four A100s. The captured
graph attributes matched the request and both configurations
passed 40 checks of keyed outputs. The five-pass median improved
by 0.80%. With the original branches, the time between the
longest compute stream and overall delivery was already small.

| Job 63110522, ms/event | Default | Placement priority |
| :--- | ---: | ---: |
| One pass | 11.888 | 11.725 |
| Five passes | 10.426 | 10.342 |
| Five passes without hits | 10.180 | 10.123 |
| Longest upload, graph and sort sum | 10.190 | 10.131 |
| Additional time through delivery | 0.236 | 0.209 |

The last two rows are medians from the five-pass trials with
hits. The executable `build-63109899-persist/replay` in the Astra
directory has SHA256
`f436884eea81366f5ffb30b8fbbcbea2f4d1386125fbd4d86774626a3c55dba2`.

### Timing intervals on the scaling test

The continuous trials separate transport and copy intervals.
Apply the same definitions to both widths in job 63109545. I
expect more than 90% of the available four-card time to fall
inside the transport intervals because the host can validate
the preceding delivery while the next group computes. Divide
the sum of like intervals by card count times common wall time
for each warm repetition. These fractions can overlap. Report
them separately from sampled utilization over the entire job.

| Job 63109545 with hits, median fraction of available time | One A100 | Four A100s |
| :--- | ---: | ---: |
| Upload | 1.04% | 1.73% |
| Transport | 97.47% | 94.21% |
| Sorting and sums | 1.01% | 0.98% |
| Copy out | 15.64% | 24.58% |

The graph interval includes launches, idle lanes and memory
stalls. It does not measure arithmetic efficiency. The copy
stream overlaps transport. Whole-job utilization above uses
the final telemetry file including the last nine samples per
card during teardown.

## Independent production with both corrections

Job 63109497 processed all 1,024 new production events with the
same transport and plugin hashes as regression 63109476. Three
positrons reached rest past the late limit. The instrumented
reader observed the annihilation in each case and six late
photon rejections by the Geant4 stack.

| Job 63109497 | Count or cost |
| :--- | ---: |
| Full simulation, ms/event on four cards | 477.756 |
| In-process matched GPU contributions | 224,939,602 |
| Device waves | 508,933 |
| Largest active queue | 158,583 |
| Peak allocated bytes per GPU | 19,526,647,808 |
| Exit requests | 16,015,834 |
| Geant4 re-entries | 13,403,539 |
| Fallback requests | 6,876,561 |
| Nuclear requests | 186,352 |
| Maximum absolute step energy residual (MeV) | 1.16e-10 |

The clock runs from first event start to last event end. It
includes the rest of the detector and audit work. Comparing
this directly with the timing for calorimeter input banks would
mix workloads. The measurement of the downstream physics
differences requires separate reconstruction.

## Combined charge and placement lookups

Keep the same untiled, unencoded control in preflight. In the
timed path combine the already specified input unpack, tiled
queues, compact-only output and persisting geometry window.
Compare runs with and without both switches from the charged
query test. Only the two preliminary rates superseded by the
placed-volume proposal and redundant face computations are
candidates for removal. Compare the active rates through full
transport outcomes and check every specialized safety value
against the original geometry query before timing.

I predict that the two switches together will save up to 4%
on the 20-pass measurement. The result will depend on whether
the compiler already removed unused queries. Keep the 128
events, storage limits, clocks, event keys and hard acceptance
tests of the combined trial.

## Blocking wait result

Job 63110886 ran both host wait policies in one allocation with
the same native binary. Job 63110889 verified all 37 saved
collections and the individual contribution files for the 128
events. Waiting on a blocking event reduced process CPU time
by 5.45%. This left a large gap even at perfect CPU utilization.
The wall comparison is one pair of event loops.

| Job 63110886 | Default | Blocking event |
| :--- | ---: | ---: |
| CPU seconds/event | 4.754 | 4.495 |
| Full event loop (ms/event) | 156.37 | 154.36 |
| Equivalent logical CPUs at the target | 511 | 483 |

The manifest `p3-edm-63110889/large.sha256` under the Astra
directory has SHA256
`2f93cc12917f389ab9323c484a904aae4311b17da5fa5a4a1e8008ce61df2f55`.

### Independent production file audit

Job 63109500 verified the event order and every collection
before running reconstruction. All four window audits passed.
The output contained 248,565,503 calorimeter contributions in
38,525,243 cells. Of those, the native reader had separately
reported 224,939,602 contributions. Every one matched by cell,
energy, time and multiplicity. There were no duplicate steps,
out-of-window records, missing IDs, invalid cell centers or
sorting errors in this check. The window audit checked
273,513,786 particle links. These checks establish agreement
between native records and persistent output for this run.
Statistical equivalence requires the downstream comparison.

## Concurrent schedule with the combined layout

In job 63110285 the separate schedules have already completed
the five-pass timing. The version with full branch overlap
was faster. Freeze the next trial before measuring the joint
effect. Release the charged and photon branches immediately
after queue setup. Account for the missing scatter node in the
tiled graph by checking the exact sequence of kernel functions
before adding dependencies.

Use the large banks, raw input, charged tiles, cache reservation,
encoded-only output, early host verification and both charged
query settings of the combined lookup experiment. Keep the full
uncompressed graph as the internal reference. I predict between
9.0 and 9.6 ms per event over twenty passes. The input, memory
and latency limits and all per-field checks remain unchanged.
Even a value below the line is only the delivery interval.

### Production provenance

Job 63109497 launched at revision `363c20da`. Both shared
libraries matched regression 63109476 byte for byte. They came
from build 63109475 at revision `3b6f8711`. The clock and event
count checks are in the results directory under job 63109497.
The raw production manifest from job 63109500 is
`p3-gate-63109500/production.sha256` under the Astra directory,
SHA256
`f0efa4b6d79b72a8669fb7e41bbae227b35108bd53ea5847854f024a85df2f26`.

The reconstruction log for job 63109500 records `00daa642` with
a dirty worktree flag. I was recording the completed simulation
while the job started. The pending changes became commit
`d0611c65`, containing only the experiment log and the small
records for job 63109497. The gate programs, reconstruction
drivers and readback checks were unchanged. No code from the
subsequent scheduling experiments was linked into that simulation.

## Concurrent graph with 32 events per card

Job 63110285 measured the control and both species running
concurrently on the same node. It used the bundle build of
job 63109708 and verified the decoded output, all 20 keyed checks
per policy and the same delivered cell digests. Each pass had
128 distinct events. Repeated passes do not add independent
generator inputs.

| Job 63110285 | Serial branches | Concurrent branches |
| :--- | ---: | ---: |
| Single pass (ms/event) | 12.046 | 11.759 |
| Five passes (ms/event) | 10.183 | 9.912 |
| Twenty passes (ms/event) | 9.872 | 9.598 |
| Five passes without hits (ms/event) | 9.910 | 9.641 |
| Maximum latency over long trials (ms) | 1,524 | 1,483 |

The concurrent branches saved 2.78% on the long stream. Both
policies allocated at most 31.19 GB per GPU. The compact birth
and end records retain all fields through lossless decoding.
The clock stops after host receipt and checks, before decoding
and Geant4 continuation. The executable
`build-63109708-bundle/replay` in the Astra directory has SHA256
`18677b904c1c95f5b6c03b2bf67b9d0e595dcb82cfc21332ee5ab23441635899`.

## Independent gate result with both corrections

Job 63109500 used the four files of job 63109497. It finished
digitization, tracking, Pandora and table construction on all
1,024 events. An independent calculation of the derivatives with
respect to every paired event weight reproduced all 66 errors
and the reconstructed intervals gave the same verdicts.

There were **zero passes, four individual failures and 62
unresolved quantities**. No failure survived the family-wise
test. Reject this candidate. The interval for total
calorimeter energy also extended beyond the tolerance.

### Inspecting the four nominal failures

This diagnostic follows the verdict. For the four failures only,
tabulate the directions of the changes in each of the four files
and the range of results from leaving out one event at a time.
I expect no single omission to reverse the direction of an
aggregate shift. I expect a correlation above 0.9 between the
paired differences in simulated and digitized tracker counts for
detector 2. This can test whether the two measures move together.
Keeping the full gate fixed, report these as exploratory descriptions
only. Do not use a subset for an acceptance decision.

## Precision estimates from the new test

The sample estimates below use the paired influence variances in
job 63109500. The target is 90% probability of a pass for the
individual row when the true shift is zero. None of the rows
could have passed with the observed standard errors at the
measured sample size. A nonzero bias can make these estimates
too optimistic.

| Job 63109500 | Estimated pairs for 90% power | Power at 102,400 pairs (%) |
| :--- | ---: | ---: |
| Matched fraction | 4,018 | 100.0 |
| Cluster energy | 28,906 | 100.0 |
| Reconstructed tracks | 44,365 | 100.0 |
| Calorimeter energy | 47,811 | 99.9 |
| Calorimeter cells | 71,457 | 98.2 |
| Particle-flow energy | 76,636 | 97.3 |
| Truth particles | 235,856 | 31.2 |
| Relative charge-over-momentum bias | 3,233,898 | 0.0 |

For the last row, applying the full event clock from job
63109497 to that many new events gives about 429 node-hours.
Even granting 9.3 ms for the entire simulation gives a conditional
estimate of 8.35 node-hours. Neither includes reconstruction or
generating the additional reference sample. The simulation alone
in both projections exceeds the remaining campaign budget.
The estimates apply to these clocks and this paired variance.

The results directory for job 63109500 contains the complete
`verdicts.csv`, the independent derivatives in `uncertainties.csv`,
the per-quantity `projection.csv` and `planning.csv`, the three
reconstruction stage records and per-event transfer checks.

## Locating the truth-count difference on development events

In job 63111652 the truth count shift was negative in every
independent file. Inspect the already used development events
of jobs 63091925 and 63109488 separately. The latter retained
all callbacks and provides a check on whether omitting empty
histories is necessary for the effect. The gross particle counts
in the run logs already show a smaller count on the GPU route.

Count distinct records by species, generator status, momentum
and links from tracker and calorimeter collections. I expect
the largest negative species contribution from photons or
electrons. I expect a larger change in low momentum records
than above 0.1 GeV/c. Check all counts against the original
per-worker output reports, collapse only identical duplicate
copies and require the events to match by input header. Use the
separate development set for this exploratory breakdown, never
as additional gate events.

## Influence of the paired events

Job 63111652 rechecked the shifts from job 63109500, starting
from its hashed event summaries. No single omitted event
changed the direction of a nominal failure. Tracker simulation
and digitized hit differences in detector 2 had a correlation
of 0.997. These largely overlapping changes are weak evidence
for two separate effects.

| Job 63111652, shifts in percent | Run 1032 | Run 1034 | Run 1036 | Run 1038 | Range after removing one event |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Tracker simulation hits in detector 2 | +1.43 | +3.01 | +0.63 | +3.65 | +2.07 to +2.30 |
| Digitized hits in detector 2 | +1.54 | +3.03 | +0.49 | +3.41 | +2.00 to +2.24 |
| Truth particles | −1.16 | −1.04 | −1.19 | −1.07 | −1.21 to −1.03 |
| Photon particle-flow energy | −0.09 | −3.01 | −3.82 | +0.98 | −1.66 to −1.31 |

This check was selected after seeing the four individual failures.
It is exploratory. It does not supply an additional independent
test, establish a cause, or change the original family-wise decision.

## Development truth result and follow-up

Job 63111754 found 982,746 distinct-event truth rows on CPU and
975,236 on the hybrid path. The paired difference was −0.764%
of the CPU total with two standard errors of 2.049%. All 98,861
generator rows were counted on both sides. Electrons gave the
largest negative change by species. Contrary to the prediction,
6,057 of the 7,510 fewer rows were above the momentum split.

There were 2,619 fewer photon rows without either type of hit link
and 2,254 more photon rows linked only to calorimeter contributions.
A linked contribution can originate from a descendant. Inspect
its recorded PDG code and the linked record separately. I expect
more of the increase to come from records linked to deposits
by other species than from records with photon deposits. Also
tabulate the changes by birth inside or outside the entry cylinder
of the earlier calorimeter truth study. I expect a larger deficit
of electrons and positrons with at least 0.1 GeV/c born outside
that cylinder. This does not change the truth rule. Use the
same development files only and require all diagnostic bins to
sum to the preceding counts.

## Testing truth bookkeeping during suspension

Job 63111923 found a deficit of 3,812 electrons and 3,694
positrons above the momentum split born inside the entry cylinder
on the development sample. High momentum counts outside it
increased. Photon links in this sample point to contributions
with other species codes. A change of linked ancestor could
redistribute those links without removing a deposit.

The production full-truth handler evaluates the track at a
suspension callback. At that moment, an energetic particle made
outside the tracker but inside the entry cylinder may have no
calorimeter hit yet. Clearing its eligibility at this point can
lose the threshold flag on resume. Test the existing Geant5
full-truth control with its suspension bookkeeping enabled.
Its unsuspended full mode matched stock in job 62934558.
Retain the original reasons at intermediate suspensions and
apply the same full selection at actual track end. Require full
mode. No cut or selection condition may change.

Use the exact device library from job 63109475 on the same
development events as job 63109488. Require all 128 raw
contribution files to match byte for byte and the same transport
counts. I predict an increase of at least 5,000 records in the
affected electron and positron group, with the total discrepancy
shrinking. Recheck output links and readout times. This test is
for diagnosis only. It cannot change job 63109500 or give the
modified build a physics pass.

### Development counts before the suspension test

Job 63111923 used the entry cylinder of the
[truth study](calo_truth.md#the-handler). The position grouping
is a diagnostic. It does not replace the tracking volume used by
the official full-truth decision. Each worker file was checked
against the preceding species and link counts from job 63111754.

| Job 63111923, particles with momentum at least 0.1 GeV/c | CPU | Hybrid | Difference |
| :--- | ---: | ---: | ---: |
| Electron born inside entry cylinder | 9,749 | 5,937 | −3,812 |
| Positron born inside | 9,370 | 5,676 | −3,694 |
| Electron born outside | 179,072 | 180,333 | +1,261 |
| Positron born outside | 171,786 | 173,528 | +1,742 |

Both species had fewer retained records inside and more outside,
contrary to the location forecast. The total difference in the
first two rows nearly equals the overall deficit, but the other
categories also changed. In job 63111923 the photon records
linked to calorimeter deposits rose from 10,758 to 13,011.
All those deposits had a non-photon PDG code. This is consistent
with links passing to ancestors. It does not tell us which
ancestors should have been selected.

## Conditional independent test of full truth across suspension

Reserve new inputs for a different host implementation. Use this
sample only if the development check recovers threshold flags,
increases the affected retained count, verifies all time and link
checks and preserves every raw contribution byte. Keep the GPU
and plugin hashes from the development job. Require every event
to finish with no pending truth records.

| Runs | Event indices per file | Pairs |
| :--- | :--- | ---: |
| 1040, 1042, 1044, 1046 | 0 to 127 | 512 |

Choose this smaller sample to fit a separate gate before the
checkpoint. I predict no missing deposits and an increase in
the truth count ratio relative to job 63109500. Uncertainty
on that ratio is likely to exceed the change. I expect no
individual quantity to reach 90% power, and the full decision
to remain negative or unresolved. Retain all 66 tests, the
independent weight check and every requirement of the earlier
gate. Do not combine samples or change the tolerance.

## Combined delivery result

Job 63111275 checked every uploaded root and both output buffers.
Both policies produced the same digests in every partition as
job 63110285. Digest agreement across builds does not establish
bit identity of every field across binaries. The exact checks
use the uncompressed control from the same build.

| Job 63111275 | Full and encoded writes | Encoded writes alone |
| :--- | ---: | ---: |
| Keyed comparisons before timing | 20 | 28 |
| Changed records | 0 | 0 |
| Input preparation outside clock (ms) | 42.48 | 43.78 |
| Single pass (ms/event) | 11.694 | 11.621 |
| Five passes (ms/event) | 9.842 | 9.783 |
| Twenty passes (ms/event) | 9.541 | 9.471 |
| Five passes without hits (ms/event) | 9.554 | 9.498 |
| Longest latency on twenty passes (ms) | 1,501 | 1,481 |

Removing the redundant writes saved 0.73% on the long clock,
below the predicted range. Both policies used at most 31.30 GB
of device memory. The `only32` preflight includes eight extra
comparisons after decoding and uploading the reconstructed
arrays. Both schedules include delivery, cell verification and
the last transfer. Neither includes reconstruction of the full
records during timing. The input file, screening and memory
limits are the same as in the other large-bank trials.

The executable `build-63110516-combined/replay` in the Astra
directory has SHA256
`4075825c59bb622c920d92543bc775267c30138d204e0ee3badc5dfe3c8cdab8`.

### Accounting for fresh inputs

Report root preparation in job 63111467 separately. Divide the
one-time preparation interval for a bank by its 128 distinct events
to illustrate the CPU cost if every bank were new. Treat this
as a serial cost scenario, since a future producer might overlap
it with transport. This interval leaves out reading the files.
The device comparison still times all uploads. The 20-pass clock
measures a stream at fixed input. It cannot measure new generator
events, the next Geant4 action or host decoding. Do not add
unmeasured host throughput to either clock.

## First sustained timing below 9.3 ms on distinct input events

Job 63111467 delivered every hit, end, birth and hand-back in
9.231 ms per event over twenty passes with reduced queries.
The single-pass clock was 11.415 ms and the five-pass clock
was 9.538 ms. All 28 keyed comparisons in that executable
passed for each configuration. The four partition digests differ
from job 63110285. They agree between the two configurations of
job 63111467. This timing result cannot qualify a different build.

### Replication and sensitivity to the two queries

Use the same executable as job 63111467 on another allocation.
Repeat the winning setting first and test only the redundant
electromagnetic queries second, leaving the generic clearance
calculation in that second setting. I expect a long-stream median
between 9.1 and 9.5 ms per event for the first configuration and
a smaller speedup for the second. Keep the same event keys, group
sizes, preflight, latency limits and timing definitions. Require
all partition digests and record counts to match job 63111467.

### Matched live sweep with suspension bookkeeping

Build a second reader around the two-workspace device library
used in job 63109514. Enable full-truth reason retention across
suspensions. Use the same 128-event input and seeds with 8,
16 and 32 CPU threads per card. Run Celeritas on the same allocation
at each count. No event changes cards. The slowest host process
sets the wall time. I expect more than 125 ms per event for native
at 16 threads per card. At 32 threads I predict 95 to 150 ms. The primary
question is how much more host concurrency helps. Require complete
event and library records and compare native collections and raw
contributions across worker counts. No timing can establish physics
acceptance.

## Streaming replay of the live packet history

Job 63109734 spent a mean 1,564 ms per worker event in drain
work outside the service with joint requests. Eliminate the
vector of intermediate frames between the packet checks and
Geant4 dispatch. Read packets in order into one scratch frame,
keeping a separate copy of the preceding kinematics. Cache common
process identifiers after resolving them against the actual
Geant4 process manager. Keep ordered maps for other keys.
Reconstruct the complete process and draw histograms at event end.

I expect 8% to 20% less drain time outside exchange. I expect 2% to
6% less wall time on the events of job 63109514. Require
the same device library, event keys, all collections, contribution
bytes and counters. A malformed later packet can abort after an
earlier callback. Reject the whole run on any such failure.
Compare both separate and joint submissions. Keep the full-truth
suspension control and validate the all-callback path separately.

## Freeing a live GPU workspace before the response arrives

The live graph service can return a compute workspace to its
queue once the GPU publishes completion counts and the bank of
output arrays has a separate owner. Hold the bank until the copy
finishes. The CPU thread retains its own response memory until its
next flush. Use a shared pinned allocation with a pageable fallback
and record its use. The modified service retains per-step and total
energy checks and validates the ownership of every response.

At the concurrency of job 63109514 I expect the asynchronous
version to take 135 to 150 ms per event. Compare with the same
executable using the original lease policy. Require identical
saved collections, contribution bytes, histories and particle
counts. The caller must still wait for its own response. Another
worker can use the released compute slot while that caller waits.

### Host program selection

Score variants on the same four cards with fixed seeds and a common
transport library. The first program in each batch is the parent.
Use the elapsed DD4hep clock as fitness only after the child has
matched all hit files byte for byte, every EDM collection and the
per-event transport and process counts. Discard failures and retain
their test evidence. This screen cannot replace the independent
physics gate. Recombine changes from different parents only after
a separate check against the parent of the new batch. Test the
streaming control of job 63112588 and the two submission policies
first. Use the forecasts in the packet replay and asynchronous
service sections. Repeat with the external engine on the same
allocation as the comparison parent.

## Reusing storage for the child histories

For each worker replace the allocating map of Geant4 pointers with
a reusable flat table. Preserve the full pointer key, all duplicate
checks, the empty-history eligibility test, the original stack and
the track lifetime. The pre-navigation check for an already completed
leaf can consume the entry immediately after the event guard. Keep
the process, draw, event, ownership and observable checks of the
streaming test.

I predict 2% to 7% less mean worker drain time outside exchange.
Expect 0% to 3% less event-loop time for the same reader. First
compare the two table types on their own, then together with
streaming playback. Test the combination with asynchronous delivery
in another batch using the same CUDA library within that batch.
Reject every variant with any change of saved values or links.

## Sampling host instructions in the event loop

Use hardware user-cycle sampling on the GPU node for all four
live workers in each engine. Limit samples to each worker's
benchmark interval using the same monotonic clock. Report
instruction shares by the sampled leaf and separately by the
first of the declared enclosing categories on the available
stack. Preserve unresolved samples. Do the symbol analysis in a
regular CPU job.

For the 128-event bank I expect the playback, tracking and
truth callbacks together to account for more than a third of
native user-cycle samples. I expect under a quarter to be in
the device runtime and driver. The sample distributions can guide
which code to change. Do not use the profiled wall clocks to
compare production throughput.

## CPU reproducibility at the original digitization positions

Job 63109500 matched events by generator position. The original
CPU reference fed the digitizer in completion order. The live
run used generator order. Before trying a new random stream,
isolate the effect of that choice on the CPU itself.

Run only the development prefixes of job 63109497. Use stock CPU
transport with the same profile-guided build as the live tests,
42 Geant4 threads per file and the archived seeds. After simulation,
use only the identity columns of the reference to assign the
entries to two file orders. One follows the generator. The other
restores original file positions where present in the prefix.
Put overflow events into unused slots in generator order. Report
all displacements. Keep every input. Verify the collections before
and after both permutations and use the same reconstruction seeds.

I expect most per-event particle and simulation hit counts to
match the archive. I expect changes to most digitized hit counts
in generator order and fewer differences after restoring positions.
The original production used the offline window and an earlier
build. Report the effect of those differences separately where
possible. This is a diagnostic. It does not change any gate input,
decision rule or threshold.

## Avoiding a per-track allocation for the random counter and origin

A newly seen track used to create a zero-valued random counter
entry even if it never returned to Geant4. A missing entry already
means zero. Keep only counters written at hand-back. Read the
root ancestor by original Geant4 ID from two growable arrays and
use a map for all other IDs. A separate control checks each root
and starting random block against the original maps during the
same event. An ID is never reassigned by the cache.

I predict at least 5% lower process CPU time than with the
original maps. Combine separately with the flat child table and
streaming reader, and require the same event IDs, work counters,
collections and contribution bytes as in the earlier search.
No speed selection is valid before the shadow comparison.

## Checking the initial location of a simulated daughter

Track creation gives the daughter its parent's touchable. The GPU
has already transported that daughter from its birth placement.
For a new moving daughter in a convex leaf, require the very same
touchable object and a margin greater than 10 nm on every face.
Keep the general path at a surface, for tracks at rest and on
any uncertainty. Before using the faster path, run the same
predicate and compare the predicted position, direction, energy,
volume, status and touchable placements against Geant4's actual
initialization. Reject on any mismatch.

I predict more than half the nonempty daughter histories qualify
and at least 5% lower live wall time than streaming playback
alone. Verify eligible counts between checked and fast modes.
Require identical process and draw counts, every contribution byte
and every output field before accepting a timing.

## Combined concurrent delivery result

Job 63111467 combined interleaved charge records, original root
upload, compact-only writes, geometry caching and concurrent
charged and photon branches. In the second setting it avoided
the redundant preliminary rates and used the verified six-face
clearance. Both settings passed 28 keyed comparisons each in
this binary. The source was build 63111463.

| Job 63111467, four A100s | Original queries | Reduced queries |
| :--- | ---: | ---: |
| Single pass (ms/event) | 11.659 | 11.415 |
| Five passes (ms/event) | 9.792 | 9.538 |
| Twenty passes (ms/event) | 9.481 | 9.231 |
| Long trial range (ms/event) | 9.479 to 9.481 | 9.227 to 9.234 |
| Five passes with hits off (ms/event) | 9.520 | 9.270 |
| Maximum bank latency over long trials (ms) | 1,470 | 1,417 |
| Preparation of the distinct bank (ms) | 42.94 | 44.05 |

The transfer clock includes copies, hit digest checks, verifying
the sums and the final drain. Both configurations allocated at
most 31.30 GB per GPU. Preparing 128 new inputs at the rate
measured in job 63111467 would take 0.344 ms per event. With no
overlap, adding that cost to the longer stream would give
9.575 ms per event. This is a serial scenario. It still excludes
decoding and further tracking.

The two configurations in job 63111467 agreed on all four
partition digests. None of those digests matched job 63110285.
The within-build checks therefore establish consistency of the
scheduling changes only. The live engine requires independent
validation. The executable in
`build-63111463-overlap/replay` has SHA256
`999ee6102d24417742a298cc07c910e2dba29d51fa7b203214b8d7d769001b0d`.

## Restoring flags at suspension

Job 63112018 used the same GPU binary as job 63109488.
Job 63112053 verified 128 unchanged contribution files and all
28,196,658 native deposits against the saved detector outputs.
The observer recorded 78,432 restorations of the threshold flag,
including any repeated suspensions. No suspended reasons remained
at event end. The flags are inputs to the original full-truth
selection. A restored flag need not produce a stored particle.

| Development records | CPU 63091925 | Prior reader 63109488 | Restored reader 63112018 |
| :--- | ---: | ---: | ---: |
| Truth particles | 982,746 | 975,236 | 984,093 |
| High momentum electrons and positrons born inside the entry cylinder | 19,119 | 11,613 | 18,481 |
| Photons linked to other species' deposits | 10,758 | 13,011 | 10,849 |

Jobs 63111923 and 63112053 provided the category comparisons.
The observed recovery supports the suspension diagnosis. It
does not demonstrate equivalence. The manifest is
`p3-reason-63112053/large.sha256` under the Astra directory,
SHA256 `7b154782ab52345fdf0b93591fd79ff59dc1962a81a3c703462f87b514afc9ef`.

## Host concurrency result

Job 63112483 used the restored reader and the same bank as job
63109514. Job 63112485 verified that the native eight-thread and
sixteen-thread configurations agreed in all collections and
contribution files.

| Job 63112483, worker threads per GPU | Native ms/event | Celeritas ms/event |
| :--- | ---: | ---: |
| 8 | 196.48 | 83.23 |
| 16 | 155.60 | 84.67 |

The 32-thread case did not meet the requested concurrency. Only
23 to 25 native threads per GPU received events. All events
finished but I excluded that timing. Job 63112483 exited with
a failure on that check. The earlier two configurations completed
their checks. The manifests in `p3-edm-63112485/` have these
SHA256 digests.

| File | Digest |
| :--- | :--- |
| `w8/large.sha256` | `468588960a2ff0b7a9df3d9b4039a91c7025272742552c0b1954cc9154cd457d` |
| `external.sha256` | `88c3863a411b28f1ce8a983109a3b74271c5cfec0f63cf67808d9dc224ba126f` |

## Evolving execution schedules in the live service

Transfer the standalone changes in job 63111467 to the live
graph. The program family has seven binary settings and three
additional choices. The low bits select the tiled charged
queue, the shortened preliminary rate query and leaf clearance.
Two pairs of bits control photon accumulation and the number of
charged steps in sparse queues. Independent choices select the
join point, persisting placement cache and asynchronous response
service. The same CUDA and host binaries run every program
in this family. None of these options changes the physics list,
cuts, truth, readout, stopping conditions or storage limits.

The first population contains the previous settings, a version
with every new query checked against the general navigator,
and a spread of schedules with and without asynchronous return.
My forecast is at least 5% less device time but less than 10%
wall improvement on the full 128-event loop. Compare every trial
to the original setting in its own allocation. Disqualify mismatches
in histories, collections, contributions or draw and process counts.
A program with no verified result has no fitness. Select parents by
the ratio of common wall times to the control, cross their settings
and mutate individual options. Use at most six children per batch.
Remeasure the fastest configuration with the original control
and Celeritas. The independent physics gate is still required.

### First schedule population

Use the linked build of job 63113288. The initial program
identifiers are recorded below.

| Trial | Program identifiers |
| :--- | :--- |
| Initial population | 7, 647, 1415, 807, 154, 735 |

Program zero
is the comparison parent in every allocation. The fitness of
an eligible child is the parent event time divided by the child
time. This rank applies only to the fixed workload. Retain the
earlier predictions and hard identity checks. Recombine the
charge settings of one of the three best eligible parents with
the branch settings of another. Fill out the population with
single-bit changes using the seed recorded by the program.
When no child beats the control retain zero as a parent.
Do not use physics outcomes as the fitness signal.

### Checking the first mutation

During program 7 also check each specialized clearance against
the full query on the live inputs. Mark that configuration as
a diagnostic in the timing record. Do not accept an optimization
which relies on that calculation unless the check passes.

## Lossless pairs of passive charged steps

In the bank loop of job 63109514 the service returned 65.08 GB
to the readers. Pack two successive steps inside a passive
volume into one transfer record. Each step still receives its
own Geant4 callback in the original order. No interaction,
boundary, secondary or return can be removed. Keep the first
packet of each history as an anchor. Require the exact previous
end, consecutive step numbers and a predictable random-counter
advance. Any exception keeps the full records.

Compare ordinary transfers, an encoder checking every decoded
field against the original trace on the GPU and the same encoder
without the extra check. Compare every field of the final
collections and every raw deposit on the CPU. Require nonzero
pairs, the same pair counts on both encoded runs and an exact
accounting of saved bytes. I expect 2% to 10% fewer transfer
bytes. Both callbacks still run, so I predict wall time between
2% faster and 4% slower.

## Replication of sustained delivery

Job 63112440 repeated the binary and inputs of job 63111467
on a different allocation. The complete reduced-query variant
took 9.110 ms per event over twenty passes. Using just the
rate change, leaving the original geometry clearance query,
gave 9.251 ms. Each program passed 28 keyed checks and matched
the same four partition digests and counts as job 63111467.

| Job 63112440 | Both changes | Rate lookup only |
| :--- | ---: | ---: |
| One pass (ms/event) | 11.323 | 11.480 |
| Five passes (ms/event) | 9.446 | 9.588 |
| Twenty passes (ms/event) | 9.110 | 9.251 |
| Five passes without hits (ms/event) | 9.157 | 9.297 |
| Preparation per distinct bank (ms) | 44.69 | 43.11 |

## Independent test with full-truth suspension bookkeeping

Job 63112417 ran the four fresh files with the same binaries as
job 63112018. It used 481.81 ms per complete detector event and
matched 113,234,821 native deposits in process. The independent
readback in job 63112424 found all of them in the output. Every
window, link and collection check passed. Two late annihilations
ended with both photons rejected by the official stack.

Job 63112424 matched the 512 new events against CPU Geant4.
All 66 uncertainty estimates agreed with the independent
derivative checks. No quantity passed. There were 64 unresolved
quantities and two nominal failures in detector 4 tracker
counts. Neither failed at family-wise significance. Even the
matched fraction had a half-width of 0.157%, larger than the
full tolerance. Under the unchanged-variance projection, only
13 quantities reach 90% power at the size of the full archive.
These results cannot be pooled with the earlier implementation.

The production manifest is `p3-gate-63112424/production.sha256`
under the Astra directory, SHA256
`4b4ed15fd16bc02cf0d1a5f474d4544fc8938693d46aeb2c41656b1de15fbd6a`.
Reconstruction recorded revision `e94395ed` with the worktree
flagged dirty. The uncommitted files included delivery results
and the saved production counters. The reconstruction drivers
and gate were unchanged.

## Streamed packet result

Job 63112724 measured 203.51 ms per event with the original
reader and 142.12 ms with streamed playback. The same Celeritas
loop took 80.60 ms. The original reader was slower in this
allocation than in job 63112483. The wall comparison is a single
pair. The mean worker drain outside the service fell from
1,583 to 1,352 ms, within the forecast. Job 63112730 verified
the complete output, process and draw counts and each raw deposit.
The manifest `p3-edm-63112730/stream/large.sha256` has SHA256
`94f9765fd33ba9e70c9bf4c673d422eb640cd60af799989690fc82fb379f32e1`.

## Longer live event loop

The 128-event test in job 63112483 gives only two events per
worker at full physical core count. The last occupied worker
can set the clock for all four cards. Measure the same matched
engines on a longer bank of 512 distinct generator inputs. Use
the first 128 events of each file in job 63109497, already
used for development. Do not use the bank for an independent
physics decision.

Record just the births and first entries on a new CPU Geant4 run.
Retain the start of a photon flight even if its first planes were
walked without a callback. Use the first 16 events from the old
recording to require byte identity with the bank in job 63107126
and collection identity with the CPU run. Require all event
headers and track counts to agree with Geant4. I expect about
20 million incident particles. Measure the complete event loop,
including final drain. At 16 host threads per card I expect a
smaller wall cost per event than job 63112483 for native and
under 90 ms per event for Celeritas. Require identical inputs
and worker placement in each pair.

## Indexing the actual placement path on the host

Job 63112846 finished both sets of cycle recordings but the
post-run image could not mount its data path. Job 63113600
recovered the recordings with the same PGO libraries. The
profile showed 7.25% of native host user-cycle samples in the
tree lookup on vector keys. Another 2.89% were at the Geant4
touchable volume getter. Each candidate placement must distinguish
repeated staves and their entire sequence of copy numbers.

Use the physical ID to predict depth and child ordinal. Walk from
the envelope to the leaf and confirm every physical ID, copy
number and parent index. Keep the original map on ambiguity.
Compare with every stored Geant4 touchable during initialization
and with the original map on every query of a checked run.
Reuse the result inside entry processing. I predict 4% to 9%
less host CPU time on the 128 events. Reject this change on any
difference from the original physical paths or stored output.

## Asynchronous response result

Job 63112725 ran the same control and asynchronous service on a
single node. Each card had four output banks with two compute
workspaces. The asynchronous service reduced wall time by 12.74%.
It still took more time than Celeritas. Job 63112731 verified
all 37 saved collections, contribution files, per-event process
and draw histograms and counts against the control.

| Job 63112725 on the 128-event bank | ms/event |
| :--- | ---: |
| Celeritas | 77.60 |
| Native streaming reader with the default transfer policy | 140.85 |
| Native streaming reader with asynchronous copies | 122.91 |

The manifest is `p3-edm-63112731/async/large.sha256`, SHA256
`59f31204ef3e5d77ac4b86bbf4a23b6df26d1d5e71356035362c73ce59baca87`.

### Where the CPU cycles went

The profile of job 63112846 sampled the live reader from job
63112442. It predates streaming playback and uses restored truth
flags. The post-run symbol staging step failed because its container
could not mount a data directory. Job 63113600 processed all
eight original profile files using the same PGO builds. It copied
117 shared objects. Some driver symbols were unavailable. Counts
include unresolved samples.

| Host profile in job 63113600 | Native | Celeritas |
| :--- | ---: | ---: |
| Event-loop user-cycle samples | 122,196 | 88,657 |
| Samples in the CUDA driver or runtime | 6.9% | 54.3% |
| Geant4 excluding separate stack and truth categories | 28.2% | 5.3% |
| Allocation | 6.1% | 1.1% |
| Other or unresolved instruction | 12.2% | 27.8% |

Of the native samples in job 63113600, 53.6% had the native
bridge on their available stack without an enclosing service
classification. The hottest instruction group inside the bridge
was packet playback at 12.15%. Do not add stack shares to
instruction shares or treat active driver time as GPU time.
The manifest `p3-fold-63113600/large.sha256` has SHA256
`eefab6af89477f3e8889c0a899990d5e4bfd056d03433fddf7378cfbc6f0951f`.

## Recovering the first scheduling control

The parent command of job 63113473 exited at a shell parse
error after all native and Celeritas workers had written successful
end markers. I changed the shared launcher as the job ran.
The original failure remains recorded. A separate CPU job will
check all eight end markers, configuration, event keys, worker
counts and file comparisons before deriving the parent clock from
the existing benchmark counters. No rerun is combined with those
times. New batches take a private snapshot of the launcher.

Job 63113068 also lost one case to this edit before startup
and another to an interrupted filesystem operation. Neither
can be recovered as a measurement. Repeat the combinations
using the same forecasts after verifying the shadow map.

## Reinitializing one step per host worker

Each worker in the streamed reader consumes callbacks serially.
Reuse the worker's private Geant4 step and secondary vector
across histories. Use the same initialization for every track
and require the secondary vector to be empty at the start.
Independently avoid assigning identical touchable handles
when a step stays in the same physical placement. Do not skip
a hit, user action, daughter or tracking callback.

Compare each change separately and both together to the same
streaming reader. I predict 3% to 8% less worker time outside
exchange for the two changes together. Require bit identity
of the event and hit outputs and the original histogram checks.
Combine with direct interior playback and the two checked index
changes only after their controls. Validate combinations with
the asynchronous scheduler against their own binary controls.

## Keep worker memory near its GPU

Job 63113544 used the asynchronous service without placement
constraints. In the next comparison, run both engines under each
placement with 16 Geant4 workers per GPU and the same input and
seeds as job 63113544. Compare the unrestricted allocation with
one NUMA domain per GPU, using either both hardware threads or
one per physical core. Read the topology on the allocated node,
require disjoint domains covering the node and verify the PCI
bus reported by the device service for each process. Use PCI
bus ordering for both engines in every arm.

I predict the faster local allocation saves 5% to 15% of native
wall time against the unrestricted control, with less benefit
to Celeritas. Verify output identity, contribution files and
histograms before using the local clocks. Compare both engines
within each placement and report their best settings separately.

The older job scripts already queued for jobs 63113601 and
63113775 still read the shared launcher. My edit to add CPU
placement affected both controls after the workers finished.
The launchers exited with code 127. Apply the same recovery
as for job 63113473, preserving the original failures and testing
all eight end markers, settings and file checks. Do not infer
a result if any worker or check is missing. The remaining
population jobs use the private launcher.

## More events in flight on the long bank

In job 63113544 the asynchronous worker averaged 4.20 seconds
per event including 0.47 seconds in the device exchange. Sixteen
workers per GPU occupy one hardware thread per physical core
on average. Use the 512 distinct events of job 63113690.
Test 24, then 32 active workers per card. I predict the first
setting reduces the matched native clock by up to 10% against
job 63113872. I expect 32 to be slower due to memory contention. Compare to Celeritas
at each concurrency with the same layout. Reject any configuration
that fails to use every configured worker. Require identity
of saved native output and raw contributions with the 16-worker
run and verify all distinct headers for both engines.

## Retire completed secondaries during stacking

The GPU already reports which subthreshold daughter tracks ran
to completion without a hit, further daughters, late cutoff or
hand-back. Job 63113544 pushes these daughters on the Geant4
stack, looks them up again and deletes them on their next
tracking turn. Try completing the bookkeeping during the same
call that stacks all of a parent's daughters.

Pass every daughter through Geant4's ID assignment, the official
electron drop action and the time window as before. Only a
pointer already on the private list of completed histories may
be disposed of at this point. The Geant4 stack owns the object
and uses its fKill disposition for deletion. No path length,
particle energy or material estimate can assign a track to this
list. Fail on any missing disposition, unexpected status or
leftover entry. Check the retired counts against the original
empty-history counts in every event. Require full output, draw,
work and process identity as before.

I predict 5% to 12% lower worker time outside exchange on the
128-event comparison. Test with both exchange policies, then
combine only verified changes.

## Crossing the fastest schedules

The six variants in job 63113473 passed the collection,
contribution and counter tests in job 63113979. The control
clock was recovered from the original workers as described above.
The [lineage and scores](https://github.com/murnanedaniel/Geant5/blob/0fe0b790851b53a466a543537dbf1942f6e7e130/results/gpu-native-2026-12-13/host1.json)
distinguish regression fitness from a physics verdict.

| Job 63113473, 128 events | ms/event |
| :--- | ---: |
| Celeritas | 83.04 |
| Parent 0 | 142.04 |
| Clearance check 7, excluded from selection | 140.24 |
| 647 | 132.42 |
| 1415 | 121.73 |
| 807 | 122.08 |
| 154 | 143.80 |
| 735 | 136.92 |

Cross the three fastest eligible programs and apply the recorded
schedule mutations. Use transport build
63113288, the same work and the same output checks.

| Control | Crosses | Mutations |
| :--- | :--- | :--- |
| 0 | 775, 679 | 815, 655, 805, 806 |

I predict an asynchronous candidate will lead, between
115 and 128 ms per event. A smaller observed clock on a different
node alone cannot establish an improvement.

## Host control results

Each row used the 128 different events in the bank of job
63107126. Times in ms per event include all workers from the
first event start to the last event end through DD4hep.
Rows with different jobs may have different node conditions.
The [worker times, eligible variants and file digests](https://github.com/murnanedaniel/Geant5/blob/0fe0b790851b53a466a543537dbf1942f6e7e130/results/gpu-native-2026-12-13/host-controls.csv)
include the incomplete cases with blank clocks. The digest
columns point to `p3-edm-{cpu}/external.sha256` and
`p3-edm-{cpu}/{variant}/large.sha256` under
`Geant5_work/gpu/astra/`.

| GPU job | Output checks | Change | Control | Modified | Celeritas |
| :--- | :--- | :--- | ---: | ---: | ---: |
| 63113068 | 63113075 | Flat child table | 154.90 | 146.11 | 87.37 |
| 63113068 | 63113075 | Dense root map alone | 154.90 | 148.96 | 87.37 |
| 63113304 | 63113307 | Interior births | 149.63 | 143.51 | 85.60 |
| 63113544 | 63113548 | Asynchronous service | 142.47 | 122.51 | 81.92 |
| 63113544 | 63113548 | Asynchronous with both tables | 142.47 | 125.61 | 81.92 |
| 63113601 | 63114363 | Paired passive steps | 143.40 | 135.42 | 85.95 |

Job 63113304 took the same 40,390,798 interior births on the
checked and direct paths. Job 63113601 paired 39,338,728 steps
with their successors in each of the checked and timed paths.
The per-event byte difference was exactly 192 bytes per pair.
The original parent shell in job 63113601 failed as recorded
above. Job 63114363 checked the recovered control and both
variants. Combining changes can lose time, as in job 63113544.

## Reusing the physical volume at hand-back

Keep the full Geant4 search and a fresh touchable when a track
leaves the calorimeter. Cache only the result within this step.
For pre and post points sharing the same touchable use its
current top volume once. Pass the verified entry placement
directly into the particle constructor. Check every fast
volume, placement and lookup against the ordinary Geant4
accessors before considering the timed version.

I predict 1% to 4% less host CPU time per worker and up to
2% lower wall time against the direct path reader. Test the
combination with completed daughter retirement only after
individual output checks. Keep the full ID, process, hit and
collection checks for every change.

## Combining transfers and asynchronous execution

Build two services. The first joins up to two waiting events
on one GPU graph and shares its immutable response until both
readers have finished. Never wait for a second event. Require
two different event keys and at most 65,536 input tracks for a
pair. Check the key of every history, separate root ranges,
packet budgets and final callback ownership. Energy closure
is per shared graph with the individual step checks retained.
Charge bytes and graph time once. Each worker still measures
its elapsed time waiting.

Job 63109734 paired 176 of 980 requests synchronously.
Against the asynchronous control in the new binary I expect
5% to 20% of requests to pair and a wall time within 3% either
way. The second service tests the passive packet compression
of job 63113601 during asynchronous delivery. I predict the
same 39,338,728 pairs and within 5% of the uncompressed clock.
The two binaries each get their own control. Repeat the
bitwise checks, raw comparisons, stack accounting and histogram
checks in both. Any mismatch disqualifies that change.

## Placement check result

Job 63113775 checked 29,574 nodes per worker with the original
path comparison enabled. Job 63114365 recovered the completed
control after the launcher failure and checked all variants.
The following clocks are per event.

| Job 63113775 | ms |
| :--- | ---: |
| Control | 143.25 |
| Physical path reader | 132.49 |
| Adding dense IDs and flat child storage | 132.04 |
| Adding the interior path | 130.99 |
| Celeritas | 84.89 |

The comparison and recheck
of the interrupted streaming case both matched.

CPU build 63114793 omitted a shared random number header from
the sealed source tree. Rebuild both services including this
header and the shared physics table declaration. This build
failure produced no measurement.

## Fresh delivery on the longer input

Job 63112440's fastest clock repeats identical events and
excludes grouping. Use the 512 distinct inputs from job 63113690.
Start with the original bank in host memory and charge energy
sums, grouping, copies to pinned buffers, upload, transport,
sorting, transmission and receipt checks to each pass. Keep
the original event number in the random stream. Balance
incident energy over twenty groups across four GPUs.
Require 512 unique event numbers, all input records, all
original closure checks and under 32 GB allocated per card.

Check the GPU unpacker against host-expanded particles, the
GPU models against the full layout, both transfer slots and
a full decode and ancestry traversal per group before timing.
Time five trials after warm-up. Charge the entire final drain.
Report separate one-pass and four-pass medians. Every pass
repeats preparation. Host reconstruction of the compact fields
and Geant4 continuation remain outside this delivery clock.
I expect 9.6 to 11.0 ms per event because the last group drains
without overlap. A capacity error invalidates that partitioning.

## Locality result and faster long-bank playback

Job 63114262 ran the same 128 different events with 16
workers per GPU. The node had four 80 GB A100s. Job
63114268 verified both native variants against the unrestricted
run. The [actual CPU masks and device buses](https://github.com/murnanedaniel/Geant5/blob/fd813049695ac18b151d4924cf7a437800cf84bb/results/gpu-native-2026-12-13/affinity.csv)
were consistent with the requested NUMA domains.

| Job 63114262 | Native ms/event | Celeritas ms/event |
| :--- | ---: | ---: |
| Unrestricted | 125.49 | 82.82 |
| Both hardware threads on each local core | 131.15 | 99.52 |
| One hardware thread per local core | 125.22 | 84.14 |

Neither local configuration reached the predicted improvement.
Keep unrestricted placement. Test the combined path reader of
job 63113775 and its checked interior placement in the asynchronous
service at 24 workers per card. Job 63114383 measured 86.49
ms per native event, pending output checks at the time of
this forecast. I predict 77 to 83 ms on the same 512 events
with this change. Compare against Celeritas in the same job.
Require the same input, PGO stack and device library hashes
as job 63113872. Check every native output collection and
contribution file against that run. Include all draw and process
counts, allowing for regrouping of workers.

## Longer run with the placement reader

Job 63115260 took 80.39 ms/event with placement reuse against
78.64 with Celeritas. Job 63115267 verified all 512 native
events against job 63113872. Test 32 workers per card with the
same reader. I expect 75 to 81 ms per event and predict that
the two engines will be within 5% of one another. Repeat at
both 24 and 32 workers with the engine order reversed. Require
all four independently checked device identities and every
event, draw histogram, contribution and collection comparison
again. An isolated faster timing warrants replication.

## Third scheduling population

All six children of job 63114567 passed the output tests
in job 63114569. Carry forward the same control and work.
I predict the fastest of the following six candidates is
within 5% of the best native clock in job 63113473.

| Control | Offspring |
| :--- | :--- |
| 0 | 1411, 871, 1431, 774, 823, 822 |

## Fresh delivery schedule search

Job 63115107 measured 10.361 ms/event for one fresh pass and
10.353 for repeated complete passes. Both include input grouping,
packing and receipt checks. The first clock includes a median
114.5 ms preparing the 512 events. Reserve a quarter of one
average group's work from each final group to shorten the drain.

Test a full record control with that grouping, then three variants
that write only encoded birth and end records. Overlap host packing
of later groups with the first graph. Retain the first variant's
single charged step per wave, try up to eight steps in the sparse
tail of the second and lower the photon carry threshold to 131,072
in the third. Compare every decoded group to its independently
generated full records by key on the slot used during timing.
Require exact work, lineage, output and input checks before
scoring each schedule. Predict 9.6 to 10.1 ms/event for the
best of these on a fresh pass. If the geometry or queue
checks fail, reject that configuration.

## Reuse exact scores and tune the reader

Job 63114921 measured 107.00 ms per event with the asynchronous
interior path. Use that binary as the control for another
128-event population with identical device code. Where the
entire step input agrees, reuse the score evaluated as the
packet was read. Recompute if the pre-point or deposit changed
and retain all DD4hep hit callbacks. Separately test the
reusable step with that path, target the node's CPU architecture
when compiling the reader, and test link-time optimization.
Keep strict floating point and disable contraction. Check the
actual compile flags. Test a combination of the score, reused
step and targeted reader. I predict the fastest will take
between 98 and 110 ms/event on this short set. Discard any
variant changing a single contribution, collection, histogram
or work count.

## Full golden event on CPU and GPU nodes

Start at the HepMC files of job 63113690, with the first 128
events per file and the run numbers as seeds. Do not inject a
calorimeter bank. Include hadronic transport, tracking, all
detectors, hand-back, truth, readout and event writing. Report
two time intervals. The event loop starts at the earliest
worker and ends with the last event on the node. The outer
clock starts before launching all four images and runs through
the last process exit. Both include the saved event files.
Neither includes the subsequent file audits or reconstruction.

Compare the production CPU stack on 128 physical cores against
a GPU node with 64 physical cores and four A100s. Start with
32 workers per process on each node and measure native and
Celeritas on the same GPU allocation. Reverse the GPU order
and vary concurrency if the clocks warrant it. Celeritas uses
its measured offload configuration, including the standard RZ
field map, subject to the limitations on the main page.

| Predicted node ms per complete event | Loop | Launch through exit |
| :--- | ---: | ---: |
| CPU | 95 to 150 | 190 to 400 |
| Native GPU | 115 to 190 | 235 to 510 |
| Celeritas | 100 to 180 | 220 to 490 |

Require the same input and production library digests, complete
worker sets and headers, active cuts and window, and the native
contribution and truth checks. Compare the CPU output to the
saved CPU replay from job 63112873. These development
inputs are excluded from independent validation.

## Begin a shower before the root queue closes

Job 63117460 used the asynchronous interior path. Its workers
still wait for the complete first bank before dispatching any
root. Give a helper thread a fixed prefix of roots as soon as
it fills. Give a second helper the suffix when Geant4 flushes
the queue. The original Geant4 worker owns all callbacks.
It can dispatch the prefix while the suffix is running. Hold
both response leases until the last dependent daughter has
been processed. Never let the helper read Geant4 state.

Use one binary and the same 128 different events as job
63114921. Compare no split, a split only on flush, and early
submission at the following counts. Require the original
root order, all event keys, identical saved output and work,
empty completion budgets and actual overlap in the service logs.
A service interval includes waiting for the device.

| Arm | Roots in the first request |
| :--- | ---: |
| On flush | 8192 |
| Early submissions | 4096, 8192, 16384 |

I predict at least one early arm reduces the native clock by
5% to 15%. A second small graph can cost more than the wait
it saves. If so, restrict the split to the longest banks.

## Emit calorimeter columns directly

Keep the same grouping and charged models as job 63115107.
Build contribution columns and cell relations directly in the
two reusable output buffers. Preserve every owner, deposit,
position and time. Use a stable sort by track within cells and
check strict order, including step number, on every emission.
Start the ancestry download while sorting. Check the full
decoded cells, hits, owner keys, birth records and returns
against the independently generated control before timing.

I forecast 9.85 to 10.5 ms/event on fresh input and about 35%
fewer hit bytes. The target is still 9.3 ms. This path ends
at receipt of the columns and does not write an EDM4hep file
or remap Geant4 truth. Those costs belong to the live test.

## One cooperative grid per bank

Keep the original grouping from job 63115107 and the same
binary for three settings. The control uses the existing graph.
The first candidate uses a persistent cooperative grid with
warp queues, and stages navigation before charged sampling.
The second folds that navigation into the sampling warp.
Retain separate photon, retry and collision work and preserve
the random stream of each track.

Measure occupancy on the allocated GPU, cap the grid at the
concurrent block limit and require cooperative launch. Before
scoring, compare the keyed particles, all decoded transfers,
cell spans, hits, end states and ancestry for all twenty groups
against the original graph in the same binary. Keep the
original energy and capacity guards. I predict the faster
candidate at 10.1 ms per event with a range of 9.2 to 13.8.
A single register-heavy kernel may reduce occupancy enough
to negate the launch savings.

### Seed check on the first full-node test

The CPU run in job 63117650 measured 123.01 ms/event in
the event loop and 208.51 ms through process exit. Job
63117688 verified every stored event against job 63112873.
The new GPU driver passed the run number as its base shower
seed. The bridge already adds the worker directory suffix.
Job 63117651 rejected the resulting event keys. Exclude the
timing. Subtract the suffix from the base before launch and
keep the original per-key check. Repeat the same GPU pair
and the reverse launch order under the same prediction.

### Retry the schedule transition

Job 63117574 completed its full-record control but the host
process faulted before any compact schedule reached timing.
The last successful line was the last control trial. The log
does not identify the faulting instruction. Exclude this
allocation. Create the replacement CUDA graphs one device at
a time, keep the original execution handles valid and add
stage markers and a failure trace. Preserve the forecast,
preflight, trials and timing boundaries.

### Full CPU concurrency

Job 63117650 used one worker per physical CPU core. Its
matching stock replay used 42 threads per process in job
63112873. Repeat the full-node test at that setting and
with both hardware threads per core. Keep four simultaneous
processes and all 512 events with the same output and seed
checks. I expect the event clock at 42 workers to improve by
5% to 12% over the first measurement. I expect 64 to fall
within 10% of that clock. Compare both clocks for all eligible
layouts, including any that lose time. These are CPU timing
controls for the full-event comparison.

## Keep a nearly full warp together for another interior step

The first charged lookup in a wave gets a staged boundary.
An extra step in the same thread has to query geometry again
but saves a queue round trip. Allow just one extra step when
at least 24 lanes still have a live, nonzero, interior charge
in the original placement. This changes only when a track
runs. Call the full step model with the new state and streams.
Every other live track is requeued as before.

Separately split the charged energy groups more finely below
the existing transition to high energy. These thresholds only
index queue bins. Test finer groups, warp continuation, then
both together. Use the shorter last group and compact
preflight of job 63117574 with the serial graph repair.
The forecast for the best program is 9.5 to 10.2 ms/event.
Check every charge, ancestor, hit, field, transfer and terminal
key against the original graph in each preflight. Reject a
schedule on any change to these records.

### Host compiler retry

Job 63117694 rejected a targeted reader at initialization.
The Geant5 zero-field guard found one fused multiply-add in
the library despite the contraction flag. Keep that guard
unaltered. Disable both FMA instruction sets in the compiler
target as well as floating-point contraction. Require the
same guard, output checks and forecast for the retry.

## Overlap device and DD4hep setup

The native arm of job 63117887 took 106.90 ms per complete
event inside the loop but 221.78 ms including launch and exit.
Load the exact same library in the same Python process and
start the GPU service in one helper thread while the main
thread loads the steering and initializes Geant4. The production
worker still opens the same shared service and waits for its
initialization guard. Reject a missing or late readiness marker.

Use the same 512 events and repeat both engine orders. I predict
the launch-through-exit clock falls by 10 to 25 ms/event, with
the event loop within 5% of the ordinary reader. Compare every
native collection and raw deposit against the ordinary process
before accepting any change. Include the entire helper lifetime
in the outer clock.

## Amortize initialization over distinct complete events

Job 63117887 measured 106.90 ms/event in the native event
loop and 221.78 through process exit. Its output audit still
has to finish. Job 63117944 gave the fastest CPU event clock
at 42 workers per process. Use the same generator files and
double the prefix to the 256 events per process already
verified in job 63112873. Preserve the run-number seeds,
same DD4hep stack, output and time window.

I predict 95 to 115 ms per full event in the native loop.
I expect 150 to 180 including launch through process exit.
Use 32 workers per GPU. I expect Celeritas within 8% of
the native loop and the stock CPU node between 105 and
125 ms per event in the loop. Verify the CPU output by
fingerprint and the native output against saved events for
the original prefix. Include the readout checks and full
deposit audit on all events.

## Where the fresh delivery time goes

Collect CUDA activity records for all four cards in a complete
fresh pass after warmup. Use the grouping, full preflight and
timed receipt checks of job 63115107. Report overlapping
kernels separately and assign idle intervals only after taking
the union of all activities per device. Do not use profiled
elapsed time as a speed result. Exclude a capture if CUPTI
drops records or lacks the conditional graph launches.

I predict charged updates and staged boundary navigation
together account for over half the sum of kernel durations.
I expect the final copy and host-side checks to consume less
than 10% of the full elapsed clock.

## Write the final ancestry directly into pinned memory

Job 63117850 reduced the hit and cell transfer volume by
37.36%, but the single pass through delivery still took
10.116 ms per event. Its final group has no succeeding
transport to hide the transfer of births and ends. Use mapped
pinned storage for just those records and the polarization
array in that last group. Keep ordinary DMA in every other
group. Require the original worst-case capacities. Wait for
stream completion before any CPU access. Run the same vertex,
hit, cell and keyed ancestry preflights for every slot.

I predict 9.8 to 10.3 ms per event, depending on the cost of
small writes over PCIe. Run direct and ordinary column delivery
with the same binary. A failed decode or field mismatch rejects
the program.

### Persistent grid rejection

Job 63117890 failed on its first four groups. The final keyed
comparisons reported 1,505,362 to 1,528,984 differences per
group after the earlier ancestry and count checks. Discard
the program without timing. The counts cannot distinguish
compiler differences from a logic error. Retry using common
out-of-line charged, flight, collision and commit functions
for the reference and grid. Keep the arithmetic settings.
Record the first differing byte per category if a difference
remains. The original prediction and complete comparison
remain in force. Require all groups to pass before timing.

## Host scheduling results

All clocks in this section use the shorter 128-event bank of
job 63107126. The [control and variant records](https://github.com/murnanedaniel/Geant5/blob/797510a7b059bc1e8d070e2b004311f47906f8df/results/gpu-native-2026-12-13/host-controls.csv)
have the input build, control timing, audit job, status and
checksums. Rows with failed launches have no eligible time.

| Job | Audit | Change | Control ms/event | Changed ms/event |
| :--- | :--- | :--- | ---: | ---: |
| 63114170 | 63114175 | Reuse worker step | 141.36 | 136.33 |
| 63114170 | 63114175 | Reuse touchables | 141.36 | 142.03 |
| 63114915 | 63114919 | Complete empty daughters at stacking | 139.25 | 156.18 |
| 63114921 | 63114926 | Same change on the asynchronous reader | 122.36 | 132.98 |
| 63114921 | 63114926 | Asynchronous direct placement and interior paths | 122.36 | 107.00 |
| 63117449 | 63117454 | Pair waiting asynchronous requests | 200.10 | 128.34 |
| 63117451 | 63117455 | Asynchronous passive compression | 121.97 | 122.87 |
| 63117694 | 63117697 | Reuse identical score | 106.60 | 104.62 |
| 63117694 | 63117697 | Link-time optimization | 106.60 | 107.76 |

Job 63117449 paired 84 requests out of 980. The separate
request control in that allocation was slow even by earlier
synchronous timings. The paired result was still slower than
the original asynchronous service in job 63113544. In job
63117451 the compression was exact but added time. The
specialized local build in job 63117694 failed the field
check, so job 63117697 rejected it while verifying four
other variants separately.

Job 63117820 tested overlap of delivery and Geant4 callbacks
during one event. Job 63117825 matched every recombined
request and output. Overlap includes time waiting for service
admission. The [split records](https://github.com/murnanedaniel/Geant5/tree/797510a7b059bc1e8d070e2b004311f47906f8df/results/gpu-native-2026-12-13/63117825)
show that overlapping work did not reduce elapsed time.

| Job 63117820 | Events split | Worker intervals with overlap | ms/event |
| :--- | ---: | ---: | ---: |
| Single request | 0 | 0 | 109.97 |
| Split at flush | 128 | 128 | 112.91 |
| Early after 4,096 | 128 | 120 | 113.71 |
| Early after 8,192 | 128 | 115 | 113.23 |
| Early after 16,384 | 127 | 102 | 115.75 |

The [schedule archive](https://github.com/murnanedaniel/Geant5/blob/797510a7b059bc1e8d070e2b004311f47906f8df/results/gpu-native-2026-12-13/host3.json)
includes all evaluated programs and the proposed next
generation. The search did not improve the direct reader.
Its fastest eligible program in job 63114567 took 123.63
ms/event. The best in job 63117462 took 123.18.
Jobs 63114569 and 63117467 checked those outputs. The direct
reader and asynchronous service came from explicit code
changes, independently of the scheduling search.

## Can the independent decision be attached to the speed build?

The fastest live reader uses a different compiled service from
the independent physics run in job 63112417. Run the fast
service on those same 512 events and run seeds. Check the
original source digests, all 37 event collections and every
raw contribution file against the digest manifest of job
63112424. Keep truth link and readout audits active. I expect
the fast service to preserve event counts but predict at least
one differing collection due to the separate compilation.

A bitwise match would carry the earlier **failure** to the
speed build. A difference requires separate testing. Reuse of
this input cannot create a new independent physics result.

## Output staging and a second startup trial

The first process of job 63118150 accumulated 184.5 seconds
in the DD4hep writer and its lock across workers. It had
accumulated 69.8 seconds in job 63117887. This measure
overlaps between workers. The early service was already
ready before the first event. The observation does not
establish why the writer took longer.

Repeat with Celeritas first. Separately, return to the ordinary
service start and have each process write its EDM4hep file to
local storage. Copy every completed file to its permanent
directory, compare every byte, and charge that time to
launch through exit. Keep the auxiliary raw contributions in
their usual shared storage. Use the same policy for both GPU
arms. Also test staging for the fastest stock CPU layout.
Use only the 512-event dataset in this experiment. Require
the usual output, link and contribution checks. I predict
a saving of 2% to 8% in the event loop and at most 5% on
the outer clock.

### Separate CUDA capture from parallel verification

Job 63118292 stopped during preparation. CUDA rejected an
operation during stream capture. Global capture on one device
could overlap allocation, other captures or verification on
another. Join all workers first, create the graphs serially,
then launch the parallel preflights. Apply the same separation
to the optional column layouts. The task and forecast remain
the same. No timing is accepted from job 63118292.

## Restrict the comparison engine to calorimeter regions

The Celeritas arm of job 63117887 had 4,732,988 tracker
and muon hits. The native arm had 3,291,451. Test the same
linked Celeritas build in its region mode with the four
calorimeter regions and both absorber regions of the
official electron drop. Preserve the field map, time window,
truth handling, all startup checks and the native reader.
Use Geant4 outside the selected regions. Record the engine
arguments and require a successful region setup, complete hit
files and all CPU readout checks.

I predict more than 150 ms per full event in the Celeritas
loop on these 512 events, or an initialization refusal if
the new absorber regions are unavailable when the fast
simulation manager is installed. A refused configuration
has no score. This control supplements the default comparator
and cannot qualify either engine.

## Lossless step journal

Job 63117451 showed that two-step packing reduced traffic
without improving the wall clock. Try variable-sized records
for the whole response. Give each logical packet a word
offset. Inherit a field only after checking its bits against
the preceding packet, never from the Geant4 replay state.
Use a full record if an integer exceeds its representation.
Keep the complete track, hit, stacking and readout callbacks.

Compare to a same-binary control with the original packet
layout. Verify the encoding against the original on every
device transfer. Require a separate pass comparing the CPU
decoder to the complete downloaded packet stream and checking
the accounting before timing the compact path. Compare the
saved event and contribution files again afterwards.
I expect 36% to 47% fewer step bytes. That would reduce
response traffic overall by 30% to 41%. I predict 98 to 116 ms per event
through DD4hep on the short bank. A byte saving alone does
not establish a speed improvement.

## Refill photon warps inside the flight kernel

Use the direct column output of job 63117850. Index the
adjacent faces by compact slabs. Share rotation matrices
only for bit-identical frames, including signed zero. Retain
the original global position and recompute the local point
at each face. The first variant reuses this geometry. The
second also assigns new rays to lanes that finish their
current flights. A third setting keeps the control kernel
in the same executable.

Check the geometry index against every original frame and
material, then independently verify each direct flight and
its queue assignment before retry processing. Keep all
existing checks of the columns, terminal records and ancestry.
Measure only after all devices and groups pass. I predict
the faster candidate takes 9.88 ms per event with a range
of 9.5 to 10.7 ms. Inspect register use and per-thread
storage for any regression.

## Retry prefix execution during full-event transport

Job 63117820 split almost every event on the short bank.
The full HepMC input has additional CPU work between entries.
Collect roots in reusable contiguous buffers. Allow at most
one helper per event and service the suffix on the original
worker at flush. Test admission after 8,192 roots and check
again every 4,096 if the first attempt cannot proceed.
Require 64 ms spent gathering and fewer than two requests
already outstanding per card. The counter includes waiting
for the service. It is not a CUDA occupancy measurement.

Use a same-binary unsplit control and require output
identity to job 63117887 as well. Verify the origin of
each child, the split totals and the complete EDM4hep output.
A trial without split events cannot demonstrate overlap.
If too few qualify for measurement, reduce the elapsed
threshold to 16 ms. I expect 102 to 108 ms per complete
event and at most 10% less exposed service time.

## Specialize the common charged path in the column graph

Job 63102402 rejected a split that also changed rate queries.
This time leave the two rates, original queues, random draws
and model thresholds unchanged. Route the contiguous section
below 100 MeV to a kernel with the high-energy path removed.
The other section still uses the general kernel, after the
low-energy section to avoid sharing partial sums concurrently.
Verify each particle's assignment before sampling and check
the graph dependencies explicitly.

Use the full control and decoded keyed checks of job 63117850,
including all energy and lineage checks. Predict either a
bitwise rejection from separate code generation or 9.7 to
10.2 ms through fresh delivery. Retry a code-generation
discrepancy using the same out-of-line model on both paths.

## Compact delivery and cooperative retry results

The [graph scheduling retry](https://github.com/murnanedaniel/Geant5/blob/aa87c065d562f4c4f66b5b887bf4912a5cb21e84/results/gpu-native-2026-12-13/63118056/rates.csv)
in job 63118056 passed all four schedules after the change
to graph installation. The experiment cannot establish the
cause of the earlier host fault in job 63117574.

| Job 63118056 | Median fresh ms/event |
| :--- | ---: |
| Smaller last group, full records | 10.297 |
| Overlapped staging and encoded writes | 10.210 |
| More steps in the sparse tail | 10.220 |
| Lower photon carry threshold as well | 10.259 |

The [cooperative retry](https://github.com/murnanedaniel/Geant5/blob/aa87c065d562f4c4f66b5b887bf4912a5cb21e84/results/gpu-native-2026-12-13/63118533/log)
in job 63118533 passed all groups with shared out-of-line
samplers. The earlier program in job 63117890 remains
rejected. Each cooperative grid had 216 blocks of 128 threads.
The kernel used 232 registers and 3,328 local bytes per thread.
The median for one pass was 12.075 ms/event. Four complete
passes gave 12.072 ms/event. The retry is slower than the
columnar delivery of job 63117850. Different compiled programs
preclude assigning the whole difference to launch structure.

## Attribute time across event boundaries

Job 63118150 had more accumulated time in the writer and
its lock than job 63117887. Use the existing worker timestamps
to separate processing an event, the interval from its end to
the start of the next on that worker, and the part of the
node interval outside any measured worker cycle. Report these
as fractions of available worker time. Also report the
readout action's output timer. It overlaps work on other
threads and may straddle the event callback, so never add it
to the preceding partition.

I expect gaps between events to account for at least 10% of
worker capacity in the slower native run. I expect the device
exchange to consume less than 10% of the available worker time
in the ordinary full-event runs. Keep the allocations separate.

Test 16 and 24 workers per GPU on complete events as well
as the 32-worker setting in job 63117887. Fewer workers
can reduce setup and writer contention. I expect the loop
to take 110 to 140 ms per event but the best launch-through-exit
clock to fall below 215 ms per event. Use the same event and
raw record checks against that job and the same setting
for Celeritas in each allocation.

## Search launch sizes for complete delivery

Build 63117910 used 214 registers per thread for the general
charged kernel. A 128-thread block can leave space for fewer
resident warps than a 96-thread block with the same arithmetic.
Select block widths independently for charged sampling, direct
photon flights and the two largest collision grids. Use the
CUDA occupancy query for each selected kernel. Cap the grid
by its original tally storage. The last bit selects either
one resident wave or the largest whole number that fits.

The base graph retains the original output. A compact control
uses the original launch sizes. Require the independent full
record comparison of every group before measuring any mutation.
The first batch explores single changes and one combination.
I predict 9.75 to 10.25 ms per fresh event for the winner.
Use the median of five one-pass trials. Reject any program
with different work, ancestry, returns or contributions.

| Compact control | Initial population |
| :--- | :--- |
| 512 with all size selectors zero | 1, 2, 3, 8, 64, 73, 585 |

Job 63118747 stopped before timing with the CUDA stream
capture error. Its executable was built before the global
capture repair. Rebuild the charged continuation schedules
from the isolated-capture version under the same prediction.

## Retry the mapped tail with coalesced writes

Individual mapped writes in job 63118785 took 12.81 ms/event
in the first one-pass trials. Keep the original device arrays.
At the end of each wave publish a bounded span of completed
records. While the next wave appends new data, issue contiguous
stores of that immutable span to mapped host memory. Require
the copy to finish before the next publication and transfer the
last span before any CPU access. Preflight the final host bytes
against every independently generated full record.

I predict 9.8 to 10.3 ms per fresh event. Compare to direct
columns, measured at 10.116 ms in job 63117850. Neither
variant changes the number of records returned.

### Locate contribution discrepancies between the builds

The completed worker report for run 1046 in job 63118749
matched all stored EDM4hep collections but reported differences
in some auxiliary contribution files. The instrumented build
can record the GPU midpoint where the speed reader recomputes
it on the host. I predict differences confined to midpoints
or stored times and energies rounded by one float step. Compare
all fields of each differing file, including identifiers,
revalidate each digest and require equal lengths for a
row-by-row comparison. A discrepancy remains a discrepancy
even if it is absent from the event file.

## Limit registers only in the charged kernel

Job 63119081 analyzed the profile of job 63119078. Charged
updates and staged boundary navigation accounted for 62% to
64% of the sum of device kernel durations. Durations can overlap. The
charged update alone used 214 registers per thread. Test the
same device function with different launch bounds. Keep
all other kernels, streams, dynamic scheduling, charged bins
and photon branches unchanged. Read back the actual registers
and occupancy from CUDA.

| Program | Charged launch requirement |
| :--- | :--- |
| 1 | Ordinary 128-thread configuration |
| 2 | Target at least three blocks per multiprocessor |
| 3 | Target at least four blocks per multiprocessor |

Use the compact control schedule in job 63118056. I predict
the best variant will take 9.7 to 10.3 ms per fresh event.
Spills or instruction changes could erase any gain or fail
the keyed record check. Never assign a score after a failure.

## Balance full events while preserving event seeds

Job 63119143 found 22% to 25% of available worker seconds
outside measured cycles in the two ordinary native allocations.
Put heavier events first within each process. Rank by source
kinetic energy plus 1 GeV per visible stable particle. Never
use a transport outcome to schedule. Preserve each raw input
event byte for byte, retain the inverse permutation and
restore the source ordinal before event seeding. Verify the
seed state and primary vertices against an identity schedule.
Test 16 development events on CPU first. Require identical
saved collections to the original steering as well.

On success run both schedules through each engine on the
same allocation using 32 workers per GPU. Include source
preparation in the outer clock. Check every generated vertex,
event and raw native contribution before using a clock. I
predict 99 to 105 ms per full event for native transport.
I expect 104 to 111 ms for Celeritas. A different event key
or a failed control invalidates this scheduling change.

## Publish the immutable placement map once per process

In job 63117887 the native launch spent 58.82 seconds outside
the event interval. Build the geometry and path index on
one worker. Keep thread-specific physical volumes, navigation
histories and touchables private. Have the other workers
follow the verified placement plan and check the actual
volume, cuts, transform and cell mapping. Before timing
use a shadow mode with a complete independent geometry walk
and all original placement checks on every worker.

Separately queue only finished, owned summaries for sorting
and writing the auxiliary raw files. Let two output threads
per process drain that queue. Each producer has at most one
outstanding save and joins it before worker destruction.
Keep all Geant4 and DD4hep objects on the original threads.
Measure through final shutdown and check every raw file,
event, histogram, link and service request against the same
binary with ordinary setup and synchronous output.

I predict 1 to 4 seconds saved on setup over the 512-event
launch. With output overlap I expect to save 2 to 6 seconds. The outer
clock could land between 205 and 235 ms per event. A shorter
event clock alone cannot establish a gain here.

### Retry the journal build

The zero-field guard rejected the plugin in job 63119089
before the first event. The journal timing did not run.
Keep the device library and all checks. Rebuild the host with
both FMA instruction sets disabled and target the local CPU
as in the reader compiler retry. The traffic forecast and
required shadow comparisons are unchanged.

## Fresh kernel and worker measurements

The [device profile](https://github.com/murnanedaniel/Geant5/blob/8b780c74dc50ebe0edaefd01e0469557f5077de7/results/gpu-native-2026-12-13/63119081/activity.json)
from job 63119078 passed the coverage and overlap checks in
job 63119081. Its 5,344 ms capture includes the profiler.
The full trace is `Geant5_work/gpu/astra/p3-scale-63119078/activity.tsv`,
SHA256 `924e8d92c3f75511aa38a945815926960610623098805d9c78aa3a5d73398dff`.

| Job 63119081, milliseconds over the pass | Minimum per GPU | Maximum per GPU |
| :--- | ---: | ---: |
| Charged update kernels | 3,048 | 3,106 |
| Charged boundary navigation | 610 | 643 |
| Direct photon flights | 871 | 893 |
| Photon retries | 439 | 494 |
| Collision kernels | 627 | 720 |
| Time with any kernel active | 4,771 | 4,917 |
| Last copy beyond last kernel | 167 | 186 |

The categories overlap. Summing their times would double-count
parallel work. The interval with any active kernel is the
union on each card. The last copy is smaller than the gap
between the original fresh clock and the target.

Job 63119143 used the [production process clocks](https://github.com/murnanedaniel/Geant5/blob/8b780c74dc50ebe0edaefd01e0469557f5077de7/results/gpu-native-2026-12-13/63119143/capacity.csv).
The denominator is elapsed event-loop time multiplied by the
number of workers. Between-event intervals accounted for 7.02%
of available worker seconds in job 63118150, below the forecast.
In job 63117887 only 3.44% went to the device exchange,
while 22.21% fell outside the workers' measured cycles.
The latter includes startup skew and drain. It does not
measure recoverable time.

Job 63118785 passed the [mapped final group checks](https://github.com/murnanedaniel/Geant5/tree/8b780c74dc50ebe0edaefd01e0469557f5077de7/results/gpu-native-2026-12-13/63118785)
but took 12.808 ms per fresh event. This layout did not
improve on job 63117850.

## Fresh delivery across 1,024 distinct events

Job 63119219 reached about 9.74 ms in early single-pass
trials, pending all checks. Reduce the fraction spent waiting
for the final copy by processing the complete development
input of job 63118673. Use the same Geant4 recorder as job
63113690. I predict about 43 million incident particles.
Keep the first 512 stream IDs and require their roots to be
byte-identical. Append only the new events from each source,
checking all counts and the one-to-one generator mapping.
Do not repeat events inside a fresh pass.

Keep the photon flight checks, all output checks and the
four-card allocation. Overlap host staging with transport
after charging grouping to each pass. I predict 9.35 to
9.75 ms per event for the best schedule. A shorter clock
on the longer input alone does not demonstrate a kernel
improvement. Report the number of distinct events and the
full clock boundary.

## Certified intervals for charged interaction rates

Job 63119219 reduced the fresh median to 9.735 ms. Keep its
photon traversal. Use the exponent and seven high mantissa
bits of charged kinetic energy to propose an interpolation
interval. Derive the directory from the exported Geant4
knots and independently check each entry with a lower bound
search. Accept an interval only when the original double
precision energy comparisons establish both endpoints,
including the strict side of a repeated knot. Fall back
to the original search otherwise. Keep the interpolation
polynomial, rate history and updates unchanged.

During preflight compare accepted intervals to the full
binary search. Only the candidate graph uses the alternate
knot pointer. Check that the original and candidate arrays
are byte-identical. Retain all the flight and result checks
of the column experiment. I predict 9.5 to 9.9 ms per fresh
event. Extra memory reads may cost more than the search.

## Repeat the photon warp measurement on the second A100 type

Job 63119219 used the 40 GB A100 and measured 9.735 ms per
fresh event. The GPU partition also has nodes with the 80 GB
A100. Keep the four-card allocation, original 32 GB device
allocation ceiling, same executable, same 512 inputs, checks
and clock. Use the explicit hardware feature so the two
measurements can be reported separately. I predict 9.3 to
9.8 ms per event on the larger cards. A change on another
device type cannot be attributed to the code. Require every
partition assignment, work count and digest to match.

Compare the frame map alone and the original column path of
the same binary on the original hardware as well. I expect
the refill variant to lead. Test each layout with the
original full-state and ancestry preflights.

### Order the two region constructors

Job 63119510 refused regional offload. The Celeritas detector
action could not find the ECal absorber region, normally
created later by the Geant5 EM physics constructor. Try the
unchanged Geant5 region builder once on the master before
the offload action, requiring a valid physics list. Keep
every production cut and plate check and reject an unavailable
list, a changed count or different event output. Before GPU
use, require bit identity against all 16 original CPU events
in job 63119462. I predict identical CPU output if the master
has the list at detector construction. Keep the original
regional performance prediction and all six regions.

## Matched hardware series

Job 63119219 passed the independent comparisons in all twenty
groups. The median of five fresh passes was 9.735 ms/event.
Measure its control, compact map alone and map with lane refill
in a single regular allocation. Use the same binary and
five measured trials for each. Retain the large-bank input
and receipt checks from job 63115107. I predict the compact
map and refill improve the fresh clock by 2% to 5% relative
to the ordinary columnar control. Test the certified charged
rate interval on the same hardware.

Run another series for the cooperative retry. Compare both
grid schedules against its own graph control with the same
compiled samplers. I expect both grids to exceed 11 ms/event.
Also measure the isolated charged launch bound and energy
transition builds, each against its internal control. An
incomplete or differing program has no score.

Job 63119906 created the two regions on the master before
sensitive detector setup. The 96 ECal and 72 HCal plates
passed the normal run-start checks. All 37 collections
matched in every original CPU pilot event. Use this private
Geant5 plugin only for the regional Celeritas arm and
record its own digest in addition to the standard stack
manifest. Retain the original Celeritas and native libraries.

## Which pre-point enters the auxiliary midpoint?

Job 63119370 found differences only in the unrounded midpoint.
In 114 of the 143 affected events the first differing record
was the first step of its track. For a photon flight the
device reconstructs the last pre-point by translating backward
from the end. The replay worker can still have the original
pre-point when the flight includes just one step.

Test a second host reader that checks every field preceding
the midpoint for equality and records the packet midpoint
when the pre-points differ. Require a photon in every such
case and preserve the original DD4hep step. Predict that all
181 rows identified in job 63119370 will now match the
instrumented build, leaving all stored collections unchanged.
An unexpected species or changed field rejects the change.
This cannot improve the existing physics decision.

## Same-node shared setup trial

Use the first shared setup job only to validate the ordinary
and shadow modes. Require the CPU audits before trying the
timing variants. Repeat the ordinary reader when measuring
the shared mode and the two output threads so the allocation
is common. Each arm also measures Celeritas. Retain both
clocks and all launch, output and stream checks. The forecast
is the one in the shared setup plan above. Even an improvement
on the shorter event interval must retain the final file
drain before comparing total costs.

## Combine the collision search result with photon refill

In job 63119371 program 64 measured 10.066 ms/event.
The compact control took 10.131 ms/event. The launch search selected
96 threads per block for the two largest collision kernels.
None of the charged block-size changes in this population
improved the control. All eight scored programs passed the
keyed preflights before the selection.

Test that collision choice in the photon refill build of
the longer bank. Use incident energy to move 60% of a mean
group from the final transfer to earlier groups. Require
every recorded root, all original stream IDs, the hardware
launch readback, the independent full state and photon
comparisons and matching work across schedules. Reject an
overflow. I forecast 9.2 to 9.6 ms for one pass over 1,024
distinct events including fresh host staging. A new grouping
requires reporting change in timing and output separately.

## Compact irregular charged crossings

Job 63119081 measured 610 to 643 ms of charged boundary
navigation per GPU in the profiled pass. Try a two-stage
query. Complete interior steps for verified adjacent convex
layers first. Place all unresolved charged indices into a
separate queue and run the original navigator for each of
them. The permutation, state indices, random streams and
sampling kernel stay fixed. Before timing check each moving
charged query against both the original fast path and its
underlying geometry query. Check every result and direct
photon flight as in the refill comparison.

I predict 20% to 40% of crossings require the second path.
I expect 9.4 to 9.8 ms per event in the fresh pass. The cost of
extra kernels on short waves may exceed the divergence
savings. Reject the change on a single different crossing.

## Feed only the next disjoint group

Compare one pass and four consecutive passes on the 1,024
distinct inputs of job 63119700. Each pass must read and
regroup every original root. Refill only one group ahead on
each card. Keep the copy of the previous group in flight
across pass boundaries. Preserve the same slot assignment,
barrier before each reuse, contribution checks and complete
last drain. All timing starts with the raw records in host
memory. Repetition uses the same random streams, and is
reported separately from the single-pass clock.

Job 63119219 took 9.735 ms with the original smaller input.
I predict 9.25 to 9.65 ms per event for a single longer pass.
I expect 9.1 to 9.5 for the continuous clock. Require every
verified group's work counts and digest on each repetition.

## Train the host plugin on full GPU events

The ordinary native timing reader uses a release build while
the main production stack uses profile-guided optimization.
Instrument the Geant5 host plugin and collect GCC profile
counts on the first 16 events in each of the four development
files from job 63117887. Keep the same transport binary and
architecture. Never time the instrumented build as a candidate.
Check the training output against the ordinary run. Merge only
validated profiles in the build image. Require all participating
objects and paths to match and reject any coverage mismatch.

I predict 4% to 10% lower full-event loop time versus job
63117887 after training. Use the full readout checks and
require identical collections and raw files against that
job before assigning a score. Compare to Celeritas on
the same node and report whether the outer clock improves.

## Repeat the regional comparison in reverse order

Job 63119977 put the regional Celeritas run first. With
the same six regions and unchanged input, I predict 95 to
105 ms per event in Celeritas. I expect 103 to 114 ms for
native when it runs first. Check every native file against job
63117887 and require the same input manifest for all arms.
Report startup through exit as well as the event loop.

### Journal retry result

Job 63119908 encoded 301,187,169 step packets for 128 events.
The [transfer counts](https://github.com/murnanedaniel/Geant5/blob/3caf92d9aab952e241c01ff8a5077cf6e499cb0b/results/gpu-native-2026-12-13/63119908/journal/journal.json)
show a drop from 65.08 to 38.07 GB. The uncompressed
native run took 106.65 ms per event. Checking both layouts
took 120.50 ms and the journal alone took 112.79 ms.
Job 63119916 accepted the output of both arms. The
byte savings did not produce a faster live run.

## Smaller queues for complete photon state

Job 63120471 is the comparison for a second use of the
continuous input schedule. Keep every photon field that
can vary, including the random block, polarization and
residual optical depth. Verify the canonical values of
all unused charged fields at every queue write. Store the
remaining 176 bytes of the 280 byte track by warp.
Sum completed plane counts among active lanes before
updating the global counter.

I predict a 1% to 4% saving if the queues are limited by
store traffic. Keep the untiled full record control and
all per-flight and per-group checks. Reject any difference
in the keyed end states, deposits or work counts. Report
fresh single-pass timing separately from repeated input.

## Terminal branches with no observable callbacks

Recognize a branch only after GPU tracking completes. Every
step and every descendant must be prompt and terminal with
no sensitive deposit or host request. Preserve Geant4 stack
classification, track IDs, secondary ordering, the existing
drop decision and process accounting. Keep normal playback
for roots, suspended tracks and any uncertain history.

Use ordinary callbacks in a checking build to verify each
terminal truth decision, hit flag, birth position, time,
weight and touchable. Compare its selected tracks in order
against the reduced playback. Reject a single event with a
different history, truth relation, packet count or saved
field. Compare with the ordinary reader from job 63113742
on the short development bank before any larger run.

I expect 15% to 35% less time in worker playback. The
live event clock could fall by 1% to 6%. Classifying
branches may itself cost more than processing them.

## Direct event upload and early final ancestry copies

Job 63120186 kept the last group shorter. In its warmup
the remaining transfer was tens of milliseconds long.
Test a direct copy from the original event records and
return the completed portion of each ancestry array every
eighth wave for the first 192 waves of the final group.
Each published extent must be immutable. Always drain the
last copy before stopping the clock.

Alternate the new path and one-group-ahead host packing.
Require byte identity after direct input transfer and check
the decoded roots in all 40 groups. Include the full
grouping, copies and all 1,024 events in every trial. Record
the early and final extents by card. I predict a 0.06 to
0.16 ms saving per event. I expect 9.28 to 9.53 ms for the
direct path, with the input already in page-locked memory.

## Keep Philox words in pairs

Keep Philox rounds, counters and draw order exactly fixed.
Choose a register pair and scale its high and low parts
separately by exact powers of two. Check both pairs at
121 boundary cases per card, including rounding at unity.
During the full control, compare every random draw bitwise
against the original unsigned conversion. Verify the mode
switch on each device before taking any timing.

Against job 63120471 I predict a 1% to 5% saving on the
longer fresh schedule. Higher register pressure and the
runtime selection could erase that gain. No random value
or event-level difference is acceptable.

## Split the dense charged update by sign

For dense waves keep the existing stepper and Geant4
navigation checks. Rearrange only the low energy bins and
check the inverse at insertion. Below 100 MeV use separate
electron and positron kernels in sequence. Each checks its
input and uses the already computed boundary. The original
kernel handles energetic tracks and all sparse waves.
Verify the geometry cache policy and the new graph edges.

I expect 3% to 9% less time in the long delivery trial
than job 63120471 if the reduced live state outweighs
the two extra launches per wave. Require unchanged keyed
end states, deposits and counters on every group.

## Full-event scheduling and output checks

In the [processor accounting](https://github.com/murnanedaniel/Geant5/blob/87f82777e591b3a8ec9c625a688a61517fdab2db/results/gpu-native-2026-12-13/63119728/capacity.csv)
from job 63119728 the source-energy ordering in job 63119727
increased the fraction of time between events in both
engines. Native spent 8.65% of total worker capacity in the
writer, up from 4.20% in the original order. The event
and generator identity checks passed.

| Job 63119727, event loop ms/event | Original | Higher energy first |
| :--- | ---: | ---: |
| Native | 106.92 | 111.13 |
| Celeritas | 107.76 | 129.15 |

Retry with generator multiplicity and reverse both engine
and policy order. I predict at most 3% savings for native
and a possible slowdown from simultaneous heavy events.
Keep the same generator, random seed and output checks.

In job 63120077, [audit 63120087](https://github.com/murnanedaniel/Geant5/blob/a56000779a3c394c392bea9572ac07284116ba41/results/gpu-native-2026-12-13/63120087/setup.json)
checked the ordinary path. [Audit 63120088](https://github.com/murnanedaniel/Geant5/blob/a56000779a3c394c392bea9572ac07284116ba41/results/gpu-native-2026-12-13/63120088/setup.json)
checked independent worker geometry and table construction
against the shared plan. Both passed the saved output
and native contribution checks. The ordinary arm took
100.57 ms in the loop and 214.42 ms through exit. Shadow
checking took 111.97 ms and 220.91 ms respectively.

The [burst transfer](https://github.com/murnanedaniel/Geant5/blob/a56000779a3c394c392bea9572ac07284116ba41/results/gpu-native-2026-12-13/63120379/log)
in job 63120379 tripped the column latency check before
completing a timed trial. It has no score.

## Second launch population

Use the seven children selected from job 63119371 together
with program 512, the original control. The new programs are listed in the evolution archive
`Geant5_work/gpu/astra/evolve/launch1.json`. I predict that the
single-wave collision change will come closest to the
first winner. I expect less than a 2% improvement on the
control and reject any candidate with a failed preflight.
Keep all lineage and measured fitness in the evolution
archive. This search is a delivery experiment only.

## Compare worker counts against the regional baseline

In job 63119977 the regional configuration was faster than
the ordinary native reader. Put both engines and three
concurrency levels in a single allocation. Run all four
ranks concurrently within each arm. Change only the number
of workers per rank, alternating which engine goes first.
Use the same input files, generator positions, seeds,
regional Celeritas module and full native reader.
Verify complete output, including the raw contributions
and all native collection fingerprints against job 63117887.

| Worker count | Predicted native loop, node ms/event | Predicted regional loop, node ms/event |
| ---: | ---: | ---: |
| 24 | 96 to 106 | 93 to 103 |
| 16 | 105 to 123 | 97 to 115 |
| 32 | 100 to 111 | 94 to 104 |

I expect 24 workers to reduce CPU contention but leave enough
events in flight to overlap GPU service and output. Compare
the best verified result for each engine and report both
the loop and the full launch clock. This is a tuning screen.

## Start four DD4hep ranks in a shared container

Launching four independent images and accessing Geant4
data over the parallel file system could explain some of
the time outside the event loop in job 63119977. Check
the original twelve datasets on a CPU node. Read every
file twice, record the exact path, size and SHA256, and
compare all bytes after restoring a sealed bundle into an
empty local directory. Keep the bundle outside the repository.

Count restore and validation inside the outer clock for
each engine using staged data. I expect shared launch,
local data and earlier GPU initialization together to save
4 to 12 seconds per matched arm over 512 events. Use
identical native output, verified regional Celeritas settings
and complete readout checks to decide eligibility.

## Read the charged launch descriptor once per grid

The compiler log of job 63121039 reports a 2,128 byte
stack frame for the ordinary charged kernel. Some thread
local storage might come from taking the address of the
launch argument. Test a grid-constant descriptor, keeping
the mutable model API on a separate local copy. Preserve
all pointers to transport, geometry and accumulation arrays.
Check the installed graph and report local storage and
register counts for both kernels. Keep the original kernel
for the full independent control.

I expect a saving of 0% to 4% against job 63120471. A change
in reported storage alone does not count as a speedup.
Require all the ordinary keyed, group and receipt checks.

## Same-node comparison for the longer input

Repeat the fresh control of job 63120471 on the same node as
the three independent charged sign, Philox conversion and
photon queue builds. Keep the workload, root assignment,
readout and repetition checks fixed. Retain the individual
predictions above. I expect the charged specialization to
have the largest effect. Compare the median of five complete
single passes after warmup. Use the continuous repetitions
only as a secondary diagnostic. Make each program pass the
independent keyed check for every group before timing.
Preserve any failed arm and compare the remaining trials
only if the control passes.

### Verify dataset aliases

Job 63121225 found a self-reference in the SAID directory
and stopped before staging. Accept only one alias with the
dataset name inside each dataset, after checking that it
resolves to the parent directory by path and inode. Ignore
links during traversal. Recreate each verified alias relative
to its staged parent after writing the regular files. This
changes the absolute spelling of the links. Keep the output
identity requirement and the previous timing prediction.

## Separate launch, overlap and local data costs

Use job 63119977 as the regional control. In one allocation
run the original setup, a shared container per engine, the
same container with concurrent native initialization and,
if the data inventory passes, a staged copy of the Geant4
input data. Keep a separate event process per GPU. Launch
the four ranks together and count the last rank's exit.
Staging starts with an empty directory on every arm.

I predict at most four seconds saved per arm by launching
a single container. Concurrent native service setup may save
another four to eight seconds. If the shared file system
is already warm, local restore could lose five seconds.
Require the same input digests and random streams. Check
all native packets and compare both engines to their own
saved collections in the control.

## Pass checked device cell IDs to DD4hep

The native kernel already computes hit coordinates. Carry
the two grid indices in unused bytes of the existing packet.
Check the volume and full cell ID against the worker score.
For unambiguous grid interiors, let the ordinary sensitive
detector access this ID during that one step. Keep all real
hit calls, filters and truth processing. Delegate uncertain
points and all untagged steps to DD4hep.

Compare the ordinary reader of job 63114921 to the same
events through the new build with the adapter disabled.
In shadow mode call the original lookup at every eligible
step and require exact ID agreement before testing reuse.
Require the same decisions, deposits, links and saved
collection fingerprints in the final CPU audit. I predict
3% to 10% less worker playback time. I expect 0% to 4%
lower wall time, with a possible loss from the extra checks.

## Start transport during grouping

Job 63120471 spent about 50 ms grouping a fresh bank.
Start the first group on each GPU from a prefix of 96
events and group the rest concurrently. Preserve complete
events, input checks and all 1,024 distinct keys. The
control uses this same assignment and finishes grouping
before staging. Return counts for the final group's early
copies through mapped memory after synchronizing the
compute stream. In preflight compare each published count
to an independent device read at every checkpoint.

I expect 35 to 50 ms less exposed grouping per bank.
I predict 9.25 to 9.5 ms per event with direct upload and
the modified last transfer. A poor balance in either
partition could eliminate the saving. The control and
candidate must pass all checks in the direct upload test.

## Irregular charged boundary result

Job 63120500 verified [the direct and fallback crossings](https://github.com/murnanedaniel/Geant5/blob/dceb26c194e4c400f5c5f5ff7008b9eeddd6fc7e/results/gpu-native-2026-12-13/63120500/log).
Only 24,789,210 of 1,251,767,968 charged entries went to
the second kernel. The share was 1.98%, far below the
forecast. The [fresh timing](https://github.com/murnanedaniel/Geant5/blob/dceb26c194e4c400f5c5f5ff7008b9eeddd6fc7e/results/gpu-native-2026-12-13/63120500/rates.csv)
on the smaller development input gave a median of 9.821 ms.
Job 63119219 had taken 9.735 ms. Separating the irregular
crossings did not improve that result.

Job 63121273 reported the same 2,128 bytes of stack space
in the grid-constant and ordinary charged kernels. Both
used 214 registers. The change did not save the predicted
storage. It has no measured timing.

### Staged data verification

Job 63121300 verified 43,009 regular files in the restored
inventory and the self-alias of every dataset. The block
archive is `Geant5_work/gpu/astra/p3-gangdata-63121300/blocks`,
SHA256 `58fa81945d7a6888e2a57a8d663ae2ca1fead700ae4268dcd05fbc86e3e0239f`.
The SHA256 of the adjacent `index.json` is
`72b6869c1667752e308313d48803e3adce97a2a7abb735ed63d348ce3de08bc0`.
The launch driver must verify this exact index and each
restored file before using the data.

## Batch the second launch population and warp retry

Use one allocation for the second launch population and the
independent dense warp continuation retry from build 63119218.
The two binaries each retain their own full control, the same
fresh inputs and the predictions above. Require the archived
children in exactly the proposed order. Preserve a failure
in either arm without losing the other arm's evidence.
The SHA256 of `Geant5_work/gpu/astra/evolve/launch1.json`
after job 63119371 is
`9bf4c0db197aea33dfefa8dc982d09a72997edc5214ed7a384b63a7c178faa04`.

## Regional comparisons on one node

Combine the worker sweep and launch tests in one regular
allocation. Keep the original predictions and each clock
definition. The two ordinary runs with 32 workers per card
use opposite launch orders. Each trial needs its own
readout audit. Exclude a failed arm without discarding
successful independent trials. Compare each engine against
its own files from job 63119977. The launch tests require
complete identity in both engines. In the worker sweep
require exact native identity and the usual Celeritas
configuration and file checks, since the number of workers
can affect device scheduling.

### Audit the two full-event groups

Use one CPU allocation for the three worker settings in
job 63121453. Use another for the four launch settings.
Run the existing independent checks with private directories
per setting. Compare every native arm against job 63119977,
including the raw files. For the four launch settings compare
the external collections as well. Report any missing arm
separately. No speed claim depends on audit runtime.

### Apply profile checks only to trained objects

Job 63120990 collected profiles on the planned development
prefix. Job 63120993 reproduced the 37 collection fingerprints
and the raw files on all four ranks. CMake then failed its
pthreads probe. That probe had no profile and inherited the
option that rejects missing profiles. Retry with the same
sources and strict flags on the trained plugin target.
Keep the source, coverage, input and output checks unchanged.
No trained plugin has been timed yet.

## Combine the less frequent photon outcomes

Job 63119081 counted 18,830 photon collision launches on
the first GPU. Keep the four main interaction kernels
separate and combine all other outcomes into one launch.
Each thread processes the original queues in sequence,
using the full original sampler for each queue. No
interaction probability, draw or final state changes.
The individual tallies remain disjoint from the charged
branch. Check all five graph nodes and the unmodified
ten-launch control before assigning a score.

I predict a saving between zero and 1% on the fresh and
continuous clocks relative to job 63120471. A larger
register footprint could cost more than the launches.

## Test the trained host module with regional offload

Job 63121466 built the trained module after verifying
the prefixes from job 63120990. Compare the release reader,
the trained reader and the trained reader with earlier
service initialization. Run regional Celeritas on the
same inputs for every variant, alternating engine order.
Use all 512 development events and check every collection
and raw file against job 63117887. Check the device binary
and common stack separately. The training events are a
subset of this timing sample. This is a tuning experiment.

Keep the original 4% to 10% event-loop saving forecast.
With earlier initialization I expect 196 to 213 ms per
event through exit. For context regional Celeritas in
job 63120763 took 199.23 ms through exit.

## Compact charged queues without reducing precision

Test 224 bytes per charged queue entry in place of 288.
Retain every varying floating point field at original
precision, including the cached rate bounds. Check exact
unit weight and positive zero in each component of the
charged polarization. Check the integer bounds on every
write. Reject any unrepresentable value.

In preflight read every packed state back and compare
each field to the original, including ancestry, creator,
zero-length count and random block. Also run the ordinary
untiled reference graph and compare all keyed outputs
before scoring. I expect 1% to 5% less time than job
63120471 if memory traffic limits the charged update.
The extra tests and register pressure may offset the gain.

## Retry cooperative setup after the capture error

The grid1 arm in job 63119939 failed while a CUDA stream
was being captured. It produced no score. Build 63118298
allowed each card to allocate and run checks while another
was capturing a graph. Rebuild with the existing serial
capture change. Time the same control and both cooperative
modes on a single node, each after all keyed checks.
I predict both cooperative modes will remain slower by
at least 5%. A different node may change the absolute
time and cannot repair the missing pair in job 63119939.

Build 63121694 omitted the warp ordinal helper when
selecting the compact layout. Keep that common reservation
code in both builds and select only the tile storage type.
No timing ran. The prediction and checks are unchanged.

## Compare queue layout and photon fusion on the same node

Use one regular allocation for the fresh control from job
63120471, the compact charged queue from build 63121743
and the sparse photon grid from build 63121532. Keep the
forecasts and independent control for each. Reject any
change to the input mapping or assignment in this comparison.
Report the single pass and four continuous passes separately.

Use the last part of this allocation for the separate
first-group test from build 63121387. Its assignment changes
by design. Compare it only to its own ordinary staging arm
on the same assignment, with the full group checks and
independent count comparison. Job 63121278 took 9.692 ms
per event with direct upload and early ancestry copies.
Its own control took 9.636 ms. I expect the verified mailbox
and concurrent grouping to save 0.04 to 0.15 ms over that
direct result on comparable hardware.

## Mark observable ancestry on the GPU

After the compact graph completes, identify the head of each
nonempty descendant. Store its parent packet in four unused
bytes. Reject an invalid or multiply assigned link and require
increasing birth order. Mark roots, nonterminal histories,
returns, sensitive deposits, energetic daughters and uncertain
steps. Propagate marks to every ancestor. Only a completely
unmarked descendant branch can use the reduced playback
path tested in job 63121346.

Keep all Geant4 stacking and hit decisions. Compare every
selected branch with a separate recursive CPU scan and
original DD4hep callbacks in shadow mode. Require the same
ordered track selection in reduced playback. Compare full
event fingerprints, raw files, counters and histograms against
both the local control and the earlier asynchronous service.
Do not time a candidate if the shadow cannot run.

I predict 10% to 25% less playback time. I expect a 1% to
5% saving in the event loop if the two device passes can
hide under the rest of the host work. Require both GPU
lanes to identify the new packet size and mode.

## Local event output with regional Celeritas

Use the four-rank launch of job 63120763, with the same
regional offload. Write the EDM4hep files locally and
include copying them back and comparing all bytes in the
outer clock. Raw contributions remain on the file system.
Require native identity against job 63117887. I expect a
saving of at most 5% on the loop, and a loss through exit
if the final file comparison costs more than the write
savings. This tests the complete delivery path.

## Combine the verified setup and branch changes

Job 63121041 measured 214.95 ms through exit for the
ordinary native arm and 209.01 with shared setup.
Two summary writers took 210.30 ms. The [three audits](https://github.com/murnanedaniel/Geant5/blob/8ec774c3eb27b9fbc8bca23ea0440e736ba28e6e/results/gpu-native-2026-12-13/whole.csv)
checked all native collections and raw files. This run used
default Celeritas and did not test regional offload.

Job 63121346 reduced the 128-event calorimeter clock from
113.31 to 105.24 ms. Its full callback shadow took 105.47 ms.
[Audit 63121348](https://github.com/murnanedaniel/Geant5/tree/8ec774c3eb27b9fbc8bca23ea0440e736ba28e6e/results/gpu-native-2026-12-13/63121348)
verified the same branch selection and output. The two
variants selected 27,759,465 tracks each. The similar clocks
in the two variants leave the size of the benefit unclear.

Run the ordinary module, a complete callback and geometry
shadow, shared setup with reduced playback and the latter
with concurrent native service setup. Use matched regional
Celeritas in each arm. Require the same native device library
and cross-check every event against job 63119977. Verify every
worker's detector setup, the same ordered track selection
as the shadow and all saved fields. Compare each engine
against its own same-node ordinary run as well.

I predict a 2% to 6% reduction in the event loop with
reduced playback. With concurrent setup I expect 190 to
208 ms through exit. Only the full measurement can show
whether these effects combine.

## Reuse compact geometry for charged steps

Only 1.98% of charged entries went to the separate boundary
kernel in job 63120500. Retry the split with a smaller
working set for common crossings. Reuse the same rotation
frames and offsets as the photon warp. Intern the remaining
six-face solids by their exact bit patterns. Read the index
and shapes back and compare every linked placement against
the original export. Keep the original irregular navigator.
Check the destination, distance and safety of every moving
charged entry during preflight, as well as the complete
group outputs.

I predict a 1% to 4% improvement against job 63120471 on
the larger bank if fewer geometry reads pay for the extra
indirection and kernels. Report how many distinct solids
actually remain after exact comparison.

## Matched photon and interpolation results

[Job 63119937](https://github.com/murnanedaniel/Geant5/blob/058db290ab8c8ae31c51795701ddf14836fbfba5/results/gpu-native-2026-12-13/63119937/series.csv)
ran all variants on the same four 80 GB cards. Each used
512 distinct input events and passed the independent
preflight in its executable. The two right columns are
median node milliseconds per event across five trials.

| Photon or charged change | Build | One pass | Four complete passes |
| :--- | :--- | ---: | ---: |
| Original photon flight | 63118949 | 10.006 | 9.999 |
| Compact geometry | 63118949 | 9.777 | 9.773 |
| Compact geometry with lane refill | 63118949 | 9.711 | 9.710 |
| Also index the charged interpolation grid | 63119803 | 11.247 | 11.240 |

Refilling idle lanes helped beyond compact geometry alone.
The charged index made the full measurement slower even
though each indexed interval matched the binary search.

## Device cell lookup result

[Job 63121402](https://github.com/murnanedaniel/Geant5/blob/fdb0996ee204e276dbee91ee0323e12dc52d8ac5/results/gpu-native-2026-12-13/host-controls.csv)
used the 128-event calorimeter bank.
[Audit 63121405](https://github.com/murnanedaniel/Geant5/tree/fdb0996ee204e276dbee91ee0323e12dc52d8ac5/results/gpu-native-2026-12-13/63121405)
verified all saved collections and raw files. The shadow
agreed with DD4hep on all 26,173,504 routed lookups.
Another 8,297 sensitive calls followed the ordinary path.
The reuse arm primed the detector mapping on each worker.

| Job 63121402 | Loop ms/event |
| :--- | ---: |
| Control | 120.42 |
| Full lookup check | 106.88 |
| Reuse device coordinates | 118.70 |

The most expensive checking path had the shortest clock.
This trial does not establish a speed benefit from reuse.

## Evolve the number of photon planes per refill vote

Job 63119937 favored warp refill. Start another population
from that flight implementation. Use the original grid and
four planes per vote as parent. Change only thread count,
grid size and the number of completed planes before lanes
can take new work. Each program must pass the complete
flight check, including interrupted flights, and the full
group preflight. Require identical event assignments and
all receipt counts. Keep the work and output checks
inside the scoring criterion.

I predict that two planes per vote with one resident
wave will save 0.5% to 2% on the 512-event fresh pass.
Use the median of five trials following a warmup. The
continuous four-pass clock is secondary. Recheck a winner
on the longer bank before applying it to that workload.

## Repeat the fresh refill clock on 80 GB A100s

Job 63120471 used four 40 GB cards. Repeat the same binary
and verified 1,024-event input from job 63119700 on the
80 GB configuration. Keep the host grouping and final
receipt inside the clock. Require the original assignments,
the same 40 groups and all counts and digests. I predict
9.39 to 9.50 ms per event for the single pass. I expect
9.30 to 9.41 ms on four continuous passes. This is an
independent hardware replication and cannot isolate a
memory capacity effect.

## Isolate the energy split from compiler specialization

The energy split in job 63119939 failed the column digest
and is discarded. Retry the scheduling idea with a single
out-of-line charged sampler. Both queues must call the
same code and make the same runtime transition decision.
Retain the independent reference, and log the first mismatch
in the decoded column stream before failing. This does not
change which results qualify.

I expect exact preflight agreement with the shared sampler
but a clock above 11 ms per event. Agreement would be
consistent with code generation contributing to the earlier
difference. It would not prove that cause. Report the timing
only after all checks.

## Read certified terminal packets directly

In job 63122469 the shadow selected 101,956,264 terminal
packets. Try reading those packets in order without building
a full replay frame. Keep every Geant4 birth and stack action,
the process and draw histograms, placement checks and deposit
accounting. Check that a new head's parent pointer names the
current history. Any sensitive deposit or request for host
transport in this path is an error.

Use the same GPU module in the control and all variants.
Require the recursive full callback shadow and both branch
readers to agree, with identical files and work counts.
I expect 4% to 10% less worker playback time relative to the
first GPU marking reader. I expect at most a 3% saving in
the live event loop. Do not run this variant until the
underlying output comparison has passed.

## GPU branch marking result

[Job 63122469](https://github.com/murnanedaniel/Geant5/blob/9483506e304998edfeccd8b95a326bc3ac196061/results/gpu-native-2026-12-13/host-controls.csv)
took 106.07 ms per event in the control. The recursive
shadow took 115.94 ms and device-directed playback took
104.59 ms. These clocks use the shorter calorimeter bank.
[Audit 63122477](https://github.com/murnanedaniel/Geant5/tree/9483506e304998edfeccd8b95a326bc3ac196061/results/gpu-native-2026-12-13/63122477)
checked the branch order and all output files. Both readers
selected the same 27,764,847 tracks and 46,511,336 births.
The gain against the local control is small and needs
a repeat.

## Matched cooperative and occupancy tests

[Job 63119939](https://github.com/murnanedaniel/Geant5/blob/04075a41868894772a9921750b3d0389b187e46f/results/gpu-native-2026-12-13/63119939/series.csv)
finished with an error. Separate arm records retain each
failure and the completed preflights. The ordinary control
in the cooperative binary took 13.027 ms per event. The
fused grid took 13.373 ms. The staged grid failed CUDA
capture. The separately compiled energy split failed the
output digest. Neither failure has a timing.

| Job 63119939, charged launch settings | Median ms/event |
| :--- | ---: |
| Original timing schedule | 10.551 |
| Overlapped host preparation | 10.438 |
| Request three blocks per multiprocessor | 10.620 |
| Request four blocks per multiprocessor | 10.575 |

The occupancy tests use a separate binary with its own
control. Neither register limit improved that control.

### Retry the combined setup shadow

The zero-field guard in job 63122686 reported a fused
multiply-add instruction in the combined checking module.
All four workers stopped before transport in that arm.
Discard the timing attempt. Rebuild both combined readers
with explicit disabling of both fused instruction sets
and the local reader settings that passed job 63119908.
Keep the guard, the independent shadow and every output
comparison. The timing forecast is unchanged.

### Preflight the host binaries before another GPU launch

Check the executable segments using the pinned Geant5
field guard, and independently count fused instructions in
the disassembly on a CPU node. Job 63122686 rejected the
combined shadow. I expect the offline check to agree and
the strict rebuild to have zero matches. Retain the original
in-process guard. Even a byte match that is not an actual
instruction excludes a module from the trial.

## Profile feedback result

[Job 63121722](https://github.com/murnanedaniel/Geant5/blob/39d27f520e9588a8c804a053f03e1bcc225195e4/results/gpu-native-2026-12-13/whole.csv)
used the same 512 golden events and four cards for all
arms. Each audit verified complete native output against
job 63117887. Times are node milliseconds per event.

| Host module | Audit | Native loop | Regional Celeritas loop | Native through exit | Regional through exit |
| :--- | :--- | ---: | ---: | ---: | ---: |
| Release | 63121724 | 106.92 | 97.60 | 217.89 | 194.46 |
| Profile feedback | 63121725 | 103.77 | 98.78 | 213.19 | 196.29 |
| Feedback and early service | 63121726 | 107.06 | 100.56 | 208.78 | 200.59 |

The trained module reduced loop time by about 2.9%, less
than I predicted. Early service setup gave the shortest
native outer clock. Neither approach overtook regional
Celeritas. The training sample was part of the timing sample.

Job 63123193 reproduced the guard match in the rejected
checking module. The disassembler counted no fused
instruction. The byte scan can also match data in an
executable segment. Both modules of build 63123156 had
zero matches by both tests. Require their verified hashes
before launch and leave the runtime guard in place.

## Test additional concurrency above the hardware thread count

The lower worker counts in job 63121453 were slower for
native in the event loop, pending output checks. Test the
opposite direction with profile feedback and early service
initialization. Use only 80 GB cards to leave space for
the larger Celeritas allocation. Launch with container
networking disabled in both arms to avoid a variable
network start cost. No simulation input needs the network.
Keep the four processes, regional coverage and full
output clocks unchanged.

| Workers per card | Predicted native loop ms/event | Predicted regional loop ms/event |
| ---: | ---: | ---: |
| 32 | 100 to 112 | 94 to 103 |
| 40 | 96 to 108 | 98 to 111 |
| 48 | 101 to 119 | 104 to 125 |

Compare the best verified clock for each engine as well as
the direct pairs. A worker setting that slows Celeritas
does not count as beating its best configuration. Check
all native saved fields against job 63119977, plus the
complete seed, readout, stack and library controls.

## Increase work per group on larger A100s

Job 63120471 used ten groups per card and a 32 GB device
limit. Test a separate configuration on four 80 GB A100s,
with eight groups per card and a 44 GB resident device
limit. Allow at most 180 GB of pinned host allocations
across the node. Require more than 210 million KiB of
host memory available before the run. Record peak resident
host size. Keep the ten second latency guard. No file
staging or program allocation belongs to the clock.

The input is still the same 1,024 distinct events. Require
every original event exactly once, with independently
verified roots, flight checks and complete output comparisons
on all 32 groups. Reject a capacity error. Compare against
the smaller configuration separately. I expect denser work
to help on short waves but to increase the final transfer.
I predict 9.28 to 9.57 ms per event in one fresh pass.
For four continuous passes I expect 9.12 to 9.41 ms.

## Two stable sorts for contribution order

Use one stable sort on the full track ID. Sort again
by a single key containing the event, collection and cell.
Keep all original output fields. ODD cell IDs use the
upper word for two signed coordinates. If a coordinate
cannot be represented in ten bits, reject the trial.
Preserve the unsigned comparison order of the cell IDs.
Check the mapping on the CPU over all possible stored
coordinates before use. Reverse it on every GPU sort key.

Require the original strict ordering predicate on every
adjacent pair and full byte agreement against the separate
unsqueezed preflight. I predict up to 0.5% less time than
job 63120471. The ordering kernel accounts for only a
small fraction of the full delivery clock.

## Queue accepted bremsstrahlung emissions

In dense waves separate just the final-state generation
for an accepted bremsstrahlung trial above the production
cut. Keep the rate update, veto, step length and losses
in the original charged step. Carry the remaining random
block and the random engine's Gaussian cache across the
split. Complete the original G4HepEm emission before the
next wave. Keep sparse waves on the ordinary stepper.

In preflight replay every deferred emission from the
original input with the full stepper and an independent
navigation query. Reject any changed particle, deposit,
handoff, energy balance or draw count. Require the same
number of queued emissions per group in each timed pass.
Check the emitted columns and all original ancestry as
before. I expect 3% to 8% less time relative to job
63120471 if the new queue saves enough divergence to
offset its scratch space and memory traffic.

## Keep the latest child at the top of the lookup table

First test whether most GPU daughters return to the reader
in reverse insertion order. A contiguous list can serve
those lookups at the last element. Index every entry as
well so any other Geant4 stack order remains valid. Cache
an entry placement only when the touchable object is the
already checked handle. Leave Geant4 stacking, IDs, truth
and all sensitive callbacks unchanged.

Require a randomized CPU table test before building the
readers. Compare every insertion, lookup, removal and
placement in the checking arm. Then compare the plain
list and a variant with step and score reuse. Require
unchanged counters, deposits and saved collections.
I expect 5% to 12% less time in worker playback if
most removals are from the top. I expect a 2% to 6%
saving on the live calorimeter clock.

## Full development files

The full-event pilot in job 63121722 paid for startup and
exit on just the first 128 events per source. Measure four
complete generator files on the same node, using the trained
native reader and regional Celeritas. Process all 1,280
events of each file in a single run. Include writing each
complete event and the native auxiliary records. Recheck
project storage and inode headroom before submitting and
again on the node.

For native I expect 105 to 124 ms per event through exit.
For regional Celeritas I expect 100 to 115 ms. Report the
startup cost separately to distinguish it from step cost.
Require all file, parentage, raw and event-key checks for
all 5,120 events. Check the native prefix of each file
against job 63118673 in all 37 collections and raw files.
Check the regional prefix against job 63119977. These
complete files are development data and cannot be held
out for a subsequent gate.

## Compact solid and local output measurements

[Job 63122779](https://github.com/murnanedaniel/Geant5/blob/930aacb158ae1908172ba810b44861c00b742ceb/results/gpu-native-2026-12-13/63122779/log)
used 491 distinct six-face solids for 25,344 linked
placements. All direct and fallback comparisons passed.
The median was 9.640 ms for one fresh pass and 9.531 ms
for four continuous passes. Both were slower than
job 63120471. The reduced geometry storage did not
offset the added work.

Job 63122447 included the local file copy and byte check
in the outer clock. [Audit 63122455](https://github.com/murnanedaniel/Geant5/blob/95f12bc41f56f3ac2efa379cc04ca1a42f3d627a/results/gpu-native-2026-12-13/whole.csv)
verified native collection and raw file identity.
Regional Celeritas took 94.98 ms in the event loop and
196.19 ms through exit. Native took 106.67 and 223.49 ms
respectively. All times are node milliseconds per event.

## Replace saved bremsstrahlung state with source indices

Prepare a second implementation if the deferred emission
in job 63123615 is slower or its step comparison fails.
Keep the accepted slot in a separate index queue. No
daughter, deposit or parent outcome is committed at that
point. Repeat the original full sampler from the unchanged
input at the queued index, in a dedicated kernel. Retain
the independent replay, navigation checks and all group
comparisons. Both passes over a queued input count in the
clock. Do not give any speed credit for the repeated work.

I predict an increase of 5% to 20% over the fresh clock in
job 63120471, but the smaller queue could help if the
deferred state is costly to transport. Require exact
agreement before timing this variant.

## Regional worker sweep

[Job 63121453 and audit 63121458](https://github.com/murnanedaniel/Geant5/blob/44ccba10bf9bcc4979c3cf5647d6f18f36abfe63/results/gpu-native-2026-12-13/whole.csv)
used the same 512 golden events on one node. Times are
node milliseconds per event. All three native outputs
matched the earlier files and raw records.

| Workers per GPU | Native loop | Regional loop | Native through exit | Regional through exit |
| ---: | ---: | ---: | ---: | ---: |
| 16 | 121.43 | 109.57 | 225.99 | 226.53 |
| 24 | 111.10 | 95.45 | 220.51 | 193.23 |
| 32 | 105.70 | 97.08 | 215.77 | 200.08 |

Using fewer workers was costly for native. Regional
Celeritas was fastest at 24 workers. Native's small lead
through exit at 16 workers disappears when each engine
uses its own best setting. This screen has one measurement
per setting, so the differences include launch variation.

## Energy split retry result

[Job 63123025](https://github.com/murnanedaniel/Geant5/blob/44ccba10bf9bcc4979c3cf5647d6f18f36abfe63/results/gpu-native-2026-12-13/63123025/rates.csv)
passed the fresh preflight when both charged kernels
called the same sampler. The clock was 12.404 ms for
one pass and 12.399 ms for four complete passes.
The alternative compiled sampler and launch schedule
are too slow. Job 63119939 remains rejected for this arm.

## Sustain delivery on distinct full-length inputs

The median in job 63122970 fell from 9.459 ms on one fresh
pass to 9.321 ms across four passes. The latter kept the
GPUs running and repeated exactly the same inputs. Measure
one pass over the four complete development sources. Keep
the file, event and stream mapping from job 63119700 on
the first 1,024 events, including all the original root
records. Extend that mapping to all 5,120 distinct events.
This uses the same generator sample as job 63123674.

Record with the verified CPU instrumentation from job
63119700. Require control transport identity, exact input
digests and generation positions, and a complete byte
comparison of the common prefix. I expect roughly 218
million input roots. Check the source tallies independently
before permitting GPU use.

Keep the same device limits and the ten second group
latency guard as job 63120471. Start each clock with raw
input in memory. Recompute every energy and grouping,
including the first wave, overlap only the later independent
partitions and drain the final return. Require all root,
navigation, group, deposit and ancestry checks on every
group. I predict a median of 9.23 to 9.45 ms per event
for five fresh trials after one warmup. Preflight time
and the transfer clock must be reported separately.

### Full-length memory and schedule

Use 50 groups per card. Split the host work into five
independent sections of 1,024 events. The grouping thread
publishes a section only after checking the complete
assignment. The four GPU workers can then consume its
events while the host groups the next section. Only one
final drain is allowed. Validate all 200 groups separately.
Use 15 bits for the event and collection sort so that
every key in the extended sample remains distinct.

Limit resident device use to 32 GB per card and pinned
host allocations to 180 GB in total. Keep one expanded
reference group per card and regenerate it for each
untimed verification. The timed path reads only the raw
records and cannot use the expanded inputs. Keep all
original host receipt and latency checks.

### Full-file storage check

Job 63123812 stopped after the prefix control. The GPFS
quota executable was missing on the CPU node. The pending
full launch and its audit were cancelled before allocation.
Check project quota where the command is available at
submission. Include that quota record in the hash-verified
archive. On the compute node check the sealed project
record and current filesystem space and inode availability
before proceeding. Retain all physics and time predictions.

### Temporary job extractions

To free project inodes, job 63123479 removed 153 temporary
job trees. It timed out during the next tree. Job 63123910
rechecked the remaining contents of that tree and completed
the last nine entries. The two logs account for 162 distinct
`frozen-<archive hash>-<job>` directories under
`Geant5_work/gpu/astra/`.

The original manifest selected completed jobs from the ledger.
The checks compared the extracted files with the archived paths
and SHA256 hashes, including ownership, permissions and hard
links. I reconciled the logged removals with the manifest and
the completed job IDs in the accounting record. The extracted
trees are absent. All corresponding launchers and archives
remain in `submitted/`. These checks describe the recorded
cleanup. They did not exclude concurrent path changes.
The one-time cleanup tool is no longer part of the driver set.

| Retained record relative to the Astra directory | SHA256 |
| :--- | :--- |
| `submitted/extracts-<SHA256>.txt` | `ec5de07755891d5a9d483be3ac41af8ca8f666063491b2cda913b88c14334952` |
| `p3-extracts-63123479.out` | `364adf9ef5d2e82dfb6a3c22da6b683cc053f9e58e35406810ef5314f3fbc7ea` |
| `p3-extracts-63123910.out` | `9832b8d35049aadf62d2b2bffd40af9a127d524aa3c002b039fd64f9576b57ce` |

### Post-run change to `celer.sh`

After review, `bench/gpu/native/celer.sh` stages the input bank in a fresh
`mktemp -d` directory under `/tmp` instead of the fixed path
`/tmp/g5-native.bank`, so it cannot overwrite an existing file. The recorded
Celeritas runs used the frozen launchers in `submitted/`, which keep the fixed
path. No run was repeated after this change. The shared `/tmp/g5install` path is
the convention already used on `main` and is unchanged here.

## Shared launch and local staging results

Job 63121453 compared four launch policies on the worker
sweep node. [Audit 63121460](https://github.com/murnanedaniel/Geant5/blob/6d65a748875d966138465da747ee273ae79d3356/results/gpu-native-2026-12-13/whole.csv)
matched both engines against their own output in job
63119977 in every collection. It also required every
native raw record, process bin, draw bin and service count
to match. Each pair includes the same 512 events. Times
are node milliseconds per event.

| Launch | Native loop | Regional loop | Native through exit | Regional through exit |
| :--- | ---: | ---: | ---: | ---: |
| Four images per engine | 128.27 | 97.98 | 237.31 | 199.29 |
| Four processes in one image | 106.90 | 100.00 | 224.14 | 203.97 |
| Also overlap native service setup | 107.00 | 100.09 | 278.09 | 200.88 |
| Also restore verified data locally | 106.86 | 99.88 | 220.32 | 209.19 |

The [early service run](https://github.com/murnanedaniel/Geant5/blob/6d65a748875d966138465da747ee273ae79d3356/results/gpu-native-2026-12-13/63121460-warm/gang.json)
spent 38.93 seconds outside its native workers. With
the [shared image alone](https://github.com/murnanedaniel/Geant5/blob/6d65a748875d966138465da747ee273ae79d3356/results/gpu-native-2026-12-13/63121460-single/gang.json)
the corresponding time was 7.73 seconds. This includes
container start and exit. It limits what the difference
in total time can tell us about native initialization.
The [local data run](https://github.com/murnanedaniel/Geant5/blob/6d65a748875d966138465da747ee273ae79d3356/results/gpu-native-2026-12-13/63121460-staged/gang.json)
spent 9.85 seconds restoring the native inputs and 9.51 for
the regional control. We counted both. Regional Celeritas
led all four pairs in the loop and through exit.

## Direct terminal traversal result

Job 63123150 repeated the short calorimeter bank on one node.
[Audit 63123155](https://github.com/murnanedaniel/Geant5/tree/6d65a748875d966138465da747ee273ae79d3356/results/gpu-native-2026-12-13/63123155)
verified every selected branch, process and draw summary,
native deposit file and collection against the checked control.
The ordinary reader took 113.47 ms per event. The recursive
check took 130.55 ms and the first tagged reader took
134.34 ms. Direct traversal took 104.62 ms.

Mean worker playback was 1,065 ms per event for direct
traversal and 1,018 ms for the first tagged reader.
The faster wall clock did not come with lower mean
playback time. One run cannot attribute the change to
packet parsing.

## Combine finer charged grouping and photon refill

In job 63121427 the fine energy bins with an ordinary
step gave 9.922 ms per event on the short bank. With
a second step on dense interior warps the clock was
above 11 ms. The fine program also overlapped staging.
Test its grouping alone in the full refill path with
the same photon and collision schedule as job 63122970.

Keep the untiled reference and one unsplit sampler for
all energies. At every insertion independently check the
material, boundary flag, charge sign and energy interval.
Use the full precision energy for every model. Require
the existing preflight and all group digests. I predict
9.25 to 9.49 ms on the single fresh pass. I expect 9.10
to 9.38 ms on the continuous test.

## Launch and continuation results

[Job 63121427](https://github.com/murnanedaniel/Geant5/blob/d046e6680b37f69ec0b9e2dc8d61b6b206a253e5/results/gpu-native-2026-12-13/63121427/series.csv)
completed both arms on a single four-card node.
The [evolution record](https://github.com/murnanedaniel/Geant5/blob/d046e6680b37f69ec0b9e2dc8d61b6b206a253e5/results/gpu-native-2026-12-13/launch2.json)
contains every parent, clock, fitness and check digest.
The archive is `Geant5_work/gpu/astra/evolve/launch2.json`,
SHA256 `05e641844563f38b25a462a17f855a19366df6a9c01964c52dfb82f93032ba56`.

| Job 63121427, fresh event | Median ms/event |
| :--- | ---: |
| Launch parent 512 | 10.098 |
| Best child 72 | 10.070 |
| Continuation control | 10.171 |
| Overlapped staging and finer charged groups | 9.922 |
| Second charged step in dense interior warps | 11.617 |
| Both charged changes | 11.464 |

The best child combined the photon and collision block sizes
from the search. Its advantage over the matched parent was
0.27%. It did not beat the earlier result of job 63119371
on a different allocation. The second step cost time in
both combinations. The grouping arm also changed staging,
so an independent test of the grouping effect is needed.

## More events per resident group

[Job 63123513](https://github.com/murnanedaniel/Geant5/blob/d046e6680b37f69ec0b9e2dc8d61b6b206a253e5/results/gpu-native-2026-12-13/63123513/rates.csv)
placed eight groups on each of four 80 GB devices.
The [preflight](https://github.com/murnanedaniel/Geant5/blob/d046e6680b37f69ec0b9e2dc8d61b6b206a253e5/results/gpu-native-2026-12-13/63123513/log)
verified all 32 groups. The largest measured resident
allocation was 39.25 GB on a device. Pinned host memory
peaked at 153.60 GB. The ten second group limit held.
Median delivery took 9.632 ms for one fresh pass and
9.492 ms over four passes. The larger working set did not
improve on the smaller one in job 63122970.

## Retry scheduling by multiplicity

[Job 63122929, audit 63122931](https://github.com/murnanedaniel/Geant5/blob/d046e6680b37f69ec0b9e2dc8d61b6b206a253e5/results/gpu-native-2026-12-13/63122931/capacity.csv)
preserved the generator and output checks of the energy
trial. This arm uses default Celeritas. All clock values
below are node milliseconds per event.

| Dispatch | Native loop | Celeritas loop | Native through exit | Celeritas through exit |
| :--- | ---: | ---: | ---: | ---: |
| Higher particle count first | 115.36 | 122.27 | 235.49 | 258.87 |
| File order | 124.37 | 110.56 | 258.20 | 233.54 |

The common permutation helped native and slowed Celeritas.
Using the faster schedule for each engine left native behind
on both clocks. The earlier regional comparison remains the
stronger external result.

## Fixed-work scaling with one-group-ahead delivery

Use all 1,024 distinct events of job 63119700 on one, two
and four active A100s. At every width initialize four
contexts outside the timing interval. Send all forty groups
to the first active cards. Reassign only the host input
leases and the expected receipts. Within each set of ten
groups keep one group ahead. Drain each set before reusing
its GPU with new inputs. Rotate width order across repetitions.

Compare with and without hit scoring and delivery. Always
return the complete ancestry and handoff records. Require
independent keyed preflights for both graphs on each group
and equal work counts and energy accounting at every width.
Keep the earlier 32 GB device and ten second latency limits.
Set the pinned host limit to 180 GB across all contexts.
Include host grouping in each of the six clocks and collect
per-group latency and kernel and transfer timings.

I expect 3.8 to 4.0 times the throughput of one card with
four active cards. The scored four-card median should be
9.3 to 9.8 ms per event, with hit suppression saving up to
10%. A result without hits cannot qualify for the target.

## Correct the cooperative control

I chose the wrong entry point for build 63121719.
It included the serial capture fix but omitted the shared
sampler of build 63118298. The staged cooperative path
in job 63122116 reached its output check and failed.
It has no timing result. This run cannot isolate the
effect of changing capture order. The earlier shared
sampler result in job 63118533 still stands.

If resources allow, repeat the matched control and both
cooperative modes with the shared sampler and serial
setup together. I retain the forecast that both will be
slower than their own matched control. Require the shared
physics build, three complete preflights and identical
receipts between the two schedules and their parent.

## Cross-check independent binaries before pooling clocks

The word-pair arm in job 63121287 passed the same-binary
draw checks. Its output disagreed with the earlier executable
in the [independent receipt comparison](https://github.com/murnanedaniel/Geant5/blob/1a4c48eb141bb5311938bcb02ab5501af91f1679/results/gpu-native-2026-12-13/63121287-words/against-63120471.json).
All forty hit digests differed. The tally had one extra
terminal track and one fewer return. Discard this candidate.
Within the same allocation, the original refill control
matched all earlier digests and counts. The charged index
arm of job 63119937 also differed in all twenty hit digests
from the unindexed photon arm on the same assignment.
Do not treat the diagnostic timing as a qualified score.

Job 63123615 rejected deferred bremsstrahlung in preflight.
The reported comparisons agreed on process, energy and draw
count but failed full state equality. The log does not
identify the differing field. No timing from that candidate
enters the delivery comparison.

## Delegate graph launches and downloads to a persistent thread pool

In job 63123874 the [full native event loop](gpu_native.md#full-events-from-hepmc)
took 92.53 ms per event. It used 9.20 CPU seconds per
event across the node. Regional Celeritas used 9.21 CPU
seconds in 84.21 ms of wall time. The file check was pending
when I made this prediction. That gap suggests a test of when CPU work runs.

When each Geant4 worker submits its own graphs it has to
wake up after GPU execution before initiating the download.
Replace those calls with a shared queue per device. Use
one thread per response buffer to service requests, reuse
the CUDA context and wake only the waiting worker on
completion. Every caller retains its original event and
its input and output buffers. Continue Geant4 on the same
thread in its original stack order.

Compare ordinary dispatch, arrival order and short requests
first. In the last case give the oldest item priority after
two milliseconds. Run the same executable on the 128 events
of job 63114921 with 16 workers per card. Require its control
to match that job and compare both candidates against that
control. Check every draw histogram, work count, contribution
and all 37 output collections. My forecast is a reduction
of 4% to 10% in mean exchange time. I expect at most 3%
lower wall time, with the shortest requests first.

## Full event results with shared setup and branch traversal

In job 63123420 the Geant4 reader visited closed branches
with no sensitive deposits using a shorter callback path.
It retained the original Geant4 stack for all daughters.
The [shadow check](https://github.com/murnanedaniel/Geant5/blob/76ef0f098791d49554e8ab1248c2ac8de70ac4a4/results/gpu-native-2026-12-13/63123422-proof/forest.json)
and [active reader](https://github.com/murnanedaniel/Geant5/blob/76ef0f098791d49554e8ab1248c2ac8de70ac4a4/results/gpu-native-2026-12-13/63123422-tree/forest.json)
selected the same 117,348,494 tracks across 512 events.
Audit 63123422 matched the native collections and raw
contributions to job 63119977 in each arm.

| Job 63123420, ms/event | Native loop | Regional loop | Native through exit | Regional through exit |
| :--- | ---: | ---: | ---: | ---: |
| Ordinary | 104.71 | 99.22 | 227.30 | 207.85 |
| Shadow checks | 111.79 | 97.57 | 223.92 | 201.62 |
| Short traversal and shared setup | 108.70 | 97.65 | 214.66 | 199.27 |
| Also start the service early | 103.10 | 97.27 | 224.85 | 197.24 |

The [clocks](https://github.com/murnanedaniel/Geant5/blob/76ef0f098791d49554e8ab1248c2ac8de70ac4a4/results/gpu-native-2026-12-13/whole.csv)
show a lower native cost through exit with the shorter
traversal and shared setup. This trial changed both
together. Starting the GPU service early gave the fastest
native loop in this panel. Regional Celeritas won every
pair on both clocks. For each label the files live under
`Geant5_work/gpu/astra/p3-whole-63123420-LABEL/`.
Find the SHA256 for each file manifest in the clock table.
The manifests are in `p3-wholecheck-63123422-LABEL/large.sha256`.

## Two rejected delivery schedules

Both cooperative arms in [job 63122116](https://github.com/murnanedaniel/Geant5/blob/503b8ae0c53ac8bc3e857778429e9762d7d10350/results/gpu-native-2026-12-13/63122116/series.csv)
failed the return or contribution comparison with their
graph control. The [two-sort trial](https://github.com/murnanedaniel/Geant5/blob/503b8ae0c53ac8bc3e857778429e9762d7d10350/results/gpu-native-2026-12-13/63123736/log)
in job 63123736 stopped at the work check. That guard
checks both the device error flag and the counts.
It does not identify the failing field. Neither change
earned a speed result.

## Eliminate the second disk copy of every contribution

Job 63119977 wrote the production EDM4hep file in each
arm. Native also wrote 512 binary files for validation,
one per event. Keep every DD4hep hit, the raw data on
the host, the owner and step numbers, the energy sums
and the fixed sort. Compute SHA256 over each complete
auxiliary byte sequence on the clock.

Run a control that additionally writes those raw files.
Check the receipts against the original disk files of
job 63119977. Use the identical reader in the second
arm with only the extra disk copy disabled. Verify every
digest against its original file and use those verified
bytes to check every contribution in the new production
files. Require the same work, processes, draws and all
37 collections. The output needed for physics and truth
remains in both timed arms. No raw validation input enters
the simulation.

Use 32 workers per A100, shared detector setup, no
background writers and the same 512 events as job 63119977.
Compare both arms against six-region Celeritas with launch
order reversed. I expect 2% to 7% less time through exit
by avoiding synchronous file creation. A win in one launch
order would need replication against the strongest baseline.

### Contingency for file checks

CPU job 63123871 finished recording 214,806,711 roots.
I verified the first 43,517,772 records against job 63119700.
The sequential hashes of large files are taking minutes
each. If that job expires during hashing, keep the earlier
forecast and use the same GPU program. First recheck every
event and byte of both completed banks on a CPU node. Check
all producer tallies, the old prefix and the hashes already
written. Compute the remaining hashes in parallel. Make no
change to the original files. Require both GPU input hashes
again at use.

## Compact photon queues on the long input

The [photon arm in job 63121287](https://github.com/murnanedaniel/Geant5/blob/bd6f27c9da326f6d97c153383d3367d8d2bdcec4/results/gpu-native-2026-12-13/63121287-photonqueue/against-63120471.json)
matched the independent control of job 63120471 on
all 40 group receipts. It stored 176 bytes per photon
instead of 280. On four 40 GB cards it was 1.2% faster
than its own control for the single fresh pass. The
four-pass median reached the cost target by reusing
1,024 events with fresh preparation on each pass.

| Job 63121287, ms/event | Fresh median | Four passes |
| :--- | ---: | ---: |
| Control | 9.503 | 9.367 |
| Compact photons | 9.392 | 9.270 |

The [allocation](https://github.com/murnanedaniel/Geant5/blob/bd6f27c9da326f6d97c153383d3367d8d2bdcec4/results/gpu-native-2026-12-13/63121287/series.csv)
returned failure because the sign split failed preflight.
The word-pair arm failed the independent receipt check.
Neither rejected candidate contributes to the table.

Repeat the unchanged photon binary on four 80 GB A100s.
Keep the 32 GB device bound and the assignment of job
63120471. Require matching receipts across both binaries
and both card sizes. Allowing for allocation variation
in the control, I expect a single pass between 9.16 and
9.43 ms per event. This tests replication of the cost.

## Ordered child lookup on the live path

Job 63124072 took [109.25 ms per event](https://github.com/murnanedaniel/Geant5/blob/86054c193386c8655c0d7a5129f562f36fd6c01b/results/gpu-native-2026-12-13/host-controls.csv)
with ordinary lookup and 116.26 with ordered lookup.
All 94,959,750 removals in the [128 events](https://github.com/murnanedaniel/Geant5/blob/86054c193386c8655c0d7a5129f562f36fd6c01b/results/gpu-native-2026-12-13/63124074/stack/children.json)
used the newest child. The shadow path took 106.66 ms.
Output audit 63124074 passed for both arms. The combined
step and score reuse arm used [10 to 12 of 16 workers](https://github.com/murnanedaniel/Geant5/blob/86054c193386c8655c0d7a5129f562f36fd6c01b/results/gpu-native-2026-12-13/63124072/threads.csv)
in each process. Both jobs reported failure for that
arm. It has no valid clock.

## Compact charged packets

In [job 63122107](https://github.com/murnanedaniel/Geant5/blob/11dc22a0327ff90549756e0184855344c82078aa/results/gpu-native-2026-12-13/63122107-packed/against-63120471.json)
the 224-byte charged packet matched the complete group
receipts from job 63120471. It took 9.715 ms per event
on one pass and 9.599 over four passes. The control on
that allocation took 9.286 and 9.174 ms respectively.
The longest measured group latency with the shorter
packets was 1.365 seconds.

## Two to four independent live graphs on each A100

The control of job 63123874 allocated four output buffers
and two execution lanes per card. Test a larger pool on
80 GB A100s. Give each lane independent navigation and
physics buffers, graph state and workspace. Keep two
output buffers per lane. Set a separate limit of 64 GB
per device and leave the shared 8 GiB pinned reply pool
per card unchanged. Never move a Geant4 callback or a
track between events.

Use the same GPU and host binaries at each width. Compare
two, three and four simultaneous graphs at 32 Geant4
workers per card on the 512 events of job 63119977.
Time the complete node with regional Celeritas. Verify
the actual GPU allocations and the service request
multiset for each event. Require matching ancestry, draw
and process receipts, identical raw deposits and all
saved collections for both engines against the earlier
controls. The comparison charges the larger setup and
final drain to the through-exit clock.

I expect a 5% to 12% reduction in time waiting for replies
at three lanes and at most a further 3% at four. I predict
a 1% to 5% faster event loop at the best width. Extra
setup could cost more than this saves on a short run.

## More Geant4 workers on larger cards

Job 63123978 ran 512 complete events with the trained
native reader and regional Celeritas on four 80 GB A100s.
Audit 63123992 verified the native output and checked
the readout and ancestry for both engines. Each row uses
the same generator input. The [clocks](https://github.com/murnanedaniel/Geant5/blob/245b6a86c9981e48aa1691a08c9efd40e3058fc2/results/gpu-native-2026-12-13/whole.csv)
are node milliseconds per event.

| Workers per card | First | Native loop | Regional loop | Native through exit | Regional through exit |
| ---: | :--- | ---: | ---: | ---: | ---: |
| 32 | Native | 109.81 | 136.79 | 229.86 | 276.20 |
| 40 | Regional | 119.61 | 97.74 | 238.23 | 205.38 |
| 48 | Native | 107.46 | 97.11 | 223.25 | 204.20 |

Native won the first pair. The four Celeritas processes
[finished 25.88 seconds apart](https://github.com/murnanedaniel/Geant5/blob/245b6a86c9981e48aa1691a08c9efd40e3058fc2/results/gpu-native-2026-12-13/63123978-t32/external/times.json)
in that pair. The clocks do not identify the cause.
At the best worker count for each engine in this sweep,
regional Celeritas was faster on both clocks. The earlier
regional sweep in job 63121453 also had a faster result.

Files are under `Geant5_work/gpu/astra/p3-whole-63123978-tN/`
with N equal to the worker count. The SHA256 for each
`p3-wholecheck-63123992-tN/large.sha256` appears with
the corresponding clock.

## Replaying emissions from the original source index

Job 63124387 rejected the second bremsstrahlung schedule.
The [first differing deposit on each card](https://github.com/murnanedaniel/Geant5/blob/66411d260475360eed1d51e8816f0c370470fa09/results/gpu-native-2026-12-13/63124387/first.csv)
had the same cell, track and step in both arms. Each energy
differed by one representable float value. These examples
do not identify the first divergent operation. The digest
check stopped the trial before timing. Both tested ways
of deferring the emission failed their controls.

## Fixed-work scaling with fresh inputs

In job 63124219, every width processed the same 1,024
events, including the same ancestry, track endings and
returns. [All group counts](https://github.com/murnanedaniel/Geant5/blob/e1bac0b1fcb184dad87836e4b92809fd38751a99/results/gpu-native-2026-12-13/63124219/scaling.csv)
matched for charged steps, photon flights, planes, waves
and peak live populations. Each scored group matched its
hit digest and counts from job 63122970. Each unscored
group had zero hit and cell records.

| Active A100s in job 63124219 | With hits, ms/event | Without hits, ms/event | Full speedup | Longest scored group, ms |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 38.226 | 37.697 | 1.00 | 1233.80 |
| 2 | 19.180 | 18.912 | 1.99 | 1235.07 |
| 4 | 9.640 | 9.510 | 3.97 | 1287.07 |

The [five measured trials](https://github.com/murnanedaniel/Geant5/blob/e1bac0b1fcb184dad87836e4b92809fd38751a99/results/gpu-native-2026-12-13/63124219/rates.csv)
at full width ranged from 9.634 to 9.649 ms with hits.
The four-card median group latency was 1,207.37 ms.
For the smaller final group on each card the median
was 549.03 ms. The timed path waits for the final
transfer and verifies its hit checksum before returning.
Group intervals include overlapping work. Adding them
would overstate the wall time.

[Memory telemetry](https://github.com/murnanedaniel/Geant5/blob/e1bac0b1fcb184dad87836e4b92809fd38751a99/results/gpu-native-2026-12-13/63124219/resources.json)
peaked at 29,931 MiB per card. The host pinned 141.85 GB.
The largest recorded queue held 1,565,119 tracks.
Each card reached 100% sampled GPU use. Mean utilization across
the whole invocation was 56.6% on the first card and
29.6% on the second. The last two averaged 16.3% and
16.4%. The [samples](https://github.com/murnanedaniel/Geant5/blob/e1bac0b1fcb184dad87836e4b92809fd38751a99/results/gpu-native-2026-12-13/63124219/devices.csv)
include checks and intervals with some cards idle.
They cannot isolate utilization during the four-card trials.

In [build 63124154](https://github.com/murnanedaniel/Geant5/blob/e1bac0b1fcb184dad87836e4b92809fd38751a99/results/gpu-native-2026-12-13/63124219/cuda.log)
the compiler reported spill stores of 12 bytes and loads
of 36 bytes for a CUB selection kernel. No transport
kernel had a nonzero reported spill count. These are
compiler reports. They do not measure memory traffic.

## Input and grouping checks for the long delivery pass

Job 63123871 reached the time limit while hashing the
individual producer files. Slurm cancelled dependent
job 63123922 before it ran. Job 63124865 checked the
saved outputs of job 63123871 again. I compared all
214,806,711 records between the original and regrouped
banks after mapping the event ID, and matched the first
1,024 events to job 63119700 byte for byte. The recovered
checksums matched all five original bank checksums.

The files remain in `Geant5_work/gpu/astra/p3-golden-63123871/`.
The recovered manifests in `p3-verify-63124865/` use that
directory as the path root. The SHA256 of the
[bank manifest](https://github.com/murnanedaniel/Geant5/blob/c723959d2ddfb836ca6e506aad40748921ca4939/results/gpu-native-2026-12-13/63124865/hashes.sha256)
is `d814ac0fb0a8fffd4f9732d8ebf0179a876872d3fe0e4a88fdabca9b71ae501a`.
For the [producer files](https://github.com/murnanedaniel/Geant5/blob/c723959d2ddfb836ca6e506aad40748921ca4939/results/gpu-native-2026-12-13/63124865/large.sha256)
it is `faaa7a827a3b827e35a86358d9e81e79851db25709a526385283ccf1b78868cd`.

The [finer charged grouping](https://github.com/murnanedaniel/Geant5/blob/c723959d2ddfb836ca6e506aad40748921ca4939/results/gpu-native-2026-12-13/63124162/against-63120471.json)
in job 63124162 matched all receipts of job 63120471.
It took 9.515 ms on one fresh pass and 9.405 over four
passes, both above target.

## Regional initialization correction

I omitted the early absorber setup from the frozen
steering in jobs 63124673 and 63124890. The former
stopped when Celeritas requested the missing ECal
absorber region. I cancelled my own graph-width job
63124890 after confirming the same steering digest.
Neither allocation gives a valid speed comparison.

Apply the regional setup to every direct full-event driver.
Before resubmission require an exact match to the frozen
DD4hep steering from job 63123874. The executable inputs,
worker counts, checks, clocks and forecasts for the two
experiments remain unchanged.

## Bracket both service schedules with ordinary dispatch

The control in job 63124597 took 290.33 ms per event.
One process finished more than 23 seconds after every
other process. Its event 22 alone took 30.16 seconds,
of which only 0.57 seconds was in GPU exchange. There
is no basis for crediting a large speedup to the handlers
from this comparison. Retain every event and repeat the
test with the same build. Reverse the order of the two
queue choices and run the ordinary control again last.
Compare against the faster ordinary control and keep both
in the record. Require the original receipt checks. I
retain the prediction of at most 3% reduction in wall
time. A new worker coverage failure invalidates that arm.

## Exchange cost with dedicated GPU handlers

Audit 63124604 verified the ordinary control against job
63114921 and both handler settings against the control.
The [output checks](https://github.com/murnanedaniel/Geant5/tree/3923c1971046ff8be5518955af210108b28e7f6c/results/gpu-native-2026-12-13/63124604)
covered every contribution file and all 37 collections.
All arms made the same 62,157 launches in job 63124597.
The input was the 128-event calorimeter bank.

| Job 63124597 | Node ms/event | Mean worker exchange ms/event | Mean worker playback ms/event | Process finish spread, seconds |
| :--- | ---: | ---: | ---: | ---: |
| Direct | 290.33 | 534.08 | 1209.70 | 24.23 |
| Arrival order | 108.01 | 533.12 | 1251.80 | 0.70 |
| Bounded short request priority | 105.05 | 540.60 | 1219.56 | 0.90 |

The [exchange times](https://github.com/murnanedaniel/Geant5/blob/3923c1971046ff8be5518955af210108b28e7f6c/results/gpu-native-2026-12-13/63124597/dispatch.json)
include waiting for a reply. Neither schedule reduced
mean worker exchange time by the predicted 4%. In the
[direct run](https://github.com/murnanedaniel/Geant5/blob/3923c1971046ff8be5518955af210108b28e7f6c/results/gpu-native-2026-12-13/63124597/processes.csv)
the last process took 37.16 seconds, while the other
three took at most 14.03 seconds. The logs do not identify
what caused the long tail. The apparent wall time gain
needs a repeat.

## Sparse photon groups in the same allocation

The [sparse photon arm](https://github.com/murnanedaniel/Geant5/blob/a235e9ba6eba71dab32f2418ed6dc70ea6074e9c/results/gpu-native-2026-12-13/63122107-sparse/against-63120471.json)
of job 63122107 also preserved every original group
receipt. It delivered a single pass in 9.484 ms per
event. Four continuous passes took 9.369 ms per event.
Both medians were slower than the control on the same
cards. The [fresh pass comparison](gpu_native.md#sustained-delivery)
includes the charged and photon variants that matched
the original receipts.

## Photon refill vote results

Job 63122854 ran all seven implementations on the
same four A100s. The [control executable](https://github.com/murnanedaniel/Geant5/blob/7c38cd8cb991234d74bfaf168c88b7d75c012d63/results/gpu-native-2026-12-13/63122854-lane0/against-63119219.json)
matched the earlier flight implementation on every
group receipt. Each child matched its parent on the
same 512 events.

| Program in job 63122854 | Planes per vote | Threads per block | Blocks | Fresh ms/event |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 4 | 128 | 432 | 9.747 |
| 1 | 2 | 128 | 432 | 9.797 |
| 2 | 1 | 128 | 432 | 9.841 |
| 3 | 8 | 128 | 432 | 9.712 |
| 21 | 2 | 96 | 540 | 9.834 |
| 25 | 2 | 64 | 864 | 9.780 |
| 33 | 2 | 128 | 864 | 9.828 |

Every two-plane variant lost to the parent. Program 3
saved 0.35% with less frequent voting, short of the
predicted gain. This change lacks replication on a longer
input. It did not contribute to the 9.286 ms control in
job 63122107. The [search archive](https://github.com/murnanedaniel/Geant5/blob/72acaa25320af5563c32ee6c4b0d4600e8423437/results/gpu-native-2026-12-13/lane1.json)
contains the individual fitness values and proposed
children. Its local path is `Geant5_work/gpu/astra/evolve/lane1.json`
with SHA256 `144a9ed453e51616143ef7546bd031ad204ff45d57541b576f88f75d5be4285e`.

## Starting from a prefix

The [last arm of job 63122107](https://github.com/murnanedaniel/Geant5/blob/dae5120c4f6878f5126ba66550afd79e68f4f86d/results/gpu-native-2026-12-13/63122107/series.csv)
finished the comparison on the same allocation as the
9.286 ms control. It grouped the first 96 events separately,
so its event groups differ from those of that control.
Within this arm both paths used identical groups.
The [prefix check](https://github.com/murnanedaniel/Geant5/blob/dae5120c4f6878f5126ba66550afd79e68f4f86d/results/gpu-native-2026-12-13/63122107/head/prefix.csv)
verified the early copies and final counts. Total hit,
cell, track end, birth and return counts matched the
original assignment. There is no comparison of digests
across different groupings. Overlapping grouping with
transport and using the mailbox took 9.575 ms per event
versus 9.502 for its own control.

## Cooperative schedules with identical samplers

[Job 63124950](https://github.com/murnanedaniel/Geant5/blob/2cec23869b2f0b580bc1069acc0b4b98bdcc92f8/results/gpu-native-2026-12-13/63124950/series.csv)
ran the ordinary graph and both cooperative schedules
with the shared sampler from build 63124355. All three
completed the preflight. The graph also matched the
[original photon control](https://github.com/murnanedaniel/Geant5/blob/7c38cd8cb991234d74bfaf168c88b7d75c012d63/results/gpu-native-2026-12-13/63124950-grid0/against-63119219.json)
on all 20 group receipts. Both the [staged grid](https://github.com/murnanedaniel/Geant5/blob/e3a956b4491f6058d6e0d21d513824cdab4f857d/results/gpu-native-2026-12-13/63124950-grid1/against-63124950-grid0.json)
and the [fused grid](https://github.com/murnanedaniel/Geant5/blob/2cec23869b2f0b580bc1069acc0b4b98bdcc92f8/results/gpu-native-2026-12-13/63124950-grid2/against-63124950-grid0.json)
matched their own graph control.

| Job 63124950, 512 events | One pass, ms/event | Four passes, ms/event |
| :--- | ---: | ---: |
| Ordinary graph with shared sampler | 13.985 | 13.991 |
| Cooperative, staged navigation | 12.014 | 12.007 |
| Cooperative, fused navigation | 13.192 | 13.222 |

Both schedules improved on the matched control, contrary
to my prediction. Staged navigation saved 14.1% on one
pass. Its 12.014 ms was still above the 9.735 ms of
job 63119219 on the same events. This comparison across
builds includes changes in compiler output.

## Live graph width result

Job 63125095 used two to four concurrent graphs on each
80 GB A100. Audit 63125100 verified every work histogram
and request multiset, the corresponding native raw files
and all 37 saved collections for each engine against job
63119977. Use the [process clocks](https://github.com/murnanedaniel/Geant5/blob/b4d19cfdb2fb2a3ab904a235a6d2648dbc8a1ce0/results/gpu-native-2026-12-13/whole.csv)
for speed. The worker intervals overlap.

| Graphs per card | Peak allocation at setup, GB | Mean worker exchange, ms | Native loop | Regional loop | Native through exit | Regional through exit |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [2](https://github.com/murnanedaniel/Geant5/blob/b4d19cfdb2fb2a3ab904a235a6d2648dbc8a1ce0/results/gpu-native-2026-12-13/63125100-g2/pools.json) | 24.69 | 475.86 | 114.48 | 96.75 | 256.68 | 196.76 |
| [3](https://github.com/murnanedaniel/Geant5/blob/b4d19cfdb2fb2a3ab904a235a6d2648dbc8a1ce0/results/gpu-native-2026-12-13/63125100-g3/pools.json) | 36.66 | 419.22 | 113.87 | 98.44 | 223.22 | 199.12 |
| [4](https://github.com/murnanedaniel/Geant5/blob/b4d19cfdb2fb2a3ab904a235a6d2648dbc8a1ce0/results/gpu-native-2026-12-13/63125100-g4/pools.json) | 48.63 | 424.55 | 152.13 | 98.27 | 260.85 | 223.22 |

The last four columns are node ms per event on the same
512 events. A third graph reduced mean worker exchange
by 11.9%, but the native loop improved by only 0.5%.
With four graphs the native processes started their
event loops 42.17 seconds apart. That arm cannot isolate
the effect of another lane. Regional Celeritas led all
three pairs through exit.

## Repeating dedicated GPU dispatch

Job 63125136 bracketed the two queues with ordinary
controls. [Audit 63125138](https://github.com/murnanedaniel/Geant5/tree/652dcececbf4c417a272e2c3bbd70d67e314b93c/results/gpu-native-2026-12-13/63125138)
verified each setting against its control and the original
reader. The [worker spans](https://github.com/murnanedaniel/Geant5/blob/652dcececbf4c417a272e2c3bbd70d67e314b93c/results/gpu-native-2026-12-13/63125136/dispatch.json)
again include long tails. This time they affected both
queue variants.

| Job 63125136 on the 128-event bank | Node ms/event | Mean worker exchange ms/event | Process finish spread, seconds |
| :--- | ---: | ---: | ---: |
| Direct, first | 109.20 | 509.20 | 1.31 |
| Short requests first | 370.95 | 555.18 | 33.52 |
| Arrival order | 386.28 | 538.26 | 36.45 |
| Direct, last | 109.96 | 496.44 | 0.87 |

Both handler variants cost more in mean exchange than
either direct control. The wall time differences from
the original run in job 63124597 did not reproduce.
Neither trial supports adopting the thread pool.

## Checking auxiliary output without writing a second copy

In job 63125103, both native arms delivered the full
EDM4hep files and computed SHA256 over the sorted auxiliary
records. The [first arm](https://github.com/murnanedaniel/Geant5/tree/fdd70f4b81933cd60ecabc8def031a1b50180160/results/gpu-native-2026-12-13/63125104-keep)
also wrote the records. The [second arm](https://github.com/murnanedaniel/Geant5/tree/fdd70f4b81933cd60ecabc8def031a1b50180160/results/gpu-native-2026-12-13/63125104-digest)
kept just the auxiliary checksums alongside the normal
production output. Audit 63125104 matched every digest
to job 63119977. Each arm matched 110,812,734 contributions
in the saved events. All 37 collections matched the prior
run of the corresponding engine.

| Job 63125103, 512 events | Native loop | Regional loop | Native through exit | Regional through exit |
| :--- | ---: | ---: | ---: | ---: |
| Both copies, native first | 121.87 | 154.60 | 247.39 | 264.32 |
| Checksums, regional first | 114.26 | 138.59 | 239.89 | 280.96 |

The [clocks](https://github.com/murnanedaniel/Geant5/blob/fdd70f4b81933cd60ecabc8def031a1b50180160/results/gpu-native-2026-12-13/whole.csv)
are node ms per event. Removing the extra disk write
coincided with a 3.0% drop in native time through exit.
The launch order also changed. Native won both pairs on
both clocks, with substantial differences in the launch
of each engine's four processes.

| Job 63125103, spread in first event starts | Native seconds | Regional seconds |
| :--- | ---: | ---: |
| Both copies | 0.01 | 36.55 |
| Checksums | 6.19 | 28.57 |

The [individual process spans](https://github.com/murnanedaniel/Geant5/blob/13f9ed103e33160c1ab5c5391136b1aa9073db30/results/gpu-native-2026-12-13/regional-spans.csv)
include this spread in the elapsed time. In each pair
the longest Celeritas process loop was shorter than the
longest native process loop. The fastest prior regional
launch was also faster through exit than either native
arm here. These comparisons do not establish a general
end-to-end advantage.

The large files are under `Geant5_work/gpu/astra/p3-whole-63125103-keep/`
and `p3-whole-63125103-digest/`. The manifest SHA256 values
are in the clock record, with the corresponding audit
labels under `p3-wholecheck-63125104-keep/` and
`p3-wholecheck-63125104-digest/`.
