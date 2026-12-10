# Field integration in the constant field of the solenoid

Candidate 1 of the [ranking](what_is_left.md), X35 in the [idea register](../ideas.md). Inside the solenoid the field is one constant vector, and Geant4
asks DD4hep for it at every evaluation point of the integration, 11 per trial step. The option `--constant-field on` uses the known vector instead. It is off by default.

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
