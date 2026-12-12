#!/usr/bin/env python3
"""Share of the node CPU by part of the generation, from gen_task_split.py, with the upper limit of four helicities per call.

    gen_cpu_split.py <task_split.json> <pack> [<pack> ...] <node-ms per event> <replay ratio>

Shares are of the CPU of all processes of the node, summed over the packs. node-ms = share x node-ms per event.
The limit assumes the whole part speeds up by the replay ratio r: saving = share x (1 - 1/r).
"""
import collections, json, sys
d = json.load(open(sys.argv[1])); packs = sys.argv[2:-2]; nms = float(sys.argv[-2]); r = float(sys.argv[-1])
BIG = "P0_gg_ttxgg"
BORN = ["Born", "Nbody_prefactor", "N1body_prefactor", "Counter_terms", "Integrated_CT", "MCsubtraction"]
MINT = ["PS_Generation", "Applying_cuts", "Adding_alphas_pdf", "AlphaS_dependencies", "Sum_ident_contr", "Pick_unwgt",
        "Write_events", "Other_tasks", "Reweight_scale", "Reweight_pdf", "Filling_plots"]
part = collections.Counter(); N = 0.0; runs = 0.0; shower = 0.0
for p in packs:
    x = d[p]; N += x["node_cpu_s"]; runs += x["runs_cpu_s"]; shower += x["shower_phase_cpu_s_upper"]
    for s, t in x["timers"].items():
        part["real emission, %s" % ("P0_gg_ttxgg (already four helicities per call)" if s == BIG else "other subprocesses")] += t["Reals_evaluation"]
        part["virtual"] += t["Virtuals"]
        part["Born and colour-linked Born tasks"] += sum(t.get(k, 0) for k in BORN)
        part["MINT, phase space and the rest of the channel jobs"] += sum(t.get(k, 0) for k in MINT)
        part["FxFx clustering"] += t["FxFx_cluster"]
        part["channel jobs, all"] += t["Total"]
part["shower phase (Pythia), wall time x shower jobs, upper limit"] = shower
part["runs outside the channel jobs (shower, scripts, start-up)"] = runs - part["channel jobs, all"]
part["node, outside the runs"] = N - runs
# The limit is given only for parts with a sum over helicities; P0_gg_ttxgg real emission already has the change.
HEL = {"real emission, other subprocesses", "virtual", "Born and colour-linked Born tasks"}
out = {}
print("| Part | Share of node CPU | node-ms per event | Limit of the saving, node-ms |")
for k, v in part.items():
    s = v / N; lim = s * (1 - 1 / r) * nms if k in HEL else None
    out[k] = {"share": s, "node_ms": s * nms, "limit_node_ms": lim}
    print("| %s | %.1f%% | %.2f | %s |" % (k, 100 * s, s * nms, "%.2f" % lim if lim is not None else "none"))
json.dump(out, open(sys.argv[1].replace(".json", "_parts.json"), "w"), indent=1)
