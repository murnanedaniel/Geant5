# The stages after Geant4 with one copy of the event

We measured the four stages after Geant4 as one packed chain on one node. The stage times sum to 25.1 node-ms per
event (job 62938932).
The earlier layouts of the same stages sum to 39.0 (job 62936079). The published files are byte-identical to the
reference in all the chunks we compared.

| Stage | Earlier layout | Changed, one chain on one node | Changed, best of separate jobs |
|---|---|---|---|
| Digitisation and tracking | 16.7 | 9.5 | 7.8 |
| Pandora | 7.4 | 4.7 | 4.7 |
| Tables | 6.6 | 6.0 | 2.5 |
| Packaging | 8.4 | 4.9 | 1.9 |
| Sum | 39.0 | 25.1 | 16.9 |

All figures are outer node-ms per event (first container start to last container exit), and we summed them before
rounding. The sums leave out the pauses between stages. With those pauses the one-node chain takes 26.1.

The last column isn't a result for the chain. Its tracking, tables and packaging were measured with 64 runs on 16
distinct Geant4 files, so four runs shared the cached pages of one file. The tables and packaging also started on a
fresh node. The one-node chain has 64 distinct files, 48 of them copies. The earlier layouts were measured with shared
files too, in two separate parts of the chain. One tracking run and one tables run of that arm didn't start (the
container failed), and their events are left out.

## What changed

1. Tracking writes a small file with the tracks only. Before, it copied the full Geant4 event into its output.
2. Pandora reads the Geant4 file and takes the tracks by event number. Its output holds only the new collections.
   Two long processes per run replace eight short ones.
3. The tables read the simulated contributions from the Geant4 file, and we build the columns with array operations.
4. All ROOT reads of the tables are unbuffered. uproot opens local files with Python's buffered reader, and its buffer
   is the file system's block size, 4 MiB on scratch. This is why the tables read 55 MB per event from 14 MB of files.
   Reading the event numbers of one Geant4 file took 622 MB before the change and 0.9 MB after it.
5. Packaging reads only the row groups of its own events. The table scripts keep freed memory in the process.

The pipeline changes are on the branch `perf/after-g4-io` of ColliderML-Production. The branch is local until we agree on the repository for its pull request.

## Identity

- Tables: all columns of the 80 files of runs 0 to 15 have the hashes of the reference.
- Published files: 160 of 160 are byte-identical (SHA-256 of the whole file, and every column). The reference holds 10 more files, its last chunk of 384 events. That
  chunk has 1,000 events in the 64-run release, so we left it out of the comparison.
- Runs 16 to 63 repeat the same Geant4 events with other digitisation seeds. We didn't compare them.
- After these jobs a review found a fault in the new tables code. Cells of a detector collection that is empty in the
  first 64 events of a file got the id 0 in `calo_clusters`. The compared runs don't have this case. We fixed it and
  added a test. Run 9 is identical with the fixed code. The timings above are from before the fix.

## What isn't understood yet

In the one-node chain the tables runs paused at the same time, many of them for about two minutes. Their system time
was about 220 s per run, more than twice the user time. In packaging the processes took about 60 s inside containers
that lasted more than 190 s. Our hypothesis is
that the page cache is full: the Geant4 files alone are 414 GB on a node of 503 GiB. We haven't tested it. The test
(`bench/jobs/wp8_chain_role.sh`, node 4) writes about 230 GB, and scratch is over its quota.

## Tried without a gain

- The particle writer of idea R01 (perigees computed outside the lock), in the same job: tracking took 12.1 node-ms
  against 9.5. Its CPU time was 17.5 node-ms against 7.1. With 64 runs per node the cores are already in use.
- A profile-guided build of Pandora: the mean user time was 74.8 s against 75.9 s for the image's build. That is
  two runs each on a login node, so we can't separate it from noise.
- 65 packaging chunks at once with the first version of the code: the node ran out of memory. The current code holds
  66 chunks in 148 to 302 GiB.

We didn't rebuild ACTS.
