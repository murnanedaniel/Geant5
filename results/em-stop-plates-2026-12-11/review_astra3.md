# PR 128 re-review at [`d1ebf3c`](https://github.com/murnanedaniel/Geant5/commit/d1ebf3cbe02baeb9e49af330521a6b00d398a8fb)

All four requested fixes are addressed. I found two minor test weaknesses and a remaining limitation in geometry recognition. None warrants blocking the steering fix.

I checked the [complete comparison](https://github.com/murnanedaniel/Geant5/compare/a2fc8f4...d1ebf3c), including the three regenerated compressed profiles and the updated PR description.

## 1. The four previous findings

| Finding | Status | Evidence at `d1ebf3c` |
|---|---|---|
| Region validation repeats during transport | **Addressed** | [Geant5EmBank.cpp:90–107](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/bench/plugin/src/Geant5EmBank.cpp#L90-L107) gives each `Rule` its own atomic `checked` flag. Changing cache owner only resets the cached pointers. [Lines 119–132](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/bench/plugin/src/Geant5EmBank.cpp#L119-L132) publish successful validation with a release store. Concurrent first callers can repeat validation, as documented, but alternating actions no longer causes repeated validation. |
| Contradictory bank summaries and conflicting announcements | **Addressed** | [em_stop_plates.py:74–94](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/bench/gate/em_stop_plates.py#L74-L94) detects conflicting materials and checks every matched summary against `len(want)` and zero `found_inside`. [Tests:58–61](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/bench/gate/test_calo_regions.py#L58-L61) cover both summary contradictions and conflicting materials, with one test weakness below. |
| Partial geometry changes hide leaked steps | **Addressed** | [Checker:28–40](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/bench/gate/em_stop_plates.py#L28-L40) searches every path component. [Lines 52–70, 102](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/bench/gate/em_stop_plates.py#L52-L70) require other-particle activity in all four absorber classes with `--plates yes`. [Tests:20–38](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/bench/gate/test_calo_regions.py#L20-L38) and [66–75](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/bench/gate/test_calo_regions.py#L66-L75) include real labels, partial recognition failure and a deeper EM label. |
| `emin` documentation overstates birth-time dropping | **Addressed** | [Checker:18–19](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/bench/gate/em_stop_plates.py#L18-L19) and the [PR body's “Not covered” paragraph](https://github.com/murnanedaniel/Geant5/pull/128) now explicitly say `emin` with `born=1`. This agrees with [Geant5EmSettings.cpp:194, 224–227](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/bench/plugin/src/Geant5EmSettings.cpp#L194-L227). |

## 2. New findings in the diff

### Low — The conflicting-material test would pass against the old implementation

[test_calo_regions.py:60–61](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/bench/gate/test_calo_regions.py#L60-L61)

The test supplies the correct ECal announcement first and the incorrect one last.

The previous dictionary comprehension would retain the incorrect material and reject the log anyway. Consequently, reverting the new conflict detection would leave this test green.

Reverse the order or test both orders. The incorrect-first, correct-last case reproduces the original false pass.

The production fix itself is correct.

### Low — The new fixture silently replaces an explicitly empty label list

[test_calo_regions.py:25–28](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/bench/gate/test_calo_regions.py#L25-L28)

```python
labels = labels or PLATE_LABELS
```

`bench(labels=[])` unexpectedly creates all four recognized plate classes. This makes it easy to write a misleading negative test for absent calorimeter geometry.

Use `if labels is None:` instead. The current partial-recognition test is unaffected.

### Residual limitation — Recognition is checked per class, not per endcap

[em_stop_plates.py:33–40, 56–70](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/bench/gate/em_stop_plates.py#L33-L70)

The requested four-class assertion is implemented. However, each endcap class combines two distinct labels in the committed profiles.

I reproduced a narrower false pass with an in-memory mutation of the successful `apply=0` profile:

1. Change a 22-step muon cell in `HCalEndcap_endcap_1#1|Steel235` to electrons.
2. Rename that endcap component to `Other_1#1`.
3. Leave `HCalEndcap_endcap_0#0` unchanged.

The detected EM count falls from 22 to zero. The other endcap still supplies **191,493** recognized non-EM steel steps, satisfying the class assertion.

This is a pre-existing limitation beyond the specific fix requested last round. If the checker is intended to guard against arbitrary partial geometry renaming, require coverage of all six expected absorber labels for this golden fixture.

### Low — The PR description misstates the previous review

The [PR body's round-two summary](https://github.com/murnanedaniel/Geant5/pull/128) says every round-one point was addressed. The newly committed [review_astra2.md:17–21](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/results/em-stop-plates-2026-12-11/review_astra2.md#L17-L21) explicitly records three partly addressed points and one unaddressed point.

The current head substantially improves those items, but the historical summary is inaccurate.

## 3. Independent result verification

I decompressed all six profiles across the two revisions, verified their gzip checksums and compared step counts by region, particle, process and energy bin. **Every step-cell count agrees between revisions.** Aggregate step counts also agree with the event records.

| Measurement | [Before, apply=0](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/results/em-stop-plates-2026-12-11/check_before_apply0.txt#L1-L17) | [After, apply=0](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/results/em-stop-plates-2026-12-11/check_after_apply0.txt#L1-L11) | [After, deep](https://github.com/murnanedaniel/Geant5/blob/d1ebf3c/results/em-stop-plates-2026-12-11/check_after_deep.txt#L1-L11) |
|---|---:|---:|---:|
| EM steps in tungsten | 191,380 | 0 | 0 |
| EM steps in steel | 286,474 | 0 | 0 |
| Other-particle calorimeter steps | 8,537,175 | 8,596,001 | 8,596,001 |
| Banked births | 35,112 | 152,742 | 145,751 |
| Banked entries | 85,978 | 5,672 | 5,672 |
| `stopped_when_made` | 0 | 0 | 6,991 |
| Checker setup problems | 2 | 0 | 0 |

The original `!plate_0` mutation now retains all **477,854** detected EM steps. The newly retained electron-drop counter also exactly accounts for the difference in banked births, 152,742 − 145,751 = 6,991.

**Review limitation:** The local read-only sandbox again failed to initialize. I used pinned GitHub sources and independent in-memory calculations. I could not execute the Python tests, rebuild the plugin or rerun DDSim. No files were edited.

**Merge — all four requested fixes are implemented, the regenerated measurements agree, and the remaining issues are nonblocking test and documentation improvements.**
