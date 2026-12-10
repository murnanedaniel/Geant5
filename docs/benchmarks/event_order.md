# Event order before digitisation

With the events sorted by number before digitisation, two attempts at the same runs give the same reconstruction in
all 7,680 events. Without the sort, 6,323 of them differ. The sort is an option of the window program. It is
recommended for production and is not switched on.

## Why two attempts differ

A patch to DDG4, described on the [reproducibility page](reproducibility.md), gives every Geant4 event the same content in every attempt, whatever the number
of threads. The stages after Geant4 did not have this property, because one of them takes its random numbers from the
position of the event in the file.

| Step | What sets the number or the seed | Code |
|---|---|---|
| event number in Geant4 | position in the generator file | DDG4 `Geant4InputAction.cpp:244`, stored by `Geant4Output2EDM4hep.cpp:507` |
| order of the events in the Geant4 file | the order in which the threads finish | stored run 1024 starts with events 3, 1, 5, 7, 8, 4 |
| ACTS digitisation | run seed, algorithm, and **position in the input file** | `Sequencer.cpp:489` and `:501`, `PodioReader.cpp:67`, `RandomNumbers.cpp:24`, `DigitizationAlgorithm.cpp:162` |
| calorimeter digitisation | stored event number, run number, algorithm name | `DDCaloDigi.cc:253` and `:264` |

The ACTS lines are those of commit `5c4c1b5`. The tracking image was built from that commit with local changes, which
we have not compared with these files. `DDCaloDigi.cc` is that of the Pandora
image `20261127`. CLHEP can carry one Gaussian number from an event to the next. The production Pandora stage clears it
for every event (`K4ODD_RESET_RANDGAUSS_PER_EVENT`), so the order of the events in its input has no effect.

## The option

| Where | How |
|---|---|
| with the readout window, in the same pass | `readout_window <in> <out> --window 25 --event-order` |
| without a cut | `readout_window <in> <out> --no-window --event-order` |
| chain after Geant4 | `G5_EVENT_ORDER=1` for `bench/gate/reference_chain.sh`, with or without `G5_WINDOW` |

The program reads the event numbers first, then copies the events in the order 0 to N - 1. It stops if a number is
missing. If an event is stored twice, as one-thread runs do, it keeps the first copy. Nothing inside an event changes:
no hit, no cell, no order inside a collection.

After the sort, `event_id` in the parquet tables is the position of the event in the generator file.

## Evidence

Runs 1024 to 1034 of the gate, 1,280 events each, with the candidate of the null-field gate. Both attempts ran Geant4
again, on different nodes.

| Check | Job | Result |
|---|---|---|
| two attempts, sorted: content of the 60 parquet tables | 62948919, 62948920 | identical in 7,680 events |
| the same, event collections of the ROOT files | the same | identical, except the time stamp in the event header |
| the same, run and configuration metadata | the same | different |
| two attempts without the sort: summaries per event | 62945134 (task 2), 62946672 | 6,323 of 7,680 events differ, exactly those at another position in the file |
| a file of 1,280 events before and after the sort | 62948921 | every event bit-identical |
| sort and window in one pass, against one after the other | 62948921 | every event bit-identical |

The two attempts used the sort as a separate pass in front of the window program of the running gate. The last row
connects that to the single pass.

## Cost

We timed the window program on one stock Geant4 file of 1,280 events, read from and written to `/tmp` (job 62951519). It is one process
on a shared node, three rounds with the order of the modes rotated. The file has no time limit, so it holds more late hits than a production file.

| Mode | CPU-s per event | Wall-s per event |
|---|---|---|
| window | 0.252 | 0.253 |
| window with `--event-order` | 0.273 | 0.273 |
| `--event-order` alone, as a separate pass | 0.169 | 0.169 |

Inside the window pass the sort adds 0.021 CPU-s per event, which is 8% of that pass. The three rounds give 0.015, 0.024 and 0.024.
As a separate pass it costs eight times as much, because the file is read and written once more.

With 128 processes on a node this would be about:

| Estimate from the CPU time | node-ms per event |
|---|---|
| sort inside the window pass | 0.16 |
| sort as a separate pass | 1.3 |

We did not time a full node.

`G5_EVENT_ORDER=1` for `bench/gate/reference_chain.sh` uses the single pass. It is recommended for production and is not switched on.

## What it does not do

- It does not help the gate of a change that alters the simulated events. We checked the null field
  against stock on these runs. The same 22 mean quantities would resolve to 0.1% at full size, with the sort and
  without it.
- It is not part of `--readout-window`, the window [inside the Geant4 job](readout_window.md#the-window-inside-the-geant4-job).
  With that option the separate pass is gone, and the sort needs a pass of its own.
- It changes the digitisation random numbers of a run, once. Tables made with the sort differ from tables of the same
  Geant4 file made without it.
- Both samples of a gate need the same setting.

## Files

`bench/window/readout_window.cpp`, with three tests in `bench/window/test_readout_window.py`;
`bench/gate/reference_chain.sh`; results and job scripts in `results/event-order-2026-12-10/`.
