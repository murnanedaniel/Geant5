# Field integration in the constant field of the solenoid

Candidate 1 of the [ranking](what_is_left.md), X35 in the [idea register](../ideas.md). Inside the solenoid the field is one constant vector, and Geant4
asks DD4hep for it at every evaluation point of the integration, 11 per trial step. The option `--constant-field on` uses the known vector instead. It is off by default in the steering script and on in the official configuration.

The output is bit-identical in all tests. The option saves 1.2% of the event-loop CPU time on average over two nodes, so the criterion of 1% is met, but narrowly. One node has 1.5% and the other 0.9%.

## Is the field one constant value?

The compact file of the ODD defines one field, a solenoid. `SolenoidField::fieldComponents` of DD4hep adds its inner value for r < inner radius and zmin < z < zmax. All three comparisons
are strict. At the inner radius itself, and outside up to the outer radius, it adds the outer value. No other field is in the overlay.

- The shortcut uses the known vector only for points at least 0.001 mm inside all three limits. The rounding of the conversion from mm to cm is about 1e-12 mm.
- It tests every evaluation point by itself. A point outside is given to the field object of Geant4, so a step may cross the edge.
- At the start of the run the field object has to give the same three numbers, bit for bit, at 1,226,100 points. The grid includes the cylinder wall, both end planes and the axis.
- The run stops if the field is anything but one solenoid, as for the [zero-field shortcut](zero_field_steps.md).

## What is computed

All operations of the stock code on position and momentum, in the same order, with the loops that repeat a trial step for the chord or for the accuracy. The step sizes, the errors and the state of
the track come from the functions of Geant4. Cases that end with a warning in the stock code are left to it.

The first version left every call with a second trial to the stock driver. In the check of 1,024 events this was 50% of the calls, because the first trial often fails the accuracy test. Their first trial
was wasted, so the loops were added before any timing. All criteria apply to this second version.

What the shortened calls do not keep are the counters of the stock driver, which only serve its printout, and the last points inside the stock stepper. Geant4 reads those points only right after a step of the stock
stepper. The start-up test leaves the charge and momentum of its last made-up track in the equation of motion, and `G4Transportation` sets them again before each step in the field.

At the start, 40,000 made-up calls are compared with the stock driver, a third of them within 10 mm of the edge. The run stops if one bit differs.

## Criteria, written before the first run

| Test | Passes if |
|---|---|
| check mode on 1,024 golden events: the stock driver answers, the shortened code is compared | no call differs |
| share of calls that start in the region and are shortened | reported, no criterion |
| a build with the field value wrong by one unit in the last place | the run stops at its start |
| another field, stepper or driver | the run stops with its message |
| whole events with and without the option: 256 golden events and 4,096 new events at 16 x 16 | 0 events differ |
| CPU time of the event loop, pools in the order off, on, on, off and again | saving of at least 1%. Below that the option is not worth a switch |

One differing call or event stops the change until it is understood.

## Results

| Test | Job | Result |
|---|---|---|
| check mode, 1,024 golden events | 62961341 | 364 million calls start in the region, all shortened, none differs. In 165 million of them the chord was accepted and the error was too large, so they went on to the loop for the accuracy |
| field value wrong by one unit in the last place | 62961341 | stopped at the start, 12,368 of 40,000 made-up calls differ |
| other field, stepper or driver | 62961341 | all 6 cases as expected |
| 256 golden events | 62961341 | 0 differ |
| 4,096 new events | 62961364 | 0 differ |

The first attempt at the test with the wrong value (job 62960863) failed because that build did not link. It was repeated in job 62961341.

The time is from job 62961364, with 1,024 golden events per pool. Both sides have the slab walk, the lean e-/e+ step and the zero-field shortcut, without the limit and the window:

| Node | CPU s per event, off | on | Saving, CPU time | Saving, node time |
|---|---|---|---|---|
| nid005974 | 27.06, 27.13, 27.09, 27.13 | 26.76, 26.68, 26.70, 26.63 | 1.50% | 1.2% |
| nid006054 | 27.12, 27.16, 27.20, 27.18 | 26.94, 26.89, 26.94, 26.96 | 0.87% | 0.7% |
| both | | | 1.18% | 1.0 ± 0.5% |

From the eight pairs the error of the mean CPU saving is 0.15 points. The two nodes differ by more than this, so the error is larger than that. Two nodes are too few to say how large. A single node could have given the other answer to
the 1% question. The node time is too noisy to decide.
The timing uses the official build, which has no [seed per event](reproducibility.md) in threaded runs. So the pools have the same input events but other random numbers, and this is part of the spread. The
identity tests use the build with the seed per event.

The [ranking](what_is_left.md) gave 3.3% as the upper bound and 1.5% to 2% as the estimate, so the estimate was too high. The stepper does the same operations as before, and only the question for the field and the
calls around it are gone. Two [long pools](retrained_profile.md) have since measured 1.3% of the node time, and the option is part of the official figure.
