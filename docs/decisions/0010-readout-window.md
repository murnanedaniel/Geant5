# 0010: A 25 ns readout window for every detector, and late truth leaves the dataset

Date: 2026-12-09. Decided by: Daniel Murnane (PI).

## Context

Stock Geant4 follows neutrons for 10 us, and the tracker digitisation accepts hits at any time. The calorimeter
digitisation accepts 10 ns after time of flight. Without a tracker window, any limit on late tracks fails the gate
on late hits. A shadow run on 256 events (job 62932164) marked the tracks that one limit on the retarded time
t - r/c would stop. At 25 ns, 24.9% of the step CPU lies past the limit, and no tracker hit inside the window and no
calorimeter deposit inside its 10 ns window is lost. 4.3% of truth particles are born after the limit (10,240
reference events).

## Decision

The PI was asked whether to adopt a readout window after time of flight for all detectors, at 25 ns (recommended)
or 150 ns, and whether late truth particles may leave the dataset with their hits. The answer was yes to both. We
read the first as the recommended 25 ns.

1. A hit belongs to the dataset when its retarded time is at most 25 ns. The calorimeter digitisation keeps its
   tighter 10 ns window.
2. Geant4 may stop any track whose retarded time is past 25 ns.
3. Truth particles born after the limit, and their hits, leave the dataset.

## Consequences

The gate compares a candidate with the reference after the same window is applied to both: hits past 25 ns and
particles born past it are removed on each side before any stage after Geant4 runs. A limit is accepted only if it
passes this gate at full size. Datasets made this way differ in definition from Release 1, and their documentation
must say so.

## What would change our mind

A use of the dataset that needs late hits, such as a study of slow neutrons or of delayed signals.
