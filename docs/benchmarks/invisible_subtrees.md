# Subtrees that leave no trace

WP9, started on 2026-12-11. Idea 7 of the moonshot list of Astra 6.3: do not simulate a particle whose whole history, with all its descendants, deposits nothing in a sensitive volume and leaves no truth record. An earlier census of electron range rejection is in [integrate_out.md](integrate_out.md#range-rejection-of-electrons-dropped); since then the [drop](../decisions/0012-dropped-electrons.md) has removed the electrons below 0.3 MeV that cannot leave their plate.

## Committed before the measurement

Written on 2026-12-11, before the census of this page ran.

Prediction:

- With an oracle that knows the future of every track, the largest subtrees without a hit or a truth record hold 15% to 30% of the time of all tracks. Most of it starts with photons and neutrons in the HCal and ECal absorbers.
- A rule that can be checked at the birth of a track without simulating it reaches less than 1% of the time of all tracks, under 0.8 node-ms per event. The rule: an electron that cannot make a secondary above the production cuts, with its range from the tables shorter than its distance to the surface of a volume without daughters and without a sensitive detector. Photons and neutrons have no such bound, since each can cross any thickness with a small chance.

Rule:

1. The oracle bound is the summed time of those subtrees as a share of the time of all tracks, applied to the event loop of the official configuration.
2. Go, which means a design for review, if the rule above, with the range or twice the range, reaches at least 1 node-ms per event. Otherwise stop, with the oracle bound and its split by particle, place and energy recorded here.

## How it is measured

`--invisible-census DIR` (`bench/plugin/src/Geant5InvisibleCensus.cpp`) runs with the official build and options. A track is visible if it deposits energy in a volume with a sensitive detector, or takes a step there with a charge. It is recorded if it is a primary, or made inside the tracking cylinder above the 0.1 GeV threshold of the truth record; outside the cylinder the record keeps a particle only if it has a hit. The time of a track runs from the end of the track before to its own end, without the time of the census. The census changes no track: the same events without it are compared bit for bit.
