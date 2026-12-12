#!/usr/bin/env python3
"""Splits the samples of a call-stack profile (gen_fold_stacks.py) by MadGraph task, and the Born task group by part.

    gen_born_split.py <stacks.tsv.gz> <out.json>

Task: the innermost frame on the stack that is one of the routines holding MadGraph's task timers (fks_singular.f).
A sample with a loop frame (MadLoop, Ninja, the OLP interface) is "virtual" whatever the task.
Born task group (timers Born, Nbody_prefactor, N1body_prefactor, Counter_terms, Integrated_CT, MCsubtraction), by part:
  colour-linked Born: a frame SBORN_SF or SB_SF_<k> on the stack;
  Born matrix element: a frame SBORN, SBORN_SPLITORDERS, BORN, SBORN_HEL* or BORN_HEL*; split by the sampled function into
    HELAS routines, BORN itself (diagram sums, JAMP, colour sum) and other;
  counterterm arithmetic: the sampled function is in madevent_mintMC;
  rest: the sampled function is in a library or unresolved.
Samples are proportional to cycles when the profile used a fixed period (PROF_PERIOD).
"""
import collections, gzip, json, re, sys
TASKS = [("Born", r"^compute_born_$"), ("Integrated_CT", r"^compute_nbody_noborn_$"), ("Reals", r"^compute_real_emission_$"),
         ("Counter_terms", r"^compute_(soft|collinear|soft_collinear)_counter_term_$"), ("MCsubtraction", r"^compute_mc_subt_term_$"),
         ("Nbody_prefactor", r"^(compute_prefactors_nbody|include_multichannel_enhance)_$"), ("N1body_prefactor", r"^compute_prefactors_n1body_$"),
         ("FxFx_cluster", r"^set_fxfx_scale_$"), ("Adding_alphas_pdf", r"^include_pdf_and_alphas_$")]
BORN_GROUP = {"Born", "Integrated_CT", "Counter_terms", "MCsubtraction", "Nbody_prefactor", "N1body_prefactor"}
VIRT = re.compile(r"^(binothlha|sloopmatrix|ml5_|ninja|update_wl|loop_)", re.I)
VIRT_OBJ = re.compile(r"ninja|avh|libcts|collier|iregi|MadLoop", re.I)
CL = re.compile(r"^(sborn_sf|sb_sf_\d+|b_sf_\d+)_$", re.I)
BME = re.compile(r"^(sborn|sborn_splitorders|born|sborn_hel|sborn_hel_splitorders|born_hel_splitorders)_$", re.I)
HELAS = re.compile(r"^(ffv|vvv|vvvv|ffs|gggg|vvs|sss)\d.*_$|^[oiv]xxxxx_$|^sxxxxx_$", re.I)
tot = collections.Counter(); task = collections.Counter(); part = collections.Counter(); sub_part = collections.defaultdict(collections.Counter)
bme_by_task = collections.Counter(); syms = collections.defaultdict(collections.Counter); N = 0
f = gzip.open(sys.argv[1], "rt"); head = f.readline().strip("# \n")
for l in f:
    cnt, sub, st = l.rstrip("\n").split("\t"); cnt = int(cnt); N += cnt
    fr = [x.rsplit("@", 1) for x in st.split(";")]  # root .. leaf
    names = [x[0] for x in fr]; leaf, lobj = fr[-1][0], fr[-1][1]
    t = "other"
    for nm in reversed(names):
        hit = next((k for k, r in TASKS if re.match(r, nm, re.I)), None)
        if hit: t = hit; break
    if any(VIRT.match(x[0]) or (len(x) > 1 and VIRT_OBJ.search(x[1])) for x in fr): t = "virtual"
    task[t] += cnt
    if t not in BORN_GROUP: continue
    if any(CL.match(nm) for nm in names): p = "colour-linked Born"
    elif any(BME.match(nm) for nm in names):
        if HELAS.match(leaf): p = "Born matrix element: HELAS routines"
        elif re.match(r"^born_$", leaf, re.I) or re.match(r"^born_hel_splitorders_$", leaf, re.I): p = "Born matrix element: BORN itself (diagram sums, JAMP, colour sum)"
        else: p = "Born matrix element: other"
        bme_by_task[t] += cnt
    elif lobj == "madevent_mintMC": p = "counterterm arithmetic"
    else: p = "rest (libraries, unresolved)"
    part[p] += cnt; sub_part[sub][p] += cnt; syms[p][leaf] += cnt
G = sum(task[k] for k in BORN_GROUP)
out = {"source": head, "samples": N, "task_share": {k: v / N for k, v in task.most_common()},
       "born_group_share": G / N, "part_share_of_all": {k: v / N for k, v in part.most_common()},
       "born_me_by_task_share_of_all": {k: v / N for k, v in bme_by_task.most_common()},
       "part_by_subprocess_share_of_all": {s: {k: v / N for k, v in c.most_common()} for s, c in sub_part.items()},
       "top_functions": {k: dict(v.most_common(25)) for k, v in syms.items()}}
json.dump(out, open(sys.argv[2], "w"), indent=1)
print(head, "; samples", N)
print("tasks:", {k: round(100 * v / N, 1) for k, v in task.most_common()})
print("Born task group %.1f%% of samples" % (100 * G / N))
for k, v in part.most_common(): print("  %-62s %5.1f%%" % (k, 100 * v / N))
print("Born matrix element by task:", {k: round(100 * v / N, 1) for k, v in bme_by_task.most_common()})
