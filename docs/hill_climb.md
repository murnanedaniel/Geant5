# The hill climb

**Goal: 1B golden events in 10,000 CPU node-hours and 1 PB.** Everything else in this repository serves it.

## Budget per event

- 10,000 node-hours / 1e9 events = 36 node-ms per event = 100,000 events per node-hour.
- A Perlmutter CPU node has 128 cores, so 36 node-ms is about 4.6 core-seconds.
- 1 PB / 1e9 events = 1 MB per event.

## Where we start

Generation and Geant4 as shipped are measured by the benchmark suite of this repository
([baseline](benchmarks/baseline.md), [generation](benchmarks/generation.md), [generation on the whole node](benchmarks/generation_packed.md)), by the ledger convention below. The
other rows are imported from earlier ColliderML studies, with the timing conventions of those studies, and stay
`imported` until the suite reproduces them.

| Stage | node-ms per event | Status | Note |
|---|---|---|---|
| Event generation (MadGraph NLO + Pythia) | 411 | measured | 8,759 events per node-hour, tarball staging included; the node is 3% busy |
| Event generation, 16 runs per node, channels split (pinned image) | 49.6 | measured, accepted under decision 0007 | 72,639 events per node-hour, long run, start-up and the wait for the last run included; the node is 71% busy |
| Event generation, the same layout with the process rebuilt with Ninja | 30.9 | measured, accepted under decision 0007 (17 of 17 quantities within two standard errors; not resolved at 0.1%) | 116,566 events per node-hour, one wave on one node, 73 GiB summed RSS; the earlier process in the same job on another node 47.8 ([generation on the whole node](benchmarks/generation_packed.md)) |
| Event generation, the process rebuilt with Ninja and compiled at `-O3` | 28.3 | measured, the same events as the default build (840,000 parton events identical as printed), accepted under decision 0007 (17 of 17) | 127,116 events per node-hour, three nodes, one wave each, 75 GiB summed RSS; the default build on the same nodes 30.9 ([generation on the whole node](benchmarks/generation_packed.md)) |
| Event generation, the same with `-march=znver3` and no fused multiply-add | 27.1 | measured, identical where compared: 280,000 parton records as printed against the `-O3` build on one node, and another 280,000 against the default build. On the other node the `-O3` reference lost its shower, consistent with a damaged download of a PDF set | 132,752 events per node-hour, two nodes, one wave each, 70 GiB summed RSS; the `-O3` build on the first node 28.8 against 27.5 ([profile](benchmarks/generation_profile.md#build-without-fused-multiply-add)) |
| Event generation, the same build with 24 runs per node | 26.4 | measured, 560,000 parton records identical as printed in the 32 runs whose seeds both layouts share. The extra 8 runs per node have no counterpart | 136,274 events per node-hour, the same two nodes, one wave each, 98 GiB summed RSS ([profile](benchmarks/generation_profile.md#24-concurrent-runs)) |
| Event generation, the same with repeated Born matrix elements copied | 23.5 | measured, all 840,000 parton records identical as printed to the build without the copies, 24 runs on each of two nodes | 153,098 events per node-hour, one wave on each node, 100 GiB summed RSS; without the copies 26.9 on the same nodes ([page](benchmarks/generation_born.md)) |
| Event generation, the same with currents reused across helicities in the real emission (helicity reuse A) | 22.4 | measured side by side, all 48 LHE files identical as printed with and without A and to job 62992446, 24 runs on each of two nodes. The figure is 23.51 less the measured saving of 4.9% (1.15 node-ms) | job 63066675: 22.5 with A and 23.7 without on the same nodes, packs in opposite order ([page](benchmarks/generation_real_emission.md#result)) |
| Event generation, the same with four helicities per call in the real emission (screen A) | 18.5 | measured side by side, all 48 LHE files identical with and without the change, 24 runs on each of two nodes. The figure is 22.4 times the mean measured ratio of 0.827 (3.9 node-ms less) | job 63078822: ratios 0.830 and 0.824 against helicity reuse A on the same nodes, packs in opposite order ([page](benchmarks/generation_helicity_simd.md#official-layout-result)) |
| Event generation, the same with four helicity configurations per call in the Born matrix element of `P0_gg_ttxgg` (Born screen) | 16.9 | measured side by side, all 48 LHE files identical with and without the change, 24 runs on each of two nodes. The figure is 18.5 times the mean measured ratio of 0.912 over both orders (1.6 node-ms less) | job 63085604: ratios 0.933 and 0.891 against screen A on the same nodes, packs in opposite order ([page](benchmarks/generation_born_screen.md#official-layout-result)) |
| Geant4, as shipped | 258 | measured | 13,963 events per node-hour, 16 x 8 threads, long run, start-up and exit included |
| Geant4, three exact speedups together | 241 | measured, bit-identical to stock | 14,930 events per node-hour, long run; stock in the same job 258.2 ([combined](benchmarks/exact_combined.md)) |
| Geant4, exact speedups with link-time optimisation and profile guidance | 196 | measured, bit-identical to stock on the gate events | 18,337 events per node-hour, long run; combined exact build in the same job 244.7 ([build](benchmarks/build_level.md)) |
| Geant4, exact speedups built with LTO and link options | 224.5 | measured, bit-identical to the combined exact build (256 events, one thread and 16 x 8 on the seeding patch) | 16,039 events per node-hour, long run; combined exact build in the same job 244.7, stock 262.9 ([build level](benchmarks/build_level.md)) |
| Geant4, exact speedups, profile-guided build with LTO and link options | 196.3 | measured, bit-identical to the build with LTO and link options (256 events; one thread; and 16 x 8 on the seeding patch with the profile-guided Geant4 and a DD4hep without profile) | 18,337 events per node-hour, long run; trained on 64 golden events; combined exact build in the same job 244.7, stock 262.9 ([build level](benchmarks/build_level.md)) |
| Geant4, profile-guided build with `initial-exec` TLS, Geant4 preloaded | 193.6 | measured, bit-identical to the profile-guided build (256 events; one thread and 16 x 8 on the seeding patch) | 18,595 events per node-hour, long run; combined exact build in the same job 245.9 ([build level](benchmarks/build_level.md)) |
| Geant4, the same with the name-order patch and the TBB allocator | 185.5 | measured, same hits under decision 0008 (`MuonEndcapHits` reordered); stages after Geant4 identical on reordered input | 19,403 events per node-hour, long run, 65 GiB summed RSS against 101; profile-guided in the same job 197.5, combined 240.3 ([build level](benchmarks/build_level.md)) |
| Geant4, profile-guided build with `initial-exec` TLS, at 16 x 16 threads | 172.1 | measured, bit-identical to the same build at 16 x 8 (256 events on the seeding patch) | 20,914 events per node-hour, long run, 156 GiB summed RSS; the same build at 16 x 8 in the same job 195.4 ([build level](benchmarks/build_level.md)) |
| Geant4, the full stack (name order, TBB allocator) at 16 x 16 threads | 164.5 | measured, bit-identical to the same build at 16 x 8 (256 events on the seeding patch), which has the same hits as stock under decision 0008 | 21,890 events per node-hour, long run, 84 GiB summed RSS; the same build at 16 x 8 in the same job 186.2 ([build level](benchmarks/build_level.md)) |
| Geant4, the full stack at 16 x 16 threads with the slab walk of photons and neutrons | 143.9 | measured, bit-identical to the same build without the walk (256 events, one thread and 16 x 16 on the seeding patch) | 25,016 events per node-hour, long run, 85 GiB summed RSS; the same build without the walk in the same job 164.9 ([slab walk](benchmarks/integrate_out.md)) |
| Geant4, the same with the lean step loop for e- and e+ | 142.1 | measured, bit-identical to the same build without the loop (4,096 new events, 16 x 16 on the seeding patch) | 25,327 events per node-hour, long run, 85 GiB summed RSS; without the loop in the same job 142.7, CPU time 1.9% less. The saving of node time is unresolved in this run; the total below takes the change from the stacked run ([lean step](benchmarks/electron_step.md)) |
| Geant4, the same with the lean step loop and the zero-field driver | 128.9 | measured, bit-identical to the same build without the driver (256 golden events at 16 x 16 on the seeding patch; 4,096 new events without the lean step loop) | 27,927 events per node-hour, long run, 85 GiB summed RSS; without the driver in the same job 144.3, CPU time 6.6% less. Three workers of that reference waited long, so the saving of node time is unresolved. Not in the total below ([zero field](benchmarks/zero_field_steps.md)) |
| Geant4, the full stack with the slab walk and the track records of the truth handler in an array, without the lean step loop | 134.7 | measured, bit-identical to the same build without the change (256 events at 16 x 16 in this configuration; one thread and 16 x 16 on two more); the total below takes the change from the stacked run | 26,727 events per node-hour, long run, 83 GiB summed RSS; 134.7 on a second node; the same build without the change 142.9 and 147.2 on the same nodes ([track arrays](benchmarks/truth_track_arrays.md)) |
| Geant4, the full stack with the slab walk, the track arrays, the lean step loop and the zero-field driver together | 122.2 | measured, bit-identical to the same build with the slab walk alone (256 golden and 4,096 new events at 16 x 16 on the seeding patch) | 29,455 events per node-hour, mean of two long runs on two nodes (121.2 and 123.2), 84 GiB summed RSS; processes not pinned; the build with the slab walk alone in the same jobs 140.9 and 142.1 ([stacked run](benchmarks/stacked_total.md)) |
| Geant4, the same four changes with each process pinned to its own cores | 118.5 | measured, bit-identical to the unpinned build with the slab walk alone (256 golden and 1,024 new events at 16 x 16 on the seeding patch) | 30,389 events per node-hour, mean of two long runs on two nodes, 84 GiB summed RSS; unpinned in the same jobs 121.0 and 120.2 ([pinning](benchmarks/thread_waits.md#long-pools)) |
| Geant4, the same with late tracks stopped after 25.5 ns, their open hits completed, and the 25 ns readout window | 93.8 | measured, accepted under decision [0011](decisions/0011-late-track-limit.md) (19 pass, 0 fail, 47 unresolved in the gate of the limit alone). The output is no longer identical to stock | 38,362 events per node-hour, mean of two long runs on two nodes, 76 GiB summed RSS; the row above repeated in the same jobs 118.6 ([timing](benchmarks/window_timing.md)) |
| Geant4, the same with a compiler profile trained on these options, a profile for the benchmark plugin too, and the constant field in the solenoid | 89.3 | measured, bit-identical to a reference in the same job: the build and options of the row above with a newer benchmark plugin (1,024 new events, 16 x 16 on the seeding patch and one thread) | 40,302 events per node-hour, mean of two long runs on two nodes, 76 GiB summed RSS; that reference in the same jobs 94.1 ([page](benchmarks/retrained_profile.md)) |
| Geant4, the same with events handed out to the threads one at a time | 87.6 | measured, bit-identical to the row above (2,048 new events at 16 x 16 on the seeding patch) | 41,077 events per node-hour, mean of two long runs on two nodes, 76 GiB summed RSS; the row above repeated in the same jobs 89.0 ([page](benchmarks/single_events.md)) |
| Geant4, the same with the electron drop of decision 0012 and a compiler profile trained with it | 83.6 | measured, accepted under decision [0012](decisions/0012-dropped-electrons.md); bit-identical to the reference of that decision (1,024 events of run 1187), and the same build without the drop bit-identical to the row above (1,024 new events, 16 x 16 on the seeding patch and one thread). The output is not identical to stock | 43,056 events per node-hour, mean of two long runs on two nodes, 75 GiB summed RSS; the row above repeated in the same jobs 88.4 ([page](benchmarks/drop_profile.md)) |
| Geant4, the same with 2,048 events per process instead of 1,024 and the EDM4hep output written in closed chunks of 512 events (DD4hep patch `edm4hep-output-chunks`, `--events-per-file 512`), so that a killed process keeps its closed chunks | 82.4 | measured side by side; the event collections of the merged chunks are bit-identical to the official files (1,280 and 256 events; the frame parameters and run frames differ), all 10 published tables byte-identical, and the patched DD4hep with `EventsPerFile` 0 bit-identical to the official one (512 events). The figure is 83.6 less the mean saving of three nodes, 1.18 (range 0.97 to 1.50) | jobs 63058764, 63058765 and 63069037; the saving is in start-up, exit and idle time, paid once per 2,048 events ([page](benchmarks/chunked_output.md#decision)) |
| Geant4, the full stack at 16 x 8 threads with every track stopped after 25.5 ns of retarded time, for the 25 ns readout window | 141.6 | measured; in the gate of decision 0010 the truth particles fail (-0.71%) and 47 of 66 quantities stay unresolved at 0.1%; not in the total below. Accepted later in another form (row above) | 25,427 events per node-hour, long run; the same build without the limit in the same job 183.5; the window as a separate step adds 4.6 node-ms, measured with 128 events per process, so start-up weighs too much ([readout window](benchmarks/readout_window.md)) |
| Geant4, the full stack at 16 x 16 threads with the slab walk, the 25.5 ns limit and the 25 ns readout window inside the job | 113.0 | measured, two nodes; the window is bit-identical to the separate tool (256 events); timed before a check was added that costs about 0.15 more; without the rule for open hits that decision 0011 asks for, so this is not in the total below | 31,857 events per node-hour, long run, 74 GiB summed RSS; the same without the window 112.1 in the same job ([readout window](benchmarks/readout_window.md)) |
| Geant4, as shipped (earlier figure) | 552 | withdrawn | 6,517 events per node-hour in a run of 32 events per process, see issue #12 |
| Geant4, first optimisation round | 165 | withdrawn | 21,846 events per node-hour; a short run as well, and not yet shown equivalent to stock |
| Digitisation and tracking | 57.5 | measured | v23 layout, 16 runs x 16 threads on CFS; 16% of the cores busy, 7.9 node-ms of CPU; not yet in the ledger (identity check pending) ([chain](benchmarks/chain.md)) |
| Pandora particle flow | 48.9 | measured | v23 layout; 80% of it is merging the slice files; 7.4 node-ms of CPU |
| Reco tables | 38.3 | measured | v23 layout; waits on CFS; 2.1 node-ms of CPU |
| Packaging | 14.8 | measured | v23 layout; 1.3 node-ms of CPU |
| The four stages after Geant4, changed code, one chain on one node | 25.1 | measured, published files byte-identical to the reference | 9.5, 4.7, 6.0 and 4.9 node-ms; the earlier packed layouts sum to 39.0 in a job of the same day ([page](benchmarks/after_geant4.md)) |
| The four stages after Geant4, new particle writer and system allocator in tracking, cached pages dropped before each stage | 14.4 | measured; published files byte-identical to the reference in the first 16 chunks, and in all 66 chunks to the same chain without the two changes | 4.3, 4.7, 3.6 and 1.8 node-ms, mean of two jobs; 20.6 without the two changes in the same jobs; the writer is a preloaded library until the image holds it ([page](benchmarks/chain_repeat.md)) |
| The four stages after Geant4, the same with faster tables and without the cache drop | 13.5 | measured, one run on one node; all 660 published files byte-identical to the earlier chain | 4.5, 4.8, 1.9 and 2.3 node-ms; the writer is a preloaded library until the image holds it ([page](benchmarks/chain_repeat.md#faster-tables-no-cache-drop)) |
| The four stages after Geant4, the same on files with the readout window, read from the node's memory | 12.3 | measured, one run on one node; all 660 published files byte-identical to those of the unchanged stages on the same files | 4.2, 4.6, 1.7 and 1.9 node-ms; files without the window gave 12.8 in the same job; not in the total below ([page](benchmarks/after_geant4_window.md)) |
| Digitisation and tracking, Pandora, tables and packaging | 69, 47, 49 | withdrawn | the imported rows; replaced by the four measured rows |

Generation, Geant4 and the four stages after it, all measured, sum to 828 node-ms per event, 23 times the budget,
and that leaves out the HepMC splitting after generation. The stages after Geant4 are 159.5 of it as production runs
them. With the node filled and the intermediate files off CFS, outputs identical, they are 39.4 node-ms
([chain](benchmarks/chain.md), step 2), all on scratch. Tracking is 16.9 and Pandora 7.0. Tables and packaging are 7.5
and 8.0. Their CPU work is 16.3 node-ms at low packing. The earlier last line of this table ("about 330, 9 times over budget, before
generation") rested on the imported optimisation row, which failed the physics gate and was measured on a short run.
Both imported Geant4 rows are withdrawn (issue #12).

With generation packed on the node ([generation on the whole node](benchmarks/generation_packed.md)), the
measured chain is 467 node-ms per event with the stages after Geant4 as production runs them, 13 times the budget.
With those stages packed it is 347, 9.6 times the budget. The packed generation row is accepted under
decision 0007, at two standard errors. With the three exact Geant4 speedups it is 330. With Geant4 and DD4hep also
built with link-time optimisation and profile guidance it is 285, 7.9 times the budget. Geant4 output is
bit-identical to stock through all of these on the gate events. With `initial-exec` TLS, the name-order patch
and the TBB allocator on top it is 274.5, 7.6 times the budget; the output then holds the same hits as stock with
one collection in another order, which decision 0008 accepts. With the changed stages after Geant4 it is 260.2.
Geant4 on all hardware threads brings it to 239.2, 6.6 times the budget. With the slab walk of photons and neutrons, which
keeps the output bit-identical, it is 218.6, 6.1 times the budget. With the generator rebuilt with Ninja it is 199.9,
5.6 times the budget. With that generator compiled at `-O3`, which keeps its events, it is 197.3, 5.5 times the budget.
With the new particle writer and the system allocator in tracking, and the cached pages dropped before each stage after Geant4, it is 186.6, 5.2 times the budget.
With the track arrays of the truth handler, the lean step loop for e- and e+ and the zero-field driver, all bit-identical, it is 164.9,
4.6 times the budget. With each Geant4 process pinned to its own cores it is 161.2, 4.5 times the budget. Pinning is a mode of running, and the
code is the same. With the single run of the stages after Geant4 with faster tables, the sum is 160.3.
With the generator compiled with `-march=znver3` without fused multiply-add and 24 runs per node, it is 158.4, 4.4 times the budget.
With late tracks stopped and the readout window applied (decision [0011](decisions/0011-late-track-limit.md)) it is 133.7, 3.7 times the budget.
With repeated Born matrix elements copied in the generator, which keeps its events, it is 130.8, 3.6 times the budget.
With a compiler profile trained on today's options and the constant field in the solenoid, both bit-identical to a reference in the same job, it is 126.3, 3.5 times the budget.
With events handed out to the threads one at a time, also bit-identical, it is 124.6, again 3.5 times the budget.
With the electron drop of decision 0012 and a compiler profile trained with it, it is 120.6, 3.4 times the budget.
With currents reused across helicities in the real emission of the generator, which keeps its events, it is 119.5, 3.3 times the budget.
With the output of Geant4 written in closed chunks, which keeps its events, it is 118.3, again 3.3 times the budget.
With four helicities per call in the real emission of the generator, which keeps its events, it is 114.4, 3.2 times the budget.
With four helicity configurations per call in the Born matrix element of the generator, which keeps its events, it is 112.8, 3.1 times the budget.

The step to 133.7 is of another kind. Up to 158.4, the output of Geant4 holds the same hits as stock Geant4. From 133.7 on it isn't identical to stock any more: late hits and late truth particles are missing by definition, and stopped tracks change the
random numbers of later ones. The changed and unchanged stages after Geant4 write byte-identical published files from files with the window too ([page](benchmarks/after_geant4_window.md)). The files of Geant4 are 21% smaller with it.

From 2026-12-11 new productions also leave out some electrons of low energy in the absorber plates of the calorimeters (decision [0012](decisions/0012-dropped-electrons.md)). An electron below 0.3 MeV is dropped when it is made, if its range is shorter than the distance to the surface of its plate.
This changes the output too. At most 0.029% of the cells or energy of a calorimeter is missing, below the digitisation threshold, and in the full gate of 80 runs no quantity fails ([page](benchmarks/em_settings.md#result-of-the-final-gate)). 48 of 66 quantities are unresolved at 0.1%.
In one-thread processes of the earlier build it saves 3.64 ± 0.11% of the CPU time of Geant4. In the official layout, with a compiler profile trained with it, it saved 4.3 node-ms per event side by side, about 5% of the CPU time ([page](benchmarks/drop_profile.md)). The official figure includes it since then.

| Packed chain today | node-ms per event |
|---|---|
| Generation, process rebuilt with Ninja, `-O3 -march=znver3` without fused multiply-add, repeated Born matrix elements copied, currents reused across helicities in the real emission, four helicities per call there and in the Born matrix element of `P0_gg_ttxgg`, 24 runs per node | 16.9 |
| Geant4: three exact speedups, link-time optimisation, profile guidance, TLS preload, name order, TBB allocator, 16 x 16 threads, slab walk, track arrays, lean step loop, zero-field driver, constant field in the solenoid, new compiler profile, pinned processes, events handed out one at a time, limit on late tracks with the 25 ns readout window, electron drop with its own compiler profile, 2,048 events per process with the output in closed chunks of 512 events | 82.4 |
| Stages after Geant4, changed code, new particle writer, faster tables; on files without the limit and the window, from scratch | 13.5 |
| Total (sum of separate measurements) | 112.8 |

The stages after Geant4 were timed in job 62967900, as one chain on one node without dropping cached pages. The sum is 13.47 from unrounded times. Only one such run
exists, and two earlier chains differed by 0.9 from each other. The same chain with the cache drop gave 13.27 later, on another node.

On files with the readout window the stages take 12.3 ([page](benchmarks/after_geant4_window.md)). Older files without it gave 12.8 in the same job. That job read the Geant4 files from the node's memory,
with four runs per file, and it has one run per arm. About two thirds of the difference between the two is in packaging, and we don't know how much of that is variation between runs. The table keeps 13.5, which was read from scratch with a separate file for every run.

The earlier figure of 14.4 is the mean of two jobs, 62952257 and 62953715. They gave 13.95 and 14.87.
The same jobs gave 20.6 without the new writer and allocator, and the published files are byte-identical. The time between stages is
left out, the cache drop included. About 6 of the step from 25.1 comes from the writer and allocator, and the rest was already there in the reference chain of these jobs. The writer is a preloaded library until the tracking image holds it. The figure of 25.1 is from job 62938932, which didn't drop
the cached pages between stages ([repeat](benchmarks/chain_repeat.md)).

The Geant4 figure of 82.4 is 83.6 less the mean saving of the chunked output on three nodes ([chunked output](benchmarks/chunked_output.md#decision)). The 83.6 is the mean of two long runs with pinned processes, one on each node, which gave 84.1 and 83.2 ([electron drop](benchmarks/drop_profile.md)). The official setting before it gave 88.4 in the same jobs.
Side by side the step is 4.8: 4.3 from the drop and 0.45 from the new build. The step from 87.6 is smaller, 4.0, because of the difference between jobs. On one node the official setting took 1.5% more than its figure of 87.6. All arms were slower there by about the same amount, and the project lead accepted the run.

The official figure before was 87.6, from runs with 87.7 and 87.6 ([single events](benchmarks/single_events.md)). The official setting before it gave 89.0 in the same jobs.
So 1.4 of the step of 1.7 is measured side by side, and the rest is the difference between jobs.

The official figure before was 89.3, from runs with 89.6 and 89.0 ([new profile](benchmarks/retrained_profile.md)). The build and the options of the row before it gave 94.1 in the same jobs.
In the identity tests, made on the DD4hep with a seed per event, the new profile, the constant field and the single events don't change the events. The figure of the stages after Geant4 is carried forward and was not measured again. With 2,048 events per process the same build gave 87.7 with batches. That is another mode of running
and isn't in the official figure.

The official figure before that was 93.8, from runs with 94.7 and 93.0 ([timing](benchmarks/window_timing.md)). Without the limit and the window those jobs gave 118.6. The one
before was 118.5, from two other nodes ([pinning](benchmarks/thread_waits.md#long-pools)). Unpinned
pools in the jobs of that page gave 121.0 and 120.2. The earlier figure of 122.2 is from the unpinned [stacked run](benchmarks/stacked_total.md).
The run with 122.2 and the earlier ones at 16 x 16 were unpinned, so part of the step to the pinned figures is the mode of running. The
stacked run also has the build with the slab walk alone. Earlier long runs of that build gave 143.9, 140.0 and 142.7
([table](benchmarks/electron_step.md#time)). Without the walk, two gave 164.9 and 164.5. With 8 threads per process it measured 186.2 in job 62937844. In job
62928027 it measured 185.5, next to 240.3 for the combined exact build. The profile of all these earlier builds was trained on 64 golden events outside the gate events. The new one comes from 512 events
that are in no identity test and no timing of [its study](benchmarks/retrained_profile.md).

The official configuration runs with this command. `G5_G4_PREFIX` and `G5_DD4HEP_PREFIX` hold the build with the profile trained with the electron drop (`cache/builds/pgo3-935b49805457.tar` in the work area), and `G5_PLUGIN_PATH` the plugin built with it (`cache/plugin_pgo3_fbe6bd13e55b`, with its profile trained again from the fixed path as on [its page](benchmarks/plugin_retrain.md); against the earlier `cache/plugin_pgo3_7c4bf99d92c1` it ran +0.04 ± 0.53 node-ms per event at 2 SE in four pairs, with bit-identical output). The ledger figure stays as measured with the earlier plugin. `bench/jobs/retrain_node.sh` makes
both ([how](benchmarks/retrained_profile.md#rebuilding-the-profile), with the drop in `T_EXTRA` as on [its page](benchmarks/drop_profile.md)). A plugin built with that profile from another source tree than the one that trained it ran 2.5% slower with the same output (job 63066576), and GCC reported that its hottest functions, all in anonymous namespaces, had no profile. `bench/plugin/build.sh` therefore copies the plugin sources to one fixed path for every build with a profile, and stops if GCC warns that one of the hot functions it lists has no profile, or one that does not match its code. Plugins built from main are timed against the ledger only when built with the profile of [the retrain from that path](benchmarks/plugin_retrain.md). The measured runs read the golden events of `ttbar_pu0_1024.hepmc3`:

```bash
G5_PRELOAD="<Geant4 libraries of the build>:<libtbbmalloc_proxy.so.2>" stack/run_in_image.sh python3 bench/bench.py throughput \
    --input <events> --result pool.json --out-dir <node-local directory> --procs 16 --threads 16 \
    --events-per-proc 2048 --same-events --seed 3001 --pin compact --slab-walk both \
    --steering-arg=--electron-manager --steering-arg=lean --steering-arg=--zero-field --steering-arg=on \
    --steering-arg=--constant-field --steering-arg=on --steering-arg=--ui '--steering-arg=/run/eventModulo~1' \
    --late-limit 25.5 --readout-window 25 --steering-arg=--late-finish --steering-arg=hit \
    --steering-arg=--em-settings --steering-arg=deep_eb=0.3,deep_ee=0.3,deep_hb=0.3,deep_he=0.3 \
    --steering-arg=--events-per-file --steering-arg=512
```

The last line writes the output in closed chunks of 512 events. It needs the DD4hep built with the patch `edm4hep-output-chunks` in `G5_PRELOAD` and on the library path, and an input with at least 2,048 events per process. With 1,024 events per process and one file the figure is 83.6 ([page](benchmarks/chunked_output.md)). The official 82.4 is 83.6 less the measured saving of 2,048 events per process with chunks.

The line before it is the drop of decision [0012](decisions/0012-dropped-electrons.md). It is on for new productions, and the figure of 83.6 is measured with it. The rows before that one are without it. To switch it off, leave this line out.

The line before that is the limit and the window. Without both lines Geant4 keeps the hits of stock. With the earlier profile, and without these lines, the constant field and the single events, it took 118.6 node-ms per event.

`--pin compact` gives each process 8 cores with both hardware threads. The default, `--pin auto`, does the same for this layout.

Disk: 1.888 MB per event in the published tables with the limit, the window and the drop, and 1.251 MB as a lossless compact copy of them ([storage](benchmarks/storage.md)). The later lossless layouts give 1.077 MB against 1.308 for the same compact copy on files without them ([layouts](benchmarks/storage_vertex_clusters.md)); on files with them it is not measured.

The official generation builds the process `ttbar_fxfx_pr9_ninja.tgz` once per node with `bench/generation/official.plan`. Its build step recompiles the process with `-O3 -march=znver3 -ffp-contract=off`, and its plan lines `#borncache official`, `#helreuse official`, `#helvec official` and `#bornvec official` set `G5_BORN_CACHE=1`, `G5_HELREUSE=1`, `G5_HELVEC=1` and `G5_BORNVEC=1` for `gen_build_process.sh flags`. These apply `gen_born_cache.py` (the Born copies), `real/apply_helreuse.py` (helicity reuse A), `real/apply_helvec.py` (four helicities per call in the real emission) and then `born/apply_bornvec.py` (four helicity configurations per call in the Born matrix element) before the compilation. Then 24 runs of 17,500 events share the node:

```bash
G5_REPO_DIR=<checkout> G5_PDFSET_DIR=<directory with the PDF set> sbatch -A m4958 -C cpu -q regular -N 1 --exclusive \
    bench/jobs/generation_followup_job.sh official.plan <result dir>
```

Without the line `#bornvec official` the plan builds the process of screen A, 18.5 node-ms; without `#helvec official` as well, the process of helicity reuse A, 22.4 node-ms; without `#helreuse official` as well, the process before it, 23.5 node-ms. `#helvec` needs `#helreuse`, and `#bornvec` needs `#helvec`. The Born screen runs in its vector mode by default (`G5BV_MODE` unset) and writes no counters.

## The ledger convention

Decided by the lab lead on 2026-12-08, after the review of the first measured rows.

- `events_per_node_hour` is the headline. It is outer throughput on a long run: all events divided by the time
  from the first process start to the last process exit, with start-up, exit and the wait for the last worker
  included, and at least 1,024 events per worker, because production pays for all of it.
- `events_per_node_hour_in_loop` is the rate over the event loops alone. It is the figure to compare builds with,
  and it is never the headline.
- Short-run figures do not go in the headline column. A short run can have a row with the in-loop column only.
- `node_ms_per_event` is 3,600,000 divided by the headline.
- `peak_rss_gib_per_node` is the largest sum of resident memory over the workers of a node, in GiB (2^30 bytes).
  It is filled for measured rows only. Imported memory figures stay in `peak_rss_per_node_as_imported`, as the
  source study wrote them ("GB", without a statement whether binary or decimal). No conversion is applied.
- Rows imported from earlier studies keep their original figures and conventions and say `imported`.
- A `bound` row is a measurement of a deliberately changed configuration that limits what a class of changes can
  reach, for example the chain with the calorimeters killed. It follows the same timing convention as a measured
  row, is outside the physics gate by construction, and is never a result to climb on.

## How a number gets into the ledger

1. It is produced by `bench/` on a whole node, on the golden unit, from a tagged commit.
2. The physics gate passes (handbook, section "Acceptance").
3. The pull request that adds the row links the job logs and the validation report.

The ledger never loses rows. A result that is later withdrawn gets a `withdrawn` row with the reason.
