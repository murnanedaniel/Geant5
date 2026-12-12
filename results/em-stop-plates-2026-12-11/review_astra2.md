# PR 128 re-review at [`a2fc8f4`](https://github.com/murnanedaniel/Geant5/commit/a2fc8f4eaa5195dc7043fdbb5b5a2906191a2c6b)

The steering fix remains correct. Most of my earlier requests are addressed. I found a new performance regression in the bank and two remaining false-pass paths in the checker.

I checked the [full commit comparison](https://github.com/murnanedaniel/Geant5/compare/f0aa4cb...a2fc8f4), including the three compressed step profiles omitted from the supplied diff.

## 1. Earlier review points

| Review point | Status | Evidence at `a2fc8f4` |
|---|---|---|
| Correct `calo_regions()` condition | **Addressed** | [ddsim_golden.py:212–219, 386–412](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/stack/ddsim_golden.py#L212-L219) matches the physics installation condition. [Geant5EmSettings.cpp:254–259](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/plugin/src/Geant5EmSettings.cpp#L254-L259) still creates the regions before the early return. The PR wording now covers nonempty values. |
| Both bank actions receive the same regions, `all` unchanged | **Addressed** | [ddsim_golden.py:501–509](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/stack/ddsim_golden.py#L501-L509). |
| Missing or duplicate configured names | **Addressed** | [Geant5EmBank.cpp:116–129](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/plugin/src/Geant5EmBank.cpp#L116-L129) rejects duplicates and missing store entries, and prints resolved names. The invocation frequency has a separate problem below. |
| Disabled profiling, empty profiles, no events | **Addressed** | [em_stop_plates.py:41–46, 59–60](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/gate/em_stop_plates.py#L41-L60) rejects these cases and requires other-particle calorimeter activity. [Tests:50–54](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/gate/test_calo_regions.py#L50-L54) exercise them. Strictly, `n_events=-1` still passes the truthiness check. |
| Mandatory log and independently specified configuration | **Addressed** | [em_stop_plates.py:83–88](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/gate/em_stop_plates.py#L83-L88) requires both inputs and `--plates yes\|no`. |
| Both plate names, materials and positive counts | **Addressed** | [Lines 26–27, 66–72](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/gate/em_stop_plates.py#L64-L72) check the expected announcements. Conflicting repeated announcements remain an edge case. |
| Exact resolved names, every summary, zero `found_inside` | **Partly addressed** | [Lines 73–79](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/gate/em_stop_plates.py#L73-L79) compare every matched resolved list and check every matched `found_inside`. They discard the summary's region count. |
| Geometry recognition and realistic parsing fixtures | **Partly addressed** | [Lines 30–35, 48–60](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/gate/em_stop_plates.py#L30-L60) work on all three committed profiles. They require activity in only one recognized calorimeter class. |
| Negative test for unrecognized geometry | **Not addressed** | [test_calo_regions.py:20–26, 50–56](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/gate/test_calo_regions.py#L20-L56) always supplies a recognized ECal barrel row. The “only EM in calo” case tests a different condition. The PR body incorrectly claims this coverage. |
| Separate `apply=0` integration run and electron-dropping caveat | **Addressed** | [Checker:16–17](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/gate/em_stop_plates.py#L16-L17) documents the limitation. Both integration configurations are committed. |
| Retain independently verifiable run evidence | **Partly addressed** | The three profiles and [log excerpts](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/results/em-stop-plates-2026-12-11/check_after_apply0.txt#L4-L10) establish profiling, event counts and region creation. The `G5_LIBS`, `G5_DDSIM_DONE` and electron-drop reporting lines emitted by [ddsim_golden.py:565–588](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/stack/ddsim_golden.py#L565-L588) are absent. |
| Affected-runs scope and CFS exclusions | **Addressed** | [PR body](https://github.com/murnanedaniel/Geant5/pull/128), “Affected runs,” lines 22–28. It reports the bounded 15,522-file sweep, exclusions, abandoned whole-tree search and limitations of literal searches. |
| Qualify particles leaving plates | **Addressed** | PR opening paragraph now specifies exits into listed regions, consistent with [Geant5EmBank.cpp:214–218](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/plugin/src/Geant5EmBank.cpp#L214-L218). |
| Independent expected names, uniqueness and import safety | **Addressed** | [test_calo_regions.py:12–14, 31–35, 62–63](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/gate/test_calo_regions.py#L12-L35). |
| Separate configuration errors from volume counts | **Addressed** | [Checker:89–95](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/gate/em_stop_plates.py#L89-L95) and [before result:6–8](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/results/em-stop-plates-2026-12-11/check_before_apply0.txt#L6-L8) correctly report four classes and one setup problem. |
| Shell exit status and inaccurate comments | **Addressed** | [`arm_tt.sh:2–11`](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/results/em-stop-plates-2026-12-11/arm_tt.sh#L2-L11) preserves the simulation status and describes the actual events. `arm.sh` was removed. |

## 2. New problems in the diff

### Medium — Region validation repeats during transport

[Geant5EmBank.cpp:99–129](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/plugin/src/Geant5EmBank.cpp#L99-L129)

```cpp
if (owner != this) { owner = this; lastIn = lastOut = nullptr; validate(); }
```

`owner` is a function-local `static thread_local` shared by every `Rule` on that thread. The [stack action has one `Rule`](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/plugin/src/Geant5EmBank.cpp#L165-L186) and the [step action has another](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/plugin/src/Geant5EmBank.cpp#L193-L217).

Every transition between their `inside()` calls repeats the duplicate checks, region-store lookups, string construction and atomic exchange. Only printing is protected against repetition.

This contradicts the first-use comment and introduces avoidable work into a performance benchmark's transport loop. The magnitude is unmeasured.

**Fix:** Decouple validation from the last-owner cache. Validate each configured rule once after geometry initialization, using appropriate synchronization.

### Medium — A contradictory bank summary still passes

[em_stop_plates.py:66–79](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/gate/em_stop_plates.py#L66-L79)

The summary regex captures only `found_inside`.

Starting from the committed successful `apply=0` log, change `regions=6` to `regions=4` while retaining the six resolved names. The checker still accepts it. Appending a second four-region summary with `found_inside=0` also passes.

Additionally, the announcement dictionary silently overwrites earlier conflicting materials for the same region.

**Fix:** Capture and verify the count in every summary against `len(want)`. Reject conflicting announcements and add negative tests for both cases.

### Medium — Partial geometry changes can hide leaked steps

[em_stop_plates.py:30–35, 51–60](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/gate/em_stop_plates.py#L30-L60)

The old parser searched the entire world-daughter label. The new parser matches only the beginning of the final `!` component.

I reproduced the failure mode in memory using the committed before profile. Adding a trailing `!plate_0` component to the tungsten and steel volume labels changes the detected EM count from **477,854 to zero**, while 6,743,671 other-particle calorimeter steps remain recognized.

The profile portion would therefore pass despite all the original leaked steps remaining.

**Fix:** For this golden fixture, require positive other-particle activity in each of the four expected absorber classes. Include actual barrel and decorated endcap labels in the tests, together with a partially unrecognized geometry.

### Low — The electron-dropping documentation overstates `emin`

[em_stop_plates.py:16–17](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/gate/em_stop_plates.py#L16-L17) and the PR body's “Not covered” paragraph include `emin` among birth-time drops without qualification.

[`Geant5EmSettings.cpp:194, 213, 224–227`](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/bench/plugin/src/Geant5EmSettings.cpp#L194-L227) shows that `emin` without `born=1` installs a tracking limit. [ddsim_golden.py:410–412](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/stack/ddsim_golden.py#L410-L412) installs the dropping stack action only for `born` or the per-calorimeter settings.

The documentation should say `emin` **with `born=1`**.

## 3. Independent result verification

I decompressed all three committed profiles, verified their gzip checksums and independently aggregated their step cells. All three contain two event records with profiling enabled. Their aggregate step counts agree with their event records.

| Measurement | [Before, apply=0](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/results/em-stop-plates-2026-12-11/check_before_apply0.txt#L1-L15) | [After, apply=0](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/results/em-stop-plates-2026-12-11/check_after_apply0.txt#L1-L10) | [After, deep](https://github.com/murnanedaniel/Geant5/blob/a2fc8f4/results/em-stop-plates-2026-12-11/check_after_deep.txt#L1-L10) |
|---|---:|---:|---:|
| Tungsten EM steps | 191,380 | 0 | 0 |
| Steel EM steps | 286,474 | 0 | 0 |
| Other-particle calorimeter steps | 8,537,175 | 8,596,001 | 8,596,001 |
| Banked births | 35,112 | 152,742 | 145,751 |
| Banked entries | 85,978 | 5,672 | 5,672 |
| `found_inside` / `no_owner` | 0 / 0 | 0 / 0 | 0 / 0 |

The reported measurements hold. All four absorber classes have substantial other-particle activity in every profile, so the stronger geometry assertion would pass these fixtures.

The difference of 6,991 banked births is consistent with the intended electron dropping. Retaining the actual `stopped_when_made` counter would independently establish that attribution.

**Review limitation:** The local read-only sandbox failed to initialize again. I used pinned GitHub sources and in-memory calculations. I could not rerun Python, DDSim or the filesystem sweeps. No files were edited.

**Do not merge — the steering fix is sound, but repeated validation in the transport loop and remaining regression-check false passes warrant correction first.**
