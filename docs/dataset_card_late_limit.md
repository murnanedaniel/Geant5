# Dataset card text for productions with the late-track limit

This is the required text for the card of every production that runs Geant4 under decision [0011](decisions/0011-late-track-limit.md). A production without it
on its card isn't covered by that decision. The text starts below the line. It has two versions of the paragraph on the digitisation, and the production
keeps the one that applies to its digitiser.

***

This dataset differs from Release 1 in its definition. It has a readout window, and Geant4 stopped late tracks. Unless said otherwise, times below
are retarded times t - r/c. Here t is the global time of the simulation, r the distance from the detector origin and c the speed of light.

## Which particles Geant4 followed

A particle born later than 25.5 ns, at its own place and time, wasn't followed. A particle that passed 25.5 ns was followed to the end of that step and then
stopped. If it still had open tracker or muon hits from before, or from that step, it was followed until all of them were closed. A new hit past 25.5 ns didn't extend this. The energy that a stopped particle
still had isn't deposited.

## Hits

A tracker hit, a muon hit or a calorimeter contribution is kept when its stored time, minus the distance to its stored position divided by c, is at most 25 ns. For a contribution the position is the centre of the cell.

A tracker or muon hit is merged from the steps of one particle above 1 keV. Its time is the mean over the steps, weighted with the energy, and its position is half way
between the first and the last point. If the particle leaves the sensor in a step below 1 keV, the hit stays open. It goes on if the particle comes back and no other hit of the same detector was started in between. Parts of a kept hit can therefore lie past the window.
The rule on open hits is there to keep such hits whole. We tested it on 1,024 fixed events of a simulation without the limit. No tracker or muon hit inside the window was changed, added or lost. Energy,
stored time, position and path length agreed at the precision of the file. The reconstructed tables hold no muon hits.

## Truth particles

All generator particles born at 25 ns or earlier are kept. A particle made in the simulation is kept when it was born at 25 ns or earlier and DD4hep recorded it. DD4hep
records it for its energy or for a hit it made, and the hit can be late if it belongs to a track that was completing an earlier one.

Compared with a simulation without the limit, some particles are missing, because the only hit they would be recorded for is one that the stop prevents. An earlier test of 80 runs, with the limit but without the rule on open hits, had about 49 of them per event.
Another 306 per event were born past the window. To make a sample without the limit comparable, first remove the particles born past 25 ns. Generator particles that are left stay. Of the recorded particles made in the simulation, keep one only in these cases:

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

Version A, with `SimpleTimingCutAllContributions` on. The digitisation has its own window, from -1 to 10 ns. It uses the global time of a contribution minus a correction for the flight time, r/(300 mm/ns) - 0.1 ns.
It adds the energy of every contribution with a corrected time inside this window, and the earliest of them gives the time of the hit. A cell without such a contribution gives no hit. A hit also has to pass
the energy threshold. Digitised energies therefore differ from the sums of the simulated cells. They can also differ from Release 1, which was made before this property existed.

Version B, with it off. The digitisation has its own window, from -1 to 10 ns. It uses the global time of a contribution minus a correction for the flight time, r/(300 mm/ns) - 0.1 ns. It starts with the time and the energy of the first stored
contribution, whatever its time is. It adds the energy of each other contribution with a corrected time inside this window, and the earliest time counts. The hit is kept if this corrected time is inside the window and the energy passes the
threshold. The energy of a hit can therefore hold one late deposit. Digitised energies differ from the sums of the simulated cells, and both can differ from Release 1.

## Validation

The limit was compared with stock Geant4 in 80 runs with 102,400 pairs of events, at a threshold of 0.1% for each quantity.

| Pass | Fail | Unresolved |
|---|---|---|
| 19 | 0 | 47 |

Unresolved means that the interval of the quantity doesn't decide the criterion. This comparison removed the particles recorded for a late hit from both samples. It was made before the rule that completes open hits was added. The
unresolved quantities were accepted because nothing that happens to a particle past the limit can cause something inside the window, and because the one known exception, the hits merged across the limit, passed its own test.

The dataset isn't suited to studies of late neutrons or of delayed signals.
