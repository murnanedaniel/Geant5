# GPU shower experiments that did not advance

[Decision and fastest clocks](gpu_native.md) · [Predictions and tests](gpu_native_experiments.md) · [Evidence index](https://github.com/murnanedaniel/Geant5/blob/2e96e13759d288c998de6685e0f9c44448882fab/results/gpu-native-2026-12-13/README.md)

A failed check rules out that implementation. A slower
measurement ranks the tested schedules only. A trial that
could not initialize has no speed result. Improvements on
partial work still need a comparison through delivery and
a physics decision.

Times are node milliseconds per event unless a column
says otherwise. Job numbers refer to Slurm. Use the
[chronology](https://github.com/murnanedaniel/Geant5/blob/2e96e13759d288c998de6685e0f9c44448882fab/results/gpu-native-2026-12-13/chronology.csv)
for the prediction revisions, including repeats and trials
that stopped before timing. Distinct uses of the same
generator event count only once toward sample size.

## Correctness stopped the trial

| Change | Decisive observation | Job |
| :--- | :--- | :--- |
| Specialize the charged cross sections | 13,565 changed records in the charged replay | 63102402 |
| Original complete shower model | Failed the first independent comparison | 63104136 |
| Initial overlap with alternating buffers | 28 return differences on one card. The input kernel used the wrong slot. | 63107377 |
| Five-pass warm-up on a large bank | Exceeded the ten-second receipt limit before timing | 63108389 |
| Force more resident charged blocks | Both alternatives changed 32,239 records in their first check | 63108936 |
| First electron range implementation | Kept an electron rejected by the Geant4 range check. The corrected table passed the witness. | 63108307, 63108925, 63109079 |
| Late stopping positron | Failed energy accounting in event 165. The repair restored both annihilation daughters and the two stack rejections. | 63109120, 63109476 |
| First production truth treatment | Four individual failures on 1,024 pairs. Suspension bookkeeping was then repaired. | 63109500 |
| Repaired truth treatment | Two individual failures and 64 unresolved on 512 new pairs. No family-wise failure or equivalence pass. | 63112424 |
| Initial full-node seed mapping | Event keys did not match. The corrected comparison used job 63117887. | 63117651 |
| First persistent grid | 1,505,362 to 1,528,984 keyed differences per group | 63117890 |
| Architecture-specific host code | Failed the zero-field guard. The strict branch build subsequently passed the offline check. | 63117694, 63119089, 63122686, 63123193 |
| Original auxiliary midpoint | 181 raw mismatches in 143 events. Using the packet pre-point restored all 113,234,821 records without changing the saved event. | 63119370, 63122279, 63122291 |
| Charged interpolation index | Hit digests differed in all 20 groups across executables | 63119937 |
| Energy-specific kernels | Changed the column digest. The shared sampler retry cost 12.404. | 63119939, 63123025 |
| Coalesced mapped ancestry | Latency guard tripped with zero timed trials complete | 63120379 |
| Separate charge signs | Preflight digest failed, exit 134 | 63121287 |
| Philox word pairs | 40 different group digests, one extra terminal and one fewer return | 63121287 |
| Cooperative kernels without a common sampler | Two return or contribution checks failed. The wrong entry point was used. | 63122116 |
| Defer bremsstrahlung | Full state changed with equal draw counts. The index retry changed an energy by one float spacing on each card. | 63123615, 63124387 |
| Combine event, collection and cell into one key | Failed work check in the two-sort trial | 63123736 |
| Ordered children with step and score reuse | Only 10 to 12 of the requested 16 workers processed events per process | 63124072 |
| Missing early absorber registration | Celeritas could not find the ECal absorber region. The second job had the same packaging error and was cancelled. | 63124673, 63124890 |

The [range and positron witnesses](gpu_native.md#which-work-is-on-the-gpu)
and the [independent gate records](https://github.com/murnanedaniel/Geant5/blob/2e96e13759d288c998de6685e0f9c44448882fab/results/gpu-native-2026-12-13/63112424/decision.json)
remain separate from all later timing controls.
The [word-pair comparison](https://github.com/murnanedaniel/Geant5/blob/2e96e13759d288c998de6685e0f9c44448882fab/results/gpu-native-2026-12-13/63121287-words/against-63120471.json)
is an example of why comparing two paths in one binary
can miss a change in both.

## Device schedules and transfer

The [early graph archive](https://github.com/murnanedaniel/Geant5/blob/2e96e13759d288c998de6685e0f9c44448882fab/results/gpu-native-2026-12-13/variants.csv)
records each individual schedule, input size and parent.
Its slowest-card clock excludes parts of delivery. It
cannot establish the full 9.3 ms target. The append test in job 63104775 took 9.064 ms.
The repeated bank in job 63107919 took 9.06 ms.
Both predate the range and positron repairs.

| Early change | Slowest wall ms/event | Comparison in same job | Job |
| :--- | ---: | ---: | ---: |
| One charged step per wave | 113.25 | 49.41 for four | 63104020 |
| Depth 64 | 30.66 | 25.21 at depth 16 | 63104279 |
| Depth 16 with smaller grids | 26.15 | 25.21 with original grids | 63104279 |
| Depth 16 after tally and resume changes | 21.50 | 17.59 with shallower traversal | 63104446 |
| Split depth two | 12.79 | 12.28 at depth one | 63104491 |
| Tail 64 with 32,768 buffered | 11.90 | 11.10 with 131,072 buffered | 63104641 |
| Sort by photon direction, photon energy, charged energy or all three | 12.26 to 12.39 | 12.23 unsorted | 63104662 |
| Bigger batch, smaller blocks or both | 10.06 to 10.50 | 9.85 with the original grouping | 63104758 |

Use the [continuous archive](https://github.com/murnanedaniel/Geant5/blob/2e96e13759d288c998de6685e0f9c44448882fab/results/gpu-native-2026-12-13/continuous.csv)
to separate repeated passes, compile controls and model
revisions. In job 63112440 the alternative rate path took
9.588 versus 9.446 for the repeat. Neither met the target.
The next table uses fresh input preparation.

| Fresh delivery change | Measured reason to leave it out | Job |
| :--- | :--- | :--- |
| Longer sparse tail or lower photon carry threshold | 10.220 and 10.259 versus 10.210 with staged writes | 63118056 |
| Cooperative grid with common samplers | 12.075 versus columnar output at 10.116 on a separate allocation | 63118533, 63117850 |
| Repeat with serial setup | Both grids beat their common graph control at 13.985. The better grid still took 12.014 versus 9.735 on the earlier schedule. | 63124950, 63119219 |
| Map the final group to host memory | 12.808, followed by the failed burst retry | 63118785, 63120379 |
| Limit registers for higher occupancy | 10.620 and 10.575 versus 10.438 with overlap alone | 63119939 |
| Separate irregular charged crossings | Only 1.98% went to the second kernel. Cost 9.821 versus 9.735 in the earlier run. | 63120500, 63119219 |
| Grid-constant descriptor | Same 214 registers and 2,128 stack bytes. No timing was taken. | 63121273 |
| Direct scatter with early ancestry copies | 9.692 versus 9.636 for the direct control | 63121278 |
| Continue a second charged step in dense warps | 11.617 alone or 11.464 with grouping versus 10.171 | 63121427 |
| Compact charged geometry | 9.64 versus 9.48 on the earlier input schedule | 63122779, 63120471 |
| Larger resident groups | 9.63 versus 9.46 on an earlier large card allocation | 63123513, 63122970 |
| Narrower charged bins alone | 9.51 versus 9.48 on the earlier schedule | 63124162, 63120471 |
| Group the first 96 events separately and publish partial returns | 9.575 versus 9.502 with the same assignment | 63122107 |
| Shorten the photon vote interval | All four two-plane programs lost to the four-plane control at 9.747. Eight planes won at 9.712 but missed the target. | 63122854 |
| Compress charged packets or combine rare photon outcomes | 9.715 and 9.484 versus 9.286 on the same cards | 63122107 |

The [launch archive](https://github.com/murnanedaniel/Geant5/blob/2e96e13759d288c998de6685e0f9c44448882fab/results/gpu-native-2026-12-13/launch2.json)
retains the rejected mutations and their parents. In job
63121427 the best child took 10.070 compared with 10.098
for its parent. That small within-job gain did not beat
the earlier schedule in job 63119371.

The [full-length retry](gpu_native.md#one-pass-over-four-complete-files)
in job 63124925 used one final drain for 5,120 events.
It reached 9.497 ms, missing the target in all five trials.

## Geant4 continuation and event output

[Host variant records](https://github.com/murnanedaniel/Geant5/blob/2e96e13759d288c998de6685e0f9c44448882fab/results/gpu-native-2026-12-13/host-controls.csv)
include the individual search candidates, timing eligibility
and hashes. These clocks start at the calorimeter boundary.
The [complete event runs](https://github.com/murnanedaniel/Geant5/blob/2e96e13759d288c998de6685e0f9c44448882fab/results/gpu-native-2026-12-13/whole.csv)
start from HepMC. Results from the two inputs are not pooled.

| Calorimeter input change | Result on the live loop | Job |
| :--- | :--- | :--- |
| Add a flat child table or dense IDs to the asynchronous reader | 125.74 and 125.61 versus 122.51 for the reader alone | 63113544 |
| Cache the touchable path in the first streaming attempt | 142.03 versus 141.36 | 63114170 |
| Pin both hardware threads or only physical cores | 131.15 and 125.22 versus 125.49 without pinning | 63114262 |
| Retire completed tracks at stacking | 156.18 versus 139.25, then 132.98 versus 122.36 with asynchronous return | 63114915, 63114921 |
| Reuse the physical volume | 120.72 versus 107.00 for direct paths with interior lookup | 63114921 |
| Join two asynchronous requests | 128.34 despite a slow 200.10 local control. The earlier single-request service took 122.51. | 63117449, 63113544 |
| Pack two passive steps together | 122.87 versus 121.97 with asynchronous return | 63117451 |
| Link-time optimization and combined host changes | 107.76 and 120.39 versus 106.60 | 63117694 |
| Start transport before the input closes | 112.91 to 115.75 versus 109.97 | 63117820 |
| Compress the complete step journal | 112.79 versus 106.65 | 63119908 |
| Reuse precomputed cell coordinates | 118.70 in use versus 106.88 with extra checking. The comparison does not isolate a win. | 63121402 |
| Always remove the newest child first | All 94,959,750 removals hit the top, but cost rose from 109.25 to 116.26 | 63124072 |
| Dedicated dispatch threads | Mean exchange of 533.12 or 540.60 worker ms versus 534.08. A delayed control process dominated the node clock. | 63124597 |
| Repeated handler queues | 538.26 to 555.18 ms of worker exchange against 496.44 to 509.20 for direct dispatch | 63125136 |

| Full-event change | Reason it did not establish an end-to-end lead | Job |
| :--- | :--- | :--- |
| Launch service during setup | 247.02 through exit and 218.06 in reverse order. The profile-trained combination was faster at 208.78. | 63118150, 63119110, 63121722 |
| Admit a prefix under light pressure | 106.09 loop versus 104.96 for direct upload | 63119481, 63119377 |
| Put highest energy first | Native loop increased from 106.92 to 111.13 | 63119727 |
| Put highest multiplicity first | 235.49 through exit versus the faster default Celeritas order at 233.54 | 63122929 |
| Two auxiliary writers | 210.30 versus 209.01 with shared setup and direct writes | 63121041 |
| Shared container and local data restoration | Best native through exit 220.32 versus regional 209.19 in that pair | 63121453 |
| Local event file followed by durable copy | 223.49 through exit versus regional 196.19 | 63122447 |
| Short branch traversal plus shared setup | Best native through exit 214.66 versus regional 199.27 in that pair | 63123420 |
| Add more workers than hardware threads | Best native through exit 223.25 versus regional 204.20 | 63123978 |
| Expand the GPU graph pool | A third graph reduced exchange 11.9% but the loop only 0.5%. Native through exit 223.22 versus regional 199.12. | 63125095 |

See [precision through reconstruction](gpu_gate_precision.md)
for the separate tests of primary prefixes, birth addresses,
host turns and first photon flights. None provided the
precision to qualify the GPU.
