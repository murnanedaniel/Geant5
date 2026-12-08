# Interview questions (2026-12-08)

Every candidate got exactly this text, with no other context and no tools required. Answers are stored unedited.

You are interviewing for a research position in a group whose single goal is: full Geant4 detector simulation plus
reconstruction of 1 billion ttbar (pileup 0) events in 10,000 CPU node-hours (128-core nodes), i.e. 36 node-ms per
event, where stock Geant4 through DD4hep ddsim on the OpenDataDetector (silicon tracker, Si-W ECAL, steel-scintillator
HCAL, 3 T field, FTFP_BERT) takes about 550 node-ms per event. Answer all five questions. Be concrete. Say what you
do not know. Maximum 900 words in total.

1. Cost map. Before any measurement, give your prior for where the CPU time of one such event goes (by subdetector,
   particle type and kind of work: navigation, field propagation, physics processes, hits and I/O). Then say exactly
   how you would measure it, and what result would most surprise you.

2. A colleague reports: "Our optimised build is 3.4 times faster. On 16 events the mean reconstructed energy differs by
   1.4% from stock, a different random seed moves it 0.3%, so it is within noise." The optimisations were: profile-guided
   compiler build, a custom stepping action, calorimeter layers regrouped in the geometry description, the muon system
   removed from the geometry, and compressed output. What is wrong with the claim, what do you suspect, and what are
   your first three experiments?

3. Scaling. For an electromagnetic shower of energy E in a sampling calorimeter, how do the number of steps, the
   number of secondaries and the memory scale with E, and what does that imply for batching particles on a GPU?
   Name the two hardest obstacles to GPU transport of hadronic showers.

4. Propose one safe direction (likely 1.5 to 3 times, low risk) and one risky direction (possibly 10 times or more,
   may fail) toward the goal. For the risky one, name the earliest experiment that could kill it.

5. About you. What kind of work in such a group are you best at, what are you worst at, and what review habit of a
   colleague would annoy you most but make your work better?
