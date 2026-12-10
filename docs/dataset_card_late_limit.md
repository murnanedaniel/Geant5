# Dataset card text for productions with the late-track limit

This is the required text for the card of every production that runs Geant4 under decision [0011](decisions/0011-late-track-limit.md). A production without it
on its card isn't covered by that decision. The text starts below the line. It has two versions of the paragraph on the digitisation, and the production
keeps the one that applies to its digitiser.

***

This dataset differs from Release 1 in its definition. It has a readout window, and Geant4 stopped late tracks. Unless said otherwise, times below
are retarded times t - r/c. Here t is the global time of the simulation, r the distance from the detector origin and c the speed of light.

## The readout window and how realistic it is

Tracker hits, muon hits and calorimeter contributions aren't in this dataset if their stored time, corrected for the distance from the origin, is past 25 ns. A hit that is kept can contain later deposits, and calorimeter contributions are cut one by one. Bunches at the LHC nominally cross every 25 ns, and a clocked tracker can assign a signal to one of these crossings without a
precise time for each hit. A hit in a later slot normally isn't read out with this collision. The window is an approximation of this assignment. It doesn't assume that a tracker measures the time of a hit. The simulation of the CMS Phase-2 tracker has a
similar cut by default, with upper edges at 20 ns for the inner pixels and 12.5 ns for the outer tracker (CMSSW_14_0_1).

Three things differ from a detector or need care:

- The edge is sharp. In a detector it is smeared by the shape of the pulse and by time walk, which depends on the charge. The same window for all detectors is a convention of this dataset.
- Late hits of earlier collisions aren't added. Away from the edges of a bunch train, assume that the filled crossings are statistically equivalent and that each simulated hit belongs to exactly one slot. Then as many hits arrive on average from earlier crossings as this crossing loses to later ones.
  An overlay of collisions from the same crossing alone leaves this incoming part out.
  In ttbar events without the limit, 10.9% of the simulated tracker hits and 4.8% of the muon hits are past 25 ns. The share for minimum-bias events and the effect on digitised hits at pileup 200 haven't been measured.
- Use the same window for all samples that are used or trained on together, pileup from the same crossing included. Otherwise the samples can be told apart by their late hits in a training.

For pileup from earlier crossings, this dataset can't supply the missing late hits. They have to come from events made without the limit and saved before the window. Their times are shifted to the collision that is read out, and the window is
applied after that, with a lower edge as well.

The window tool of the Geant5 repository applies the window to single events in the EDM4hep output of Geant4. It can't be applied to published tables such as those of Release 1. The recorded particles, their ancestors and their end points can still
differ afterwards.

## Which particles Geant4 followed

A particle born later than 25.5 ns, at its own place and time, wasn't followed. After each step the simulation looked at the end
point. The particle was stopped there if this point was past 25.5 ns and all its protected hits were closed. Protected are the tracker and muon hits that began in a step from before
25.5 ns or in the step that crossed it. A new hit past 25.5 ns isn't protected. The energy that a stopped particle
still had isn't deposited.

## Hits

A tracker hit, a muon hit or a calorimeter contribution is kept when its stored time, minus the distance to its stored position divided by c, is at most 25 ns. For a contribution the position is the centre of the cell.

A tracker or muon hit is merged from the steps of one particle above 1 keV. Its time is the mean over the steps, weighted with the energy, and its position is half way
between the first and the last point. If the particle leaves the sensor in a step below 1 keV, the hit stays open. A later step above 1 keV of the same particle in that sensor is added to it only if the simulation still holds this hit open. A hit that the particle started elsewhere in the same detector closes it. In rare cases the later step is in a copy of the sensor elsewhere in the detector, and the hit then joins deposits of two sensors. Parts of a kept hit can therefore lie past the window.
The rule on open hits is there to keep such hits whole. We tested it on 1,024 fixed events of a simulation without the limit. No tracker or muon hit inside the window was changed, added or lost. Energy,
stored time, position and path length agreed at the precision of the file. The reconstructed tables hold no muon hits.

## Truth particles

All generator particles born at 25 ns or earlier are kept. A particle made in the simulation is kept when it was born at 25 ns or earlier and DD4hep recorded it. DD4hep
records it for its energy or for a hit it made, and the hit can be late if it belongs to a track that was completing an earlier one.

Compared with a simulation without the limit, some particles are missing, because the only hit they would be recorded for is one that the stop prevents. An earlier test of 80 runs, with the limit but without the rule on open hits, had about 49 of them per event.
Another 306 per event were born past the window. To make a sample without the limit comparable, first remove the particles born past 25 ns. Generator particles that are left stay. Of the recorded particles made in the simulation, keep one only in these cases. This is the option `--keep-rule` of the window tool (`bench/window/readout_window` of the Geant5 repository):

- it made a tracker or muon hit inside the window
- it was born in the tracker volume (cylindrical radius at most 1,080 mm, |z| at most 3,030 mm), and it has a calorimeter contribution inside the window or more than 100 MeV
- it was born outside that volume, and it has a calorimeter contribution inside the window and more than 100 MeV

This is an approximation. A contribution counts for the recorded particle it is linked to, also when a secondary that wasn't recorded made it. Counts of secondary particles and
decay chains aren't complete and can't be compared directly with Release 1.

## Links

Particle ids are numbers within one event, and they differ from those of a simulation without the limit. If the particle of a hit or of a calorimeter contribution isn't in the dataset, the
link goes to its nearest recorded ancestor, counted in generations. Of several at the same distance it is the first in the record. Every hit has such an ancestor, because
the production stops with an error otherwise. A particle keeps its recorded parents. Only if it lost all of them, it is linked to the first recorded ancestor on each path upwards, so `parent_id` can skip a
generation. `parent_id` names only the first parent. The numbers of truth vertices can differ as well.

## End of a particle

For a stopped track the end point, the end momentum and the simulator status describe where it was stopped. The end
point can lie past the window, and far past it if the particle was completing a hit. No flag marks the time limit.

## Calorimeter energy

The energy of a simulated cell is the sum of its kept contributions. They are added in their stored order in double precision, and the result is rounded once to single precision. Cells without any are removed. Each kept contribution stays an
entry of its own, and two entries can name the same ancestor. The published table `calo_cells` adds up the entries of one particle in a cell.

<!-- Keep one of the next two paragraphs. Version A: SimpleTimingCutAllContributions on. Version B: off, or a digitiser without this property. -->

Version A, with `SimpleTimingCutAllContributions` on. The digitisation has its own window. A time is inside if it lies between -1 and 10 ns, without the edges. It is the global time minus a correction for the flight time, r/(300 mm/ns) - 0.1 ns.
The energies of all contributions inside are added, and the earliest of them gives the time of the hit. A cell without a contribution inside gives no hit. The hit is kept if its digitised energy is above the threshold and its final corrected time is inside the window.
Digitised energies can therefore differ from the sums of the simulated cells. They can also differ from Release 1, which was made before this property existed.

Version B, with it off. The digitisation has its own window. A time is inside if it lies between -1 and 10 ns, without the edges. It is the global time minus a correction for the flight time, r/(300 mm/ns) - 0.1 ns. The energy and the time of the first stored
contribution are always taken, whatever its time is. The energy of each other contribution inside is added. The time of the hit is the earliest among the first contribution and the added ones. The hit is kept if its digitised energy is above the threshold and its final corrected time is inside the window.
So the energy of a hit can hold one late deposit, and a first contribution that is too early can remove the hit. Digitised energies can differ from the sums of the simulated cells, and both can differ from Release 1.

## Validation

The limit was compared with stock Geant4 in 80 runs with 102,400 pairs of events, at a threshold of 0.1% for each quantity.

| Pass | Fail | Unresolved |
|---|---|---|
| 19 | 0 | 47 |

Unresolved means that the interval of the quantity doesn't decide the criterion. This comparison removed the particles recorded for a late hit from both samples. It was made before the rule that completes open hits was added. The
unresolved quantities were accepted because the retarded time doesn't decrease along the path of a particle. Two effects of the simulation aren't covered by this. The end point of a step can move back a little by multiple scattering, and 0.0004 ns was seen at the limit, which is 0.5 ns wider than the window. A late deposit can also change a hit that began earlier. These hits passed the test on fixed events described above.

The dataset isn't suited to studies of late neutrons or of delayed signals.
