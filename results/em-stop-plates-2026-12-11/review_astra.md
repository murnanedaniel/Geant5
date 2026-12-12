**Verdict: the steering fix is correct. I would request changes to the regression check before merging.** The before/after measurements support the fix, and the affected-runs statement is reasonably scoped.

I reviewed [PR 128 at `f0aa4cb`](https://github.com/murnanedaniel/Geant5/pull/128), including the six result files omitted from the supplied diff.

## 1. `calo_regions()` is correct

[`ddsim_golden.py:386–412`](https://github.com/murnanedaniel/Geant5/blob/f0aa4cbcb27d8dc57473ea29f50db52d3529bae1/stack/ddsim_golden.py#L386-L412) installs `G5EmSettingsPhysics` exactly when `a.em_settings` is truthy and different from `"print"`.

[`Geant5EmSettings.cpp:254–259`](https://github.com/murnanedaniel/Geant5/blob/f0aa4cbcb27d8dc57473ea29f50db52d3529bae1/bench/plugin/src/Geant5EmSettings.cpp#L254-L259) calls `regions()` unconditionally through `std::call_once`, before the `mscType` early return. Lines 176–219 create both regions and move the plates.

| `--em-settings` | Regions expected |
|---|---:|
| Absent or empty string | 4 |
| `print` | 4 |
| `apply=0` | 6 |
| `cut=0.7`, `msc_type=-1`, `emin=0` | 6 |
| Valid `born_*` or `deep_*` settings | 6 |

I found no accepted value for which the new condition is wrong. An explicitly empty string is treated as absent by both paths. The PR description could say “every nonempty accepted value except `print`” for precision.

Lines 506–509 correctly give both bank actions the same list and leave `--em-stop all` unchanged.

## 2. Missing region names are silently ignored

[`Geant5EmBank.cpp:98–111`](https://github.com/murnanedaniel/Geant5/blob/f0aa4cbcb27d8dc57473ea29f50db52d3529bae1/bench/plugin/src/Geant5EmBank.cpp#L98-L111) compares the current volume's region name against strings. There is no lookup or validation of configured names.

- Adding a nonexistent name to the four correct names leaves transport unchanged.
- Misspelling a required name silently leaves that region uncovered.
- Lines 159–160 report the configured vector size, including nonexistent and duplicate names.

Consequently, `regions=6` does **not** establish that six distinct regions are covered. I would validate configured names against `G4RegionStore` after geometry and physics initialization, or at least log the resolved names.

## 3. The regression check has false-pass paths

### Medium — Disabled profiling passes

[`em_stop_plates.py:21–24,38–51`](https://github.com/murnanedaniel/Geant5/blob/f0aa4cbcb27d8dc57473ea29f50db52d3529bae1/bench/gate/em_stop_plates.py#L21-L51)

The profiler [always emits the step-cell table](https://github.com/murnanedaniel/Geant5/blob/f0aa4cbcb27d8dc57473ea29f50db52d3529bae1/bench/plugin/src/Geant5BenchPlugin.cpp#L333-L344), even when profiling is disabled.

There is a [real committed example](https://github.com/murnanedaniel/Geant5/blob/62760220569db24449dbac551e0cfe4f5ba84c19/results/gpu-two-pass-2026-12-09/two_62937216/k32_4x2/p0.json#L1-L28) with eight events, `step_profile: false` and `step_cells: []`. The new checker would return success on that JSON without `--log`.

Require:

- `step_profile is True`.
- A positive event count and nonempty step cells.
- Evidence of calorimeter activity from other particles for the golden ttbar fixture.

Add negative tests for disabled profiling, empty profiles and unrecognized geometry.

### Medium — The log check can certify the wrong configuration

Lines 43–49 have several weaknesses.

| Input | Current result |
|---|---|
| No `--log` | Skips configuration check |
| Both plate announcements missing, bank reports 4 | Pass |
| Only one plate announcement, bank reports 6 | Pass |
| Six configured names including a duplicate or typo | Pass if no matching leaked steps were observed |
| Multiple bank summaries | Checks only the first |
| Nonzero `found_inside` | Ignored by the log check |

For this regression, require a log and an independently specified expected configuration. Require both exact absorber names, their expected materials and positive plate counts when testing the split. Check every applicable bank summary and require `found_inside=0`.

A missing announcement should fail a test that explicitly requested the split.

### Region and particle parsing works for the current geometry

[`Geant5BenchPlugin.cpp:222–233,250–274`](https://github.com/murnanedaniel/Geant5/blob/f0aa4cbcb27d8dc57473ea29f50db52d3529bae1/bench/plugin/src/Geant5BenchPlugin.cpp#L222-L274) records particle names and the pre-step volume as `world daughter|material|sensitivity`. These are physical-volume labels, distinct from Geant4 region names.

I checked the matching logic against [committed step data](https://github.com/murnanedaniel/Geant5/blob/62760220569db24449dbac551e0cfe4f5ba84c19/results/what-is-left-2026-12-10/62959784/steps.csv). It recognizes all four absorber classes, including the decorated endcap names, and all three particles (`e-`, `e+`, `gamma`).

The material is only used for reporting. That is appropriate because the invariant covers every calorimeter material. The weakness is that a change in volume naming can silently exclude all relevant rows. Add fixtures using actual profiler strings and assertions that the expected geometry was recognized.

### Zero steps does not establish complete banking

`ddsim_golden.py:411–412,508–509` registers the settings stacking action before the bank action. `Geant5EmSettings.cpp:314–325` can kill secondary electrons under the `deep_*` or birth thresholds. [DD4hep stops classification at the first explicit decision](https://dd4hep.web.cern.ch/dd4hep/reference/Geant4StackingAction_8cpp_source.html#l00162).

Those electrons can have zero steps and no bank record. This may be intended, but the test cannot establish that all EM particles reach the GPU.

I would add an `apply=0` integration run to isolate the region change without electron dropping, and retain the `deep_*` run as a separate interaction test.

## 4. Before/after evidence and affected runs

The [before](https://github.com/murnanedaniel/Geant5/blob/f0aa4cbcb27d8dc57473ea29f50db52d3529bae1/results/em-stop-plates-2026-12-11/check_tt_before.txt) and [after](https://github.com/murnanedaniel/Geant5/blob/f0aa4cbcb27d8dc57473ea29f50db52d3529bae1/results/em-stop-plates-2026-12-11/check_tt_after.txt) summaries support the reported numbers.

- Tungsten: 98,862 + 65,315 = **164,177**.
- Steel: 52,481 + 137,159 = **189,640**.
- Both bank count pairs agree with the PR.
- Both report zero `found_inside` and `no_owner`.

This is convincing evidence of the specific regression on those events. It does not establish bank completeness, physics equivalence or every settings combination. The committed directory contains scripts and summaries, without the underlying profiles or full logs. I would retain enough metadata to verify profiling, event completion, loaded libraries and plate creation independently.

**The affected-runs conclusion is appropriately qualified.** I checked the nine committed `calo` throughput JSONs across floor, closure, closure256 and t16, plus `gate_first.sh`. Their steering arguments contain no `--em-settings`. The two floor `all` runs are outside the affected mode anyway.

Keep the wording “within the files listed above.” Complete the CFS sweep and report its exclusions. Searches for literal flags cannot rule out dynamically constructed arguments, inherited configuration or missing run records.

I would also qualify “those leaving a plate were banked as entered.” `Geant5EmBank.cpp:196–202` requires a live track whose post-step volume is covered. Only exits into a listed region satisfy that condition.

## 5. Other diff findings

- **`test_calo_regions.py:8–14`** derives expected lists from the production constants. A typo in either constant passes every case. Use independently spelled expected names and check uniqueness. Put the executable test behind a `__main__` guard so importing it during test discovery does not invoke `sys.exit`.
- **`em_stop_plates.py:48–50`** counts configuration errors as volume classes. The committed before result consequently reports five classes when it found four. Separate the two counts.
- **`arm.sh` and `arm_tt.sh:6–9`** print the simulation exit status and then return the final pipeline's status. A failed or timed-out simulation can therefore appear successful. Preserve and propagate the simulation status. Both scripts also have inaccurate gun-event comments.

**Review limitation:** The local read-only sandbox failed to initialize. I inspected the pinned GitHub sources and committed results, but could not rerun Python or DDSim or independently inspect CFS and pscratch. No files were edited.
