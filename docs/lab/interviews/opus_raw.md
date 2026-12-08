Here are my answers to the five questions, about 880 words in total. Everything below comes from memory, with no tools used, so I have flagged the numbers I would want to check.

**1. Cost map**

Prior, per ttbar event at pileup 0 (about 70 core-seconds):
- **By subdetector:** Si-W ECAL 40-50%, HCAL 30-40%, tracker 5-10%, the rest a few percent.
- **By particle:** e±/γ in electromagnetic showers take about 60-70% of steps and time. Neutrons take 10-15% (FTFP_BERT without HP keeps them cheaper). Charged hadrons and the hadronic models take 15-20%.
- **By kind of work:**
  - Navigation: 30-40%, from many thin boundaries in the sampling layers.
  - Physics: 25-35% (multiple scattering, ionisation, Bertini/FTF).
  - Field propagation: 10-20%, driven by low-energy electrons curling in the field inside the calorimeters, if the field map extends there.
  - Sensitive detectors and hits: 5-10% (DD4hep segmentation lookup).
  - I/O: 2-5%.

How I would measure it:
- Use 500-1000 events, since ttbar varies a lot from event to event. Measure initialisation separately.
- Run `perf record --call-graph` with frame pointers enabled. Group the symbols into navigator, PropagatorInField, energy loss and multiple scattering, hadronic models, sensitive detector, and edm4hep writer.
- In parallel, add a counting stepping action that records steps and wall time per (region, particle, energy bin).
- Compare the two breakdowns. Report a per-event spread, not only means.

What would surprise me most: the tracker or the hit and I/O path above 20%, or field propagation inside the calorimeters above 30%. Either would change the plan.

**2. The 3.4x claim**

What is wrong:
- 16 events is far too few for ttbar, where total energy varies by tens of percent between events.
- A single change of seed is one sample, not an estimate of noise.
- By their own numbers, 1.4% is about 5 times the 0.3% seed shift, so it is not "within noise."
- The mean reconstructed energy says nothing about resolution, tails, shower shapes, hit multiplicity or timing.
- Removing the muon system is a change of scope, not an optimisation. It should be reported separately.

What I suspect:
- **Calorimeter regrouping:** this most likely changed the sampling fraction or the effective material, through merged absorbers, changed layer order or averaged materials.
- **Custom stepping action:** probably kills tracks (low energy, late time, or neutrons), which removes deposited energy.
- **PGO build:** should not change the physics, unless the flags include `-ffast-math`.
- **Compressed output:** trades CPU for I/O and has no physics effect.

First three experiments:
1. **Ablation.** Apply each change alone. Measure the speedup and the physics on about 1000 events, using identical generator input. This shows which change gives the speed and which gives the 1.4%.
2. **Single particles.** Run e− and π± at 1, 10 and 100 GeV through the stock and regrouped geometry. Compare the sampling fraction, resolution, longitudinal and lateral profiles, and hit counts, with uncertainties. Add a material scan (X0 and λ versus η) and an overlap check.
3. **Instrument the stepping action.** Count the killed tracks and the energy carried away per event, by particle type.

**3. Scaling of an EM shower**

- **Particles and secondaries:** the number scales as about E/E_c, so linear in E.
- **Steps:** total charged track length scales as about (E/E_c)·X0, so steps also grow roughly linearly in E at fixed cuts.
- **Memory:** Geant4 tracks particles depth-first on a stack, so the peak stack grows slowly, roughly with the number of generations, which is about log E. A GPU transports particles breadth-first, so the number of live tracks at shower maximum grows linearly in E.

What this implies for batching on a GPU:
- Track pools have to be sized for shower maximum, not for the number of primaries.
- One TeV-scale shower can fill a device early and then leave it mostly idle during the low-energy tail.
- Particles from many events have to be mixed in the same batch to keep the device busy.
- Offloading only e±/γ inside the calorimeter regions fits the GPU best, which is the AdePT and Celeritas approach.

The two hardest obstacles for hadronic showers:
1. **Model complexity and branching.** Bertini, FTF strings, precompound and de-excitation are large, branchy codes with big tables and many particle species, so threads take divergent paths.
2. **Validation.** A port must reproduce Geant4 hadronic response and fluctuations, including the neutron and nuclear-fragment tails. The test-beam reference data are limited, and there is no simple definition of "correct."

**4. Directions**

The constraint first: 550 → 36 needs about 15x overall. If the calorimeters are about 85% of the time, speeding up only the calorimeters caps the gain at about 6.7x. The tracker and reconstruction must also shrink. I do not yet know the reconstruction cost, and I would measure it in week one.

**Safe direction (about 1.5-3x):** standard Geant4 options plus geometry hygiene.
- Production cuts per region.
- G4GammaGeneralProcess, plus Woodcock tracking for photons in the Si-W ECAL.
- G4TransportationWithMsc.
- No field, or a simplified field, inside the calorimeters if the reconstruction tolerates it.
- A neutron time cut.
- VecGeom navigation.

Each option would be validated with the single-particle suite from question 2.

**Risky direction (10x or more):** replace the calorimeter showers with a fast generative model, producing cell-level hits, above an energy threshold. Use full simulation only for the first interactions and for the tracker.

Earliest experiment that could kill it, doable in about a week:
- Take the cost map from question 1 and add the reconstruction cost.
- Time a minimal generative model on CPU, at the full Si-W granularity, for the number of showers in a typical ttbar event.
- Kill criterion: if the non-calorimeter part plus model inference exceeds about 4 core-seconds per event, 15x cannot be reached whatever the model's fidelity.
- If it survives the timing test, the second check is jet response and resolution against full simulation.

**5. About me**

I am an AI model, so I will answer for how I would work in the group.
- **Best at:** designing measurements and ablations, sizing statistical claims, spotting confounded comparisons such as the one in question 2, and writing the analysis and validation code quickly.
- **Worst at:** I have no hands-on intuition from years of profiling Geant4 internals. I can be confidently wrong about version-specific details, such as which flags exist in Geant4 11.3. Anything I state about a specific API needs checking.
- **The review habit that would annoy me but help most:** a colleague who refuses any speedup number until they have rerun it from scratch on their own node, and who asks "show me the full distribution with errors, not the mean." It slows me down, and it catches exactly the errors I am prone to.
