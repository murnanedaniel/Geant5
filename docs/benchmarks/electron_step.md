# A lean step loop for electrons and positrons

e- and e+ make 62% of the Geant4 steps of the production stack ([next targets](next_targets.md)). The option `--electron-manager lean`
gives them a tracking manager of their own (`G5ElectronManagerPhysics` in `bench/plugin`). It calls the same Geant4 processes in the
same order, with the same random numbers, and leaves out the calls whose result is known beforehand. The output is bit-identical.

In the official configuration, which has the slab walk but no time limit and no null field, it saves 2.8 ± 0.6% of the Geant4 node time.
This is stage one of X25 in the [idea register](../ideas.md). Result files are in `results/electron-step-2026-12-09/`.

## What is left out

Geant4 asks every process of a particle for a step length at every step. The lean loop leaves out 62% of these calls for e- and e+.
We read the code of Geant4 11.3.2 for each of them:

| Left out | Condition | Why the result is the same |
|---|---|---|
| Discrete step length of multiple scattering | always | it returns the largest number and changes nothing |
| Discrete step length of Transportation | always | the same. Transportation still acts after every step |
| `StepLimiter`, `UserSpecialCut` | the volume has no user limits | both read only these limits and return the largest number without them |
| `CoulombScat` (single scattering) | below the energy at which its models start, 100 MeV | it checks the energy at every call, returns the largest number and clears its counter, without a random number |
| `electronNuclear`, `positronNuclear` | the track started below 100 MeV, or the process itself has returned the largest number below 100 MeV | see below |
| Second update of the track at the end of the step | always | nothing changes between the two updates |
| Verbose output, regional stepping actions | always | not used here. The run stops if a region has a stepping action |

A process that is left out stays out until the end of the track, because the energy of an e- or e+ does not rise along it. The
run stops with an error if it does. The counters of all processes are cleared at the start of the next track. Steps of particles
at rest use the code of Geant4.

The loop checks its assumptions at the start of the run: the order of the processes, that Transportation is the last to limit the step and
the first to act, that no discrete process is forced, and that the nuclear cross section is zero below 100 MeV in every material.

### The nuclear process

The first version left `electronNuclear` and `positronNuclear` out at every step below 100 MeV, because their cross section is zero there.
That was wrong. For charged particles `G4HadronicProcess` computes the cross section again only after the energy has dropped
by a factor 0.8 or the material has changed. A track that comes from above 100 MeV can therefore keep a positive cross section
down to about 80 MeV, and Geant4 lets it interact.

Every step of 16 events agreed with that version. In whole events it changed 4 of 256 (job 62945159). In both groups of events
that failed with one thread, `positronNuclear` proposed the length of the first step that differed (job 62945739). Now the
process is asked until it has returned the largest number itself.

## Identity

A step is compared in its track, length, safety, number, next volume and a hash of the state after it (position, energies, times,
secondaries and the random engine). Whole events are compared in all collections, bit for bit (`bench/gate/bitwise.py`).

| Test of the corrected version | Options on both sides | Sample | Differences | Job |
|---|---|---|---|---|
| Every e- and e+ step, one thread | limit, walk and null field | 16 events, 40,525,050 steps | 0 | 62945739 |
| Every e- and e+ step, one thread | none | 16 events, 45,234,239 steps | 0 | 62945739 |
| Every e- and e+ step of the two groups that had failed | limit, walk and null field | 8 events, 32,841,210 steps | 0 | 62945739 |
| Whole events, one thread | limit, walk and null field | 256 events | 0 | 62945739 |
| Whole events, 16 x 16 | limit, walk and null field | 256 events | 0 | 62945739 |
| Whole events, 16 x 16 | limit, walk and null field | 4,096 events | 0 | 62946113, 62947052 |
| Whole events, 16 x 16 | walk (official) | 4,096 events | 0 | 62947131 |
| Every step and the whole event, every 20th secondary suspended once | none | 1 event, 26,401 suspended tracks | 0 | login node |

The 4,096 events are not among the golden events. Each of the two rows excludes a rate of differing events above 0.073% at 95%.
They use the same generated events. The official row matters most: without the null field, e- and e+ in the calorimeters go through the
field propagator.

The first comparison on 4,096 events was not valid: we had set the lean run with the null field against a run without it, and
the null field is not bit-identical. Since then `bench/gate/same_options.py` reads the options of both runs from the lines that their
workers print. The job scripts do not compare two runs that differ in anything but the tested option.

## Time

Four pools with and four without the lean loop, one after the other on one node, 1,024 events per pool at 16 x 16, start-up
left out:

| Options on both sides | Node-ms per event, without | With | Change of node time | Change of CPU time | Job |
|---|---|---|---|---|---|
| walk (official) | 148.74 | 144.62 | -2.8 ± 0.6% | -2.1 ± 0.4% | 62947132 |
| limit, walk and null field | 97.73 | 95.03 | -2.8 ± 0.1% | -2.7 ± 0.2% | 62946111 |

The errors are the standard errors of the two means.

LONGRUN

## Where e- and e+ spend the time now

The profile of the next-targets page was made with the null field. We repeated it in the official configuration with the lean
loop (job 62947216). In 129 threads the samples lost their outer frames, and we do not know why. The shares come from the 144 threads without this
fault. The innermost function is known in both groups, and its shares agree within 0.25 points for every function.

| Group | % of the event loop |
|---|---|
| Field propagator in the calorimeters and the muon system, all charged particles | 12.0 |
| of which field value | 3.2 |
| of which Runge-Kutta stepper | 3.3 |
| of which chord finder and driver | 2.1 |
| of which the propagator itself, intersection locator and navigation | 3.4 |
| Navigation of e- and e+ in the ECals, all parts | 3.2 |

The magnetic field is exactly zero in these volumes, and the propagator integrates all the same. This is the target of the
next stage, in the idea register as X34.
