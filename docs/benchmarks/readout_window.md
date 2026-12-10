# The 25 ns readout window

WP6. Decision [0010](../decisions/0010-readout-window.md) sets one readout window for every detector: 25 ns after
time of flight. This page states the rule item by item, describes the tool that applies it, and gives the gate and
the cost of the matching track limit in Geant4. The search that led to this limit is on the
[neutron page](neutrons.md).

## The rule

The retarded time of a point is `t - |x| / c`, with `x` from the detector origin and `t` the global time.
`bench/window/readout_window` applies the rule to the EDM4hep file of Geant4, before any other stage.

| Item | Time | Position | Kept when |
|---|---|---|---|
| tracker or muon hit | stored hit time, the energy-weighted mean of the merged steps | stored hit position, half way between the start and the end of the merged steps | retarded time at most 25 ns |
| calorimeter contribution | stored time, the end of the step | the cell, since the file stores no step position | retarded time at most 25 ns |
| calorimeter cell | | | it keeps at least one contribution; its energy is the sum of those kept |
| truth particle | birth time | birth vertex | retarded time at most 25 ns |

The calorimeter digitisation still applies its own 10 ns window to what is left.

### Particles recorded for a late hit

DD4hep writes a truth particle when it has enough energy or when it made a hit. Some particles born inside the window
are in the file only because of a hit past it. Decision 0010 removes particles born after the window, so these stay:
that is the default of the tool.

A simulation that stops late tracks never makes the late hit, and does not write such a particle. The two samples of
the gate therefore differ in their truth record by construction. `--keep-rule` removes these particles from the
reference as well. It applies the rule of DD4hep again, with the hits inside the window. It is not part of
decision 0010, and we give its gate as a separate comparison.

| Particle made in the simulation | Kept by `--keep-rule` when |
|---|---|
| any | it made a tracker or muon hit inside the window itself |
| born in the tracker volume (r at most 1,080 mm, \|z\| at most 3,030 mm) | it has a calorimeter contribution inside the window, or more than 100 MeV |
| born outside that volume | it has a calorimeter contribution inside the window and more than 100 MeV |

Generator particles born inside the window always stay. The file does not say whether a contribution is the particle's
own or comes from a secondary that was not written. The tool counts both.

### Links

- A kept particle whose parents were all removed is linked to the nearest kept ancestors.
- A kept hit or contribution of a removed particle goes to the nearest kept ancestor, counted in generations. Of
  several at the same distance it is the first in the record.
- A kept hit without a kept ancestor stops the tool with an error.
- End points, end times and status bits of the particles are copied unchanged. The end of a particle can therefore
  lie past the window.

The retarded time does not decrease from parent to child. A contribution is placed at the centre of its cell, though,
so it can lie just inside the window while its particle was born just past it. `--trace` prints these cases.
In the 160 Geant4 files of the gate there are five, one in the reference and four in the candidate. All are small
deposits in the barrel ECal, less than 0.004 ns inside the edge. Their particles are born less than 0.005 ns past it.

`bench/window/test_readout_window.py` tests each of these rules on small events.

## The limit in Geant4

`stack/ddsim_golden.py --late-limit 25.5` stops a track at the end of the step that takes it past the limit, and
drops a track born past it before its first step (`bench/plugin/src/Geant5Window.cpp`). Along the real path of a particle, and from it
to its secondaries, the retarded time does not decrease. The end point of a step in Geant4 can fall back by a very small amount ([measured below](#steps-that-return-inside-the-limit)). The energy of a stopped track is not deposited.

The limit is 0.5 ns wider than the window, because Geant4 uses the position of the step and the window uses the stored
position of the hit.

### Margin for the calorimeters

DD4hep looks up the cell at the middle of the step, and stores the time of its end. If a step starts
past the limit, every point on it has a retarded time past the limit as well. The stored value can only be lower by
the distance from that point to the centre of the cell. We checked 2,000 stored cells per calorimeter against the
geometry: each one lies on a node of the grid, in the middle of the sensitive layer.

| Calorimeter | Cell (mm) | Sensitive layer (mm) | Largest distance to the centre (mm) | In time (ns) |
|---|---|---|---|---|
| ECal | 5.1 x 5.1 | 0.5 | 3.6 | 0.012 |
| HCal | 30 x 30 | 3.0 | 21.3 | 0.071 |

The margin is seven times the larger one.

### Merged hits in the tracker and the muon system

DD4hep merges the steps of one track in one sensor to one hit. It stores the
energy-weighted mean time and the point half way between the start and the end. A hit can therefore have steps on both
sides of the limit, and the limit then changes its energy, time and position. No bound on the cell covers this, so we
measured it, as described below.

## Use

| Where | How |
|---|---|
| production chain and gate | `G5_WINDOW=25 G5_WINDOW_BIN=<program>` for `bench/gate/reference_chain.sh`: every Geant4 file passes the window before the tracking starts |
| truth rule | `G5_WINDOW_TRUTH=birth` (default) or `keep-rule` |
| event order | `G5_EVENT_ORDER=1`: the same pass also sorts the events by number ([event order](event_order.md)), off by default |
| Geant4 | `--late-limit 25.5` for `stack/ddsim_golden.py` or `bench/bench.py`; `G5_STEERING_ARGS` for the gate sample |
| build | `bench/window/build.sh <dir>` in the image |

The reference and the candidate of a gate pass the same program with the same setting.

### Merged hits: criteria fixed before the run

The external review of the limit asks for a new measurement of the merged hits. The earlier one below (`--late-observe`) doesn't follow
the hit writer in two points. DD4hep takes the start time once, from the first step, and Geant4 has already moved it to the end
of that step. And DD4hep closes a hit in the sensitive detector, which sees only steps above 1 keV.

`--hit-record` of `stack/ddsim_golden.py` follows these rules. It changes nothing and writes every tracker and muon hit twice. The
first version has all steps, and the second only those up to the step that takes the track past 25.5 ns. The second is the hit
that the limit would leave of this track. A separate run with the limit draws other random numbers, so its later tracks differ.
`bench/window/hit_record_check.py` reads the record.

We fixed these criteria on 2026-12-10, before the run:

| Question | Pass when |
|---|---|
| Does the measurement count? | with all steps, every hit has the energy, time, position and path length of the file of the same run, bit by bit. The hits inside 25 ns are those of `readout_window` |
| Tracker, 1,024 events of stock Geant4 | no hit inside the window is changed, added or lost |
| Muon system, same events | fewer than 0.1% of the hits inside the window are changed, added or lost |
| Reason | every one of these hits has steps past the limit and loses energy without them |

Hits that start past the limit are included. If the first row fails, the measurement doesn't count. If another row fails, the limit
isn't accepted. In a second run with the limit on, no recorded hit may have a step past the limit. This tests the record itself.

### Merged hits: result

Job 62957226 ran the 1,024 golden events in stock Geant4 with the record, 128 processes of one thread. The measurement counts: in every event the
recorded hits have the bits of the file, before and after the window. Two detectors share the collection of the muon endcap, and
the check takes the one order of the two in which all bits agree.

| 1,024 events of stock Geant4 | Tracker | Muon system | Criterion |
|---|---|---|---|
| hits inside the window | 3,859,245 | 2,963,149 | |
| hits with steps on both sides of the limit | 32 | 367 | |
| inside the window both ways, changed | 16 | 20 | |
| inside only when cut (added) | 5 | 7 | |
| inside only with all steps (lost) | 0 | 0 | |
| affected, share of the hits inside | 0.00054% | 0.00091% | tracker 0, muon below 0.1% |
| verdict | fail | pass | |
| largest energy change of a changed hit | 550 keV (81%) | 1,512 keV (49%) | |
| largest time change of a changed hit | 4.5 ns | 0.9 ns | |
| hits that start past the limit | 465,274 | 145,924 | |
| lowest stored time of those (ns) | 25.5002 | 25.5014 | |

The tracker fails the criterion: 21 hits inside the window are affected, about one in 50 events. All 48 affected hits have steps past the
limit and lose energy without them, so truncation explains each one. No hit is lost, and no hit that starts past the limit lies inside the window.

Of the 21 tracker hits, 19 are from electrons or positrons and 2 from neutrons. 18 are in the strip endcaps, 2 in the strip barrel and 1 in the
pixel endcap. In a typical one an electron
leaves the sensor before 25 ns, turns around in the field and comes back past the limit ([details](#finishing-a-hit-result)).
The changed hits lose 59% of their energy in the median, and their time moves by 1.5 ns.

The earlier measurement below found 5 such tracker hits and none inside the window. It closed a hit at every change of track and used another
start time, so its numbers for the tracker are replaced by these.

In a run with the limit on (128 events), no recorded hit has a step past the limit, as it has to be. In one of the 128 stock processes, 3 steps
end inside the limit although their track was past it before. [A later run](#steps-that-return-inside-the-limit) explains them.

### Finishing a hit: rules and criteria fixed before the run

With `--late-finish` a track past the limit first completes its hits. The option is off by default. There are two rules, because a
hit of DD4hep can outlast the visit to a sensor. DD4hep closes a hit only in a step above 1 keV. A track that leaves with a smaller
step and comes back to the same sensor continues the old hit.

| Rule | A track past the limit is stopped |
|---|---|
| `visit` | at the first step that leaves the sensor in which it has a step above 1 keV from before the limit |
| `hit` | when DD4hep has closed all its hits that began before the limit |

Particles born in the added steps are dropped, as before. `--hit-record-rules` records both rules in the same stock run as the limit without them.

We fixed the following on 2026-12-10, before the run. The criteria for the hits are those of the section above, and the events are the same
1,024. Each rule is judged alone.

| Question | Pass when |
|---|---|
| Does the measurement count? | as above: every hit with all steps has the bits of the file |
| Tracker | no hit inside the window is changed, added or lost |
| Muon system | fewer than 0.1% of the hits inside the window are changed, added or lost |
| Reason | every one of these hits has steps past the limit and loses energy without them |
| Does the run with the limit follow the rule? | in 1,024 events with the limit and the rule, no track makes a step after its stop by the rule, none ends alive before it, and at least one track is kept past the limit. The number of stopped tracks is the same in the action and in the record |

We also report the number of tracks that are kept, their added steps, and the steps that end inside the limit although the track was past it before. The two
neutrons among the 21 hits are traced step by step.

Result files: `results/hit-record-2026-12-10/62957226`.

### Finishing a hit: result

Job 62960231 ran the same 1,024 events in stock Geant4 with three records at once. The measurement counts for all three, and the first
one gives the same 48 affected hits as before.

| Hits inside the window, 1,024 events of stock Geant4 | Limit alone | Rule `visit` | Rule `hit` | Criterion |
|---|---|---|---|---|
| tracker, affected | 21 | 21 | 0 | 0 |
| muon system, affected | 27 | 0 | 0 | below 0.1% |
| verdict | fail | fail | pass | |

With the rule `hit`, every recorded hit inside the window keeps the bits of the stock run in energy, time, position and path length. The other fields (cell id, momentum,
flags and the link to the particle) aren't part of this comparison. The rule `visit` repairs the muon hits only.

We replayed the track of each of the 21 tracker hits and printed its steps (job 62960581, `bench/window/hit_trace.py`). All 21 have the same cause.
The track enters a sensor more than once, and it leaves the sensor in a step of less than 1 keV. DD4hep doesn't see that step and leaves the hit open. When the track comes back, its new deposits go into the old hit.
The 19 electrons and positrons turn around in the field and come back to the same sensor. They enter it up to 97 mm away from the first point.
The time in between is up to 13 ns. A track that is stopped when it leaves the sensor can't make the second part, so the rule `visit` changes nothing for them.

One of the two neutrons comes back to the same sensor. The other one makes its second deposit 0.7 m away, in a sensor of another stave. DD4hep compares the placed
volume only, and the staves share it. Stock Geant4 therefore stores one hit with deposits of two sensors, 681 ns apart.
The rule `hit` keeps these properties of stock Geant4. They belong to the hit writer and not to the limit.

The rules in a run with the limit, 1,024 events each:

| | Rule `visit` | Rule `hit` |
|---|---|---|
| tracks stopped, the same in the action and in the record | 12,512,018 | 12,495,401 |
| steps after the stop of the rule | 0 | 0 |
| tracks that end alive before it | 0 | 0 |
| tracks kept past the limit | 434 | 1,903 |
| their added steps | 4,299 | 261,579 |

The cost of the rule `hit` is small. In the stock run it adds 280,814 steps to 11.6 billion. Neutrons make 72% of them, and one is
followed to 223 microseconds. Hits and deposits of such a track past the window are removed as before. The exception is a late deposit that belongs to a hit whose stored time is inside the window, and this is
the part that the rule keeps.

#### Steps that return inside the limit

Three steps ended inside the limit although their track was past it before. All belong to one electron in an absorber plate of a calorimeter,
where nothing is recorded. It was past the limit by 0.00002 ns, crossed back once, and its next end points were up to 0.0004 ns below the limit. Geant4 computes the time from the
straight length of a step, and multiple scattering then moves the end point sideways. So the retarded time of a charged particle can fall by about
the size of this shift divided by c. The distance between the limit and the window, 0.5 ns, is a thousand times larger. The limit stops this track at its first step past it.

### Output of the production configuration

`bench/window/production_check.py` reads a Geant4 file made with the limit and the window in the job. We ran it on the 256 golden events of job 62953980.
That job had the slab walk, the lean electron step and the truth arrays with the corrected window action.

| 256 events | Result |
|---|---|
| log of every process | limit 25.5 ns, 3.06 million stopped tracks and 256,218 late births in all, window 25 ns, clean end |
| tracker hits removed by the window | 0.17%, so late tracks were stopped and not tracked last |
| 1.74 million hits and 59.3 million contributions | all inside 25 ns, each with one particle of its event |
| 1.86 million particles | all born inside 25 ns. All 2.32 million parent and daughter links name a particle of the event |
| 9.33 million cells | each has contributions, and its energy is their sum at the precision of the file |

All checks pass. On a stock file without the window the same program reports late hits, late particles and cells with another sum, so the checks can fail.

The program now also compares the collection id of each link with the table of ids in the file. All 65.7 million links of these events carry the
id of the particles. With the id of another collection put in its place, the check fails.

Job 62959729 repeated this for the same events with the rules `visit` and `hit` in the production configuration, with 16 threads per process. It used the slab
walk, the lean electron step, the zero-field shortcut, the truth arrays and the window in the job. Both pass all checks. The stops agree
with the record in all 16 processes, so the rules also work with the slab walk and the lean electron step.

### Late tracks stopped against late tracks deferred

Two modes share every random number of the early tracks. With the limit, late tracks are stopped. With
`--late-defer` they are put aside and followed after all others. We ran 16 golden events in each mode, one thread,
with the window applied to both (`bench/window/same_window.py`; job 62936092 and login node). The comparison covers
every stored field and relation of the hits, cells, contributions and particles. It leaves out the order of the items
and the event header, which holds a time stamp. A particle that a hit points to is named by its birth values, so the tool
can't tell apart two particles with the same ones.

| Inside the window, 16 events | Number with the limit | Only with the limit | Only with late tracks deferred |
|---|---|---|---|
| tracker hits, with momentum, path length, flags and particle | 51,072 | 0 | 0 |
| muon hits, same fields | 26,212 | 0 | 0 |
| calorimeter cells, with energy and position | 494,389 | 0 | 0 |
| calorimeter contributions, with their particle | 2,941,770 | 98 | 98 |
| truth particles | 85,136 | 0 | 670 |

The 670 particles, 42 per event, are the ones recorded for a late hit. The 98 contributions have the same cell, energy
and time on both sides. Their particle differs, because it is one of those 670 in the second mode and its nearest
recorded ancestor with the limit. Lists of parents and daughters differ for the same reason. With `--keep-rule` on
both sides, one particle and one contribution link are left.

The limit ends some tracks earlier by construction. End point, end momentum or simulator status differ for 237 of the
particles in both samples.

### Hits with steps on both sides of the limit

The comparison above has a blind spot. DD4hep closes a hit when the next step belongs to another track. A deferred
track therefore starts a new hit when it resumes, where stock Geant4 would have continued the old one. Both modes cut
such a hit at the same step. `--late-observe 25.5` changes nothing in stock transport and prints each hit that the
limit would cut, with its values before and after. We ran it on 1,024 events (job 62944037).

| 1,024 events of stock Geant4 | Tracker | Muon system |
|---|---|---|
| hits with steps on both sides of the limit | 5 | 373 |
| of these, inside the window with all steps and when cut | 0 | 17 |
| inside the window only when cut | 0 | 14 |
| inside the window only with all steps | 0 | 0 |

No tracker hit inside the window changes. In the muon system the limit changes 17 hits and adds 14, out of about 1.7
million. The changed hits lose 6% of their energy in the median and 35% at most. Their time moves by 0.07 ns in the
median and 1.4 ns at most. So the limit is exact inside the window for the tracker in this sample, and not for the
muon system. The chain after Geant4 makes no table of muon hits.

A hit that starts past the limit could also have a stored time inside the window, since its position is a mean. None
does: the lowest value is 25.5004 ns.

A fault in the choice of what is stopped would be the same in both modes of the first test. An earlier version of the
limit had such a fault ([neutron page](neutrons.md)). The comparison with the stock reference below covers it.

The same two modes were later compared through the whole chain on 4,352 events. Every reconstructed value of the published
tables is identical ([time limit against late tracks last](late_track_test.md)).

## Gate

### Was the limit on?

A gate compares two samples and does not say how they were made. If the option never reaches Geant4, the candidate
is the plain build and no quantity fails. `bench/window/limit_check.py` therefore runs before a verdict is read, in
the job and again in the evaluation, and without its pass there is no verdict. For every run it needs:

| Where | Candidate | Reference |
|---|---|---|
| log of Geant4 | `G5_WINDOW limit_ns=25.5` with the numbers of stopped tracks and of late births above zero | no limit, clean end |
| tracker and muon hits past 25 ns in the output of Geant4, before the window | below 1% | above 3% |
| window and truth rule in the counters of the tool | as asked for | as asked for |

The stepping action records the limit it used, so the log line does not repeat the option. The second row does not
depend on the log at all. `bench/window/test_limit_check.py` tests each way to fail, the plain build as a
candidate among them.

All 80 runs pass. The candidate logs show more than 15 million stopped tracks in every run.

| Share of tracker and muon hits past 25 ns, lowest and highest run | % |
|---|---|
| candidate | 0.17 to 0.19 |
| reference | 8.3 to 8.7 |

The first eight runs were made before the log line existed, so the evidence is 72 original logs and 8 repeats with the
line (job 62938181). Every count after the window is equal in the eight pairs, and 48 events compared bit by bit, from
two of the runs, are identical.

### Are the files complete?

`bench/gate/check_outputs.py` asks for each table by name, reads every one in full, counts the events at each stage and searches the
logs for write errors. A failed write would otherwise look like a shift in the physics. Both samples pass for
all 80 runs. A summary now carries the SHA-256 of the tables it was made from, and the check compares them, so a summary of another
production cannot pass. The summaries of this gate are older than that record. We made all 160 again from their tables, and every value is equal (job 62944992). `bench/gate/test_check_outputs.py` damages a small sample in eleven ways, and the
check fails each time.

### Result on 80 runs

The test sample has the events and seeds of the reference and runs on the full stack with the limit. Both samples
pass the window and then the chain (job 62936784, 102,400 paired events). The truth rule of decision 0010 decides the
gate. The second column removes the particles recorded for a late hit from both samples.

| Verdict at 0.1% | Decision 0010 | With `--keep-rule` |
|---|---|---|
| pass | 18 | 19 |
| fail | 1 | 0 |
| unresolved | 47 | 47 |

The number of truth particles fails under decision 0010. The limit has 0.71% fewer (standard error 0.04%).

| Truth particles per event after the window | Reference | With the limit |
|---|---|---|
| decision 0010 | 7,307 | 7,258 |
| with `--keep-rule` | 7,257 | 7,257 |

These are 49 particles per event that stock Geant4 records only for a hit past the window. The simulation with the
limit never writes them, whatever rule the window uses. Accepting the limit therefore means that they leave the
dataset as well, which decision 0010 does not say.

The other 65 verdicts are the same under both rules. We digitised 15 reference runs (19,200 events) again with the
rule of decision 0010: the particle count is the only tracking or truth quantity that changes. The gate of decision
0010 therefore takes the other quantities from the earlier job. The particles come from a new count per event in all
160 files (jobs 62944580 and 62944992).

The chain ran before we changed the rule for the nearest ancestor. The new rule gives every relinked hit the same
particle as the old one: no link changes in either sample, under either truth rule.

Most quantities do not pass either. Unresolved means that the interval of two standard errors reaches
beyond 0.1%. The sample is too small for most of them: 23 of the 66 have an interval that fits inside the threshold
at all. The stopped tracks change the random numbers of everything that follows in the event, so the two samples
fluctuate separately and the pairing does not help as much as for an exact change.

| Quantity | Shift (%) | Two standard errors (%) | Verdict |
|---|---|---|---|
| tracker simhits | +0.011 | 0.071 | pass |
| tracker measurements | +0.010 | 0.070 | pass |
| tracks | +0.006 | 0.036 | pass |
| hits on truth tracks | -0.034 | 0.033 | pass |
| truth particles, decision 0010 | -0.711 | 0.089 | fail |
| truth particles, with `--keep-rule` | -0.004 | 0.090 | pass |
| calorimeter cells | +0.013 | 0.045 | pass |
| calorimeter energy | +0.014 | 0.037 | pass |
| cluster energy | +0.006 | 0.029 | pass |
| particle-flow objects | +0.039 | 0.058 | pass |
| particle-flow energy | +0.014 | 0.112 | unresolved |
| energy of neutral hadrons | -0.057 | 0.149 | unresolved |

Hits on truth tracks have the largest shift in units of its standard error, 2.03. Among 66 quantities about three
are expected beyond two. The largest unresolved shifts are 0.20%, in the mean residuals of theta and z0, with
intervals of 0.22% and 0.30%.

A limit that stops too much shows first just below the edge of the window, so we look there as well
(`bench/window/edge_hist.py`). The events are paired by their position in the generator file. Tracker simhits per event:

| Retarded time (ns) | Reference | With the limit | Shift (%) | Standard error (%) |
|---|---|---|---|---|
| 0 to 5 | 3,058.9 | 3,059.1 | +0.01 | 0.03 |
| 5 to 10 | 318.0 | 318.1 | +0.03 | 0.08 |
| 10 to 15 | 181.8 | 181.8 | +0.01 | 0.10 |
| 15 to 20 | 120.3 | 120.4 | +0.08 | 0.11 |
| 20 to 22 | 39.4 | 39.4 | -0.03 | 0.15 |
| 22 to 23 | 18.1 | 18.0 | -0.16 | 0.20 |
| 23 to 24 | 16.4 | 16.4 | +0.01 | 0.20 |
| 24 to 24.5 | 7.66 | 7.66 | +0.11 | 0.25 |
| 24.5 to 25 | 7.35 | 7.39 | +0.50 | 0.26 |

There is no deficit below the edge. The last bin is 1.9 standard errors high.

Muon hits are not a quantity of the gate. Tracker and muon hits together, counted by the window tool on all 80 runs,
are 6,593.2 per event in the reference and 6,592.4 with the limit.

Two questions are open for the PI: whether the particles recorded for a late hit may leave the dataset, and whether 47
unresolved quantities are acceptable. The exactness tests above support the second. They hold for the tracker and the
calorimeters on 16 events, and leave a small change in the muon system.

## Time

Build: the full stack of the [build-level page](build_level.md), with and without `--late-limit 25.5`. The cost of
the stepping and stacking actions is included in every number.

| Paired one-thread screen, job 62936092 | Value |
|---|---|
| paired events | 224 |
| CPU of the event loop against the full stack, ratio of sums | 0.783 |
| mean log ratio (standard error) | -0.253 (0.005) |

Long run in the ledger layout (16 x 8 threads), one build per node, job 62936784:

| Build | Events per node-hour, outer | node-ms per event | CPU-s per event (loop) | Peak of the summed worker RSS (GiB) | Output (MB per event) |
|---|---|---|---|---|---|
| full stack | 19,620 | 183.5 | 22.20 | 65.5 | 6.33 |
| full stack with the limit | 25,427 | 141.6 | 16.95 | 59.9 | 4.98 |

| With the limit against without, same job | Change |
|---|---|
| node-ms per event | -22.8% |
| CPU per event in the loop | -23.6% |

It is one run per build on one node each, so the difference between two nodes is part of the result. The ledger
value of the full stack from job 62928027 is 185.5.

The shadow run of the [neutron page](neutrons.md) put 24.9% of the step CPU past a limit of 25 ns, on the combined
exact build and without the cost of the new actions.

As a separate step after Geant4 the window takes 4.6 node-ms per event, 3.6 of it CPU. That was measured with 128
processes on a full node ([next targets after Geant4](after_geant4_targets.md)). Each process had only 128 events, so
start-up weighs more than in production. The input files were from before the limit and hold more late hits. An earlier version of this page
estimated 1.8 from nine processes on a node.

## The window inside the Geant4 job

`--readout-window 25` of `stack/ddsim_golden.py` applies the same rule at the end of each event, in memory, before DD4hep
writes the event. No separate step is needed. The code is `bench/plugin/src/Geant5Readout.cpp`, and DD4hep itself isn't patched.
DDSim adds its output action after the actions of the steering file, so the writer only sees what is left.

### What is the same

Every time and every calorimeter energy is first rounded to the precision of the file, and then compared with 25 ns. So
all decisions are those of the tool.

| Item | Same as the tool? |
|---|---|
| tracker hit merged from several steps | yes: the merged hit is already complete at the end of the event |
| contributions on both sides of the window in one cell | yes: late ones are removed, the others keep their order, and the energy is summed again |
| hit or contribution of a removed particle | yes: it goes to the same nearest kept ancestor |
| tracker hit cut short by the 25.5 ns limit | not affected: the limit acts during tracking, before either version of the window |
| flag `producedBySecondary` of a tracker hit whose particle is removed | no: DD4hep sets it when it writes, the tool keeps the old value. Not seen at 25 ns. At 0.02 ns hits moved and their files differ, see below |
| order in the daughter list of an ancestor that receives a particle whose parents were all removed | no: sorted here, appended by the tool. This didn't happen in any test |

The log line `G5_READOUT` counts how often each exception could have occurred: the relinked tracker hits and the re-attached
particles. A hit in the window without a kept particle stops the run, as it stops the tool.

Both versions follow the rule of the section "Links" for a hit just inside the window whose particle was born just past it.
The hit stays and goes to the ancestor. Decision 0010 says that the hits of late particles leave, so it doesn't cover this
case exactly. In the gate it concerned five deposits in 160 files.

The order of the contributions matters, because the calorimeter digitiser takes the time from the first one that it stores.

### Check

On the 256 golden events we compared the events with those of the same Geant4 run followed by the tool. `bench/gate/bitwise.py`
compares the bytes of every stored field in 37 collections, links and order included. It leaves out the time stamp of the event
header and the generator parameters. All events are bit-identical (job 62950592). The ROOT
files themselves differ slightly in size.

| Full stack with the slab walk | 32 processes, one thread | 16 processes x 16 threads |
|---|---|---|
| with the 25.5 ns limit | identical | identical |
| without a limit | identical | identical |

When the tool runs again on the windowed file, nothing changes. The long runs below used an earlier version of the action. It
passed the same tests (jobs 62948802 and 62948574) and didn't check the owner of every hit yet.

At 25 ns no hit lost its particle in these events. To test that part we also used narrower windows, down to 0.02 ns, on 16
events with the image build (same job). At 0.02 ns up to 129 contributions per event move to an ancestor. All 96
comparisons are bit-identical. No tracker hit moved to another particle and no particle was re-attached, even in the narrowest
window. So those two branches are not tested here.

### With the track arrays of the truth handler

The DD4hep patch of idea X19 (`stack/patches/dd4hep/truth-handler-track-arrays.patch`) keeps a second, private copy of the
links from track to particle, and the writer reads it first. The window renumbered only the public map. On that DD4hep the
writer then asked for particles by their old numbers. No run of #79 used that DD4hep, so its tests could not show this.

| Run with the old plugin on the DD4hep with the track arrays | Result | Job |
|---|---|---|
| production options (walk, lean e-/e+ step, 25.5 ns limit, window), 256 and 1,024 events at 16 x 16 | every pool stops with a crash | 62952722 |
| limit and window alone, without the walk and the lean step, 16 x 16 | 0 of 16 workers finish | 62953980 |
| the production options of the first row without the window | 16 of 16 finish | 62953980 |
| the production options of the first row on the DD4hep without the track arrays | 16 of 16 finish | 62953980 |
| 16 single events, window alone | 0 of 16 finish; the five log ends we kept show a range error in the writer | 62953980 |

With the old plugin a wrong link can also pass without an error, by the source: a particle with the old number can still
exist. We did not see such a file, since all of these runs stopped. It stays possible for any file made with the old plugin
on that DD4hep.

The action now takes both maps out of the record, calls `clear()` of DD4hep, which empties the private copy, and puts the
renumbered maps back. For every track that owns a kept hit it then compares the answer of DD4hep with the new map and stops
the run on a difference. With a plugin without the `clear()` line 0 of 16 workers finish, and the log we kept shows the message of that comparison (job 62953980).
The comparison shows a disagreement between DD4hep and the new map. An error in the renumbering itself would pass it; the comparison with the tool below tests that. The
comparison runs in every event. There is no separate test when the library is loaded.

With the correction, on the DD4hep with the track arrays (job 62953980):

| Test | Result |
|---|---|
| the four comparisons of the table under "Check", 256 golden events | bit-identical |
| the tool once more on each windowed file | nothing changes |
| 16 single events, windows of 0.1, 0.5, 2, 8 and 25 ns | 80 of 80 bit-identical |
| 16 single events, 0.02 ns | 14 bit-identical, 2 runs (workers 1 and 15) stop: a hit without a kept particle. Nothing was compared for these two |
| 256 events at 16 x 16, 0.02 ns | 10 of 16 files bit-identical, 3 runs stop in the same way (workers 1, 2 and 15), 3 files differ (workers 0, 11 and 14) |

The three files that differ hold four events with a tracker or muon hit that moved to another particle, in `MuonEndcapHits` and
`ShortStripBarrelReadout`. A moved hit is the case in which the flag `producedBySecondary` of the table above can differ. We did not look at which
field differs, so we do not know whether it is this flag. The comparisons per worker are in `results/combination-2026-12-10/62957022`. The tool stops on the same three inputs with the same message. On the DD4hep without the track arrays the same
three files differ and the same three stop (job 62957022). So what we see at 0.02 ns is not from the correction and not from the
track arrays. In a process with several threads the stop ends in a crash
after the message. No particle was re-attached in any worker that finished, so that branch stays untested. A track with a negative identifier would stop the run; none occurred.
The time of the action and of the writer with the correction is not measured.

`bench/jobs/readout_links_node.sh` runs the narrow windows, and `G5_IN_JOB_STACK=pgo-tlsp-name-tracks` selects this DD4hep
in `bench/jobs/readout_in_job_node.sh`.

### Cost

We ran the long run of the ledger at 16 x 16 threads, with the limit and the slab walk. Both variants ran on both nodes, in opposite
order. Start-up and exit are included:

| Node-ms per event | Node 1 | Node 2 | Mean |
|---|---|---|---|
| without the window | 111.42 | 112.82 | 112.1 |
| with the window in the job | 114.46 | 111.55 | 113.0 |

The difference has opposite signs on the two nodes: 3.0 slower on the first, 1.3 faster on the second. So the two pairs don't
resolve a cost. Most of that spread is the wait for the last process. Without
start-up and this wait the means are 105.4 and 105.5. The CPU time is 0.3% lower with the window, which is also
within the spread.

The action also measures its own time. In the long runs it was 0.053 thread-seconds per event. If all 256 threads of the node are
busy, that is about 0.2 node-ms. With the owner check it takes 1.6 to 1.8 times as long on the golden events, so we expect
about 0.35 node-ms for the current version. This is an estimate from the thread time. The 4.6 of the separate step is a measured wall time that includes the
start-up of its processes and the reading and writing of the file.

| Per event, 16 x 16 threads | Without the window | With it |
|---|---|---|
| output action, thread-seconds, with the limit | 0.298 | 0.296 |
| file, MB, with the limit | 4.97 | 4.97 |
| file, MB, without a limit (256 events) | 6.19 | 4.88 |

The time of the output action includes the wait for its lock. With the limit we see no saving in it, since the limit has already
stopped the tracks that make late hits. It
removes 0.2% of the tracker hits and 0.3% of the cells. Without the limit the file is 21% smaller.

These runs also time the limit at 16 x 16 threads for the first time. With the limit and the walk together the stack takes 112.1 node-ms. The
run with the walk alone took 143.9 in an [earlier job](integrate_out.md).

## What changes in the dataset

Means per event over the 80 reference runs, before and after the window:

| Per event | Geant4 output | After the window | Change |
|---|---|---|---|
| truth particles, decision 0010 | 7,613 | 7,307 | -4.0% |
| truth particles, production with the limit | 7,613 | 7,258 | -4.7% |
| tracker and muon hits | 7,204 | 6,593 | -8.5% |
| calorimeter cells with a deposit | 58,917 | 37,217 | -36.8% |
| calorimeter contributions | 299,407 | 241,182 | -19.4% |

Of the 356 particles that leave with the limit, 306 are born past the window and 49 are recorded only for a late hit. The cells are those of
the simulation. The calorimeter digitisation ignored most of the late ones already, because of its 10 ns window.

Datasets made this way differ in definition from Release 1, and their documentation has to say so
(decision 0010).

Result files: `results/readout-window-2026-12-09/`. The counters of the window for every run are in
`gate80_birth/window_counters.json` and `gate80_keep_rule/window_counters_keep_rule.json`.
