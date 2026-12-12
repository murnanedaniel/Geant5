## Verdict: BUILD WITH CHANGES

A is mathematically sound and worth prototyping. **Bit identity is achievable, but the proposed implementation does not guarantee it.** I would start with `matrix_1.f` alone.

I reviewed the [project branch](https://github.com/murnanedaniel/Geant5/tree/wp3/generation-real-emission), including all 10,000 binary records, and the [MadGraph 3.5.17 template](https://github.com/mg5amcnlo/mg5amcnlo/blob/3.5.17/madgraph/iolibs/template_files/realmatrix_splitorders_fks.inc). The local sandbox failed before executing commands, so I couldn't independently inspect the generated Fortran or its specific DHELAS routines. No files changed.

### 1. Bit identity

Require these changes.

- **Leave the first point completely untouched.** `NTRY=1` establishes `GOODHEL` and `T_IDENT` using a relative tolerance of `1d-12`. One changed bit can affect subsequent points. Preserve `T_SAVE` updates, including chained identical-helicity copies.
- **Version every W definition.** Read input dependencies before replacing the output slot. Reject input/output aliasing, unexpected mutations, and partially defined outputs.
- **Explicitly initialise validity.** Prefer clearing validity flags once per `SMATRIXn_SPLITORDERS` invocation. Otherwise use an initialised 64-bit generation counter with wrap handling. Never rely on implicit zero initialisation.
- **Audit HELAS purity and storage.** Verify every component copied is defined, all inputs are invariant within the point except the tracked helicities, and no skipped call has observable side effects.
- **Preserve compiler settings and arithmetic.** Keep the same separately compiled HELAS objects, no LTO, no reassociation, contraction disabled. Check generated assembly for changed reductions. [`-fno-automatic`](https://gcc.gnu.org/onlinedocs/gfortran/Code-Gen-Options.html) makes local storage persistent and potentially shared. Require serial execution or fully private state, including existing saved helicity state.

### 2. Bound and prediction

| Quantity | Recalculated |
|---|---:|
| Current calls remaining | 4,812 / 49,152 = 9.79% |
| Gross saving including externals | 20.77% |
| Last-value evaluations remaining, including externals | 71.31% |
| Full table including externals | 603 KiB |
| Cache-hit payload read per full point | 5.52 MiB |

The arithmetic checks out. **20.8% is an optimistic estimate**, assuming equal current costs and all 128 helicities evaluated. Measure actual surviving helicities and weight savings by routine.

At 20% net, bookkeeping has only 0.77 percentage points available. I would budget **10–15% initially**, with 20% a stretch. At today's 23.5 × 36%, that gives **0.85–1.27 node-ms**. The plan's 9.7 node-ms baseline assumes the earlier absolute real-emission cost survived the Born improvement.

**Preferred layout:** group sites by dependency mask, precompute helicity indices, and benchmark direct references to cached wavefunctions against copying into W. Try selective caching by measured benefit per byte. Avoid eager evaluation of filtered-out combinations.

### 3. `helbound.py`

The [script](https://github.com/murnanedaniel/Geant5/blob/wp3/generation-real-emission/bench/generation/real/helbound.py) has two important problems for B.

- `len(ver)` stops increasing when existing W slots are overwritten. Distinct definitions can receive identical IDs. Use a monotonically increasing definition number.
- `sorted(rest)` loses argument order and omits the vertex routine, coupling and contracted argument position. Physically different currents can merge.

**Withdraw the 389-current estimate and B prediction pending correction.** A's forward dependency propagation is correct for recognised calls. The reported results cover matrices 1, 2 and 4 only, and use all helicities.

### 4. Cheaper opportunities

- Vectorise the colour calculation across independent `I` values, preserving each ascending `J` reduction and final accumulation order. The 18.4% includes JAMP generation and other caller work.
- Precompute the active helicity schedule after discovery, retaining original summation and copy order.
- Whole-point memoisation looks unpromising. I found zero repeated exact `(FKS,G,P)` keys within the five streams. All 2,325 repeated `(G,P)` pairs changed FKS and weight.

### 5. Acceptance test

Add a **shadow-cache build** that recomputes every cache hit and compares every defined complex component bitwise. Compare per-helicity `T`, `GOODHEL`, `T_IDENT`, split-order outputs and final weights. Exercise different first points, soft/collinear configurations, alternating couplings, all subprocesses and poisoned cache storage.

Then require identical fixed-seed event files and paired official-layout timings. The existing replay checks only the final weight, which can conceal intermediate differences.

**Build the narrow prototype. Gate expansion on measured net savings and zero shadow mismatches.**