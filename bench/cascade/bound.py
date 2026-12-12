#!/usr/bin/env python3
"""Ceilings U of the three Bertini ideas (docs/benchmarks/bertini_capture.md).

  bound.py --stacks STACKS.txt [--stacks2 REPLAY.txt] --counts DIR DIR --plain POOL.json POOL.json --counting POOL.json POOL.json
           --events N [--json OUT]

STACKS: `perf script -F ip,sym,dso` (one frame per line, a blank line between samples; inline frames allowed).
A sample belongs to the cascade if a frame below the top is G4CascadeInterface::ApplyYourself. Within the cascade:
  sampling  a frame in G4CascadeFunctions<...>::getOutgoingParticleTypes
  partner   a frame in G4NucleiModel::generateInteractionPartners, or in G4NucleiModel::generateParticleFate with no
            G4ElementaryParticleCollider frame between it and the leaf
  inner     partner, or a frame in the balance checks or in sorting, or a leaf in particle records, containers, type
            lookups or allocation (the leaf only: the arithmetic below a record or container call stays out)
W = 1000 x cascade thread CPU / (256 x events) from the counting pools; U = share x W, with two standard errors from the
sample count and from the two counting pools.
"""
import argparse, glob, json, math, re, sys

ENTRY = "G4CascadeInterface::ApplyYourself"
CASCADE_CODE = re.compile(r"G4Cascad|G4NucleiModel|G4Inucl|G4ElementaryParticleCollider|G4IntraNucleiCascader|G4EquilibriumEvaporator|"
                          r"G4NonEquilibriumEvaporator|G4LorentzConvertor|G4CollisionOutput|G4BigBanger|G4Fissioner|G4ExitonConfiguration|G4CascadParticle|"
                          r"G4NumIntTwoBodyAngDst|G4TwoBodyAngularDist|G4VTwoBodyAngDst|G4ParamExpTwoBodyAngDst|G4GamP\w*AngDst|G4\w*TwoBodyAngDst|"
                          r"G4\w*MultiBodyMomentumDst|G4VMultiBodyMomDst|G4MultiBodyMomentumDist|G4VCascadeCollider|G4InuclSpecialFunctions|G4NuclWatcher|G4FissionStore|G4FissionConfiguration")
SAMPLING = re.compile(r"G4CascadeFunctions<.*>::getOutgoingParticleTypes")
PARTNER = re.compile(r"G4NucleiModel::generateInteractionPartners")
FATE = re.compile(r"G4NucleiModel::generateParticleFate")
COLLIDER = re.compile(r"G4ElementaryParticleCollider::collide\b")
BALANCE = re.compile(r"G4CascadeCheckBalance::")
SORTING = re.compile(r"std::sort|std::stable_sort|std::__introsort|std::__insertion_sort|std::__final_insertion_sort|std::__merge|std::__adjust_heap|G4CascadeSort")
LEAF_RECORDS = re.compile(r"G4InuclElementaryParticle::|G4InuclParticle::|G4InuclNuclei::|G4CascadParticle::|G4DynamicParticle::|G4CollisionOutput::(add|reset|getOutgoing|numberOf)|"
                          r"CLHEP::HepLorentzVector::|CLHEP::Hep3Vector::")
LEAF_CONTAINERS = re.compile(r"std::vector|std::_Vector|std::__uninitialized|std::__copy|std::__do_uninit|__memmove|__memcpy|__memset|memmove|memcpy|memset|std::_Rb_tree|std::pair")
LEAF_TYPES = re.compile(r"::Definition$|G4InuclElementaryParticle::type|G4InuclElementaryParticle::makeDefinition|G4InuclParticleNames|G4ParticleTable::|"
                        r"G4ParticleDefinition::Get|G4IonTable::|G4NucleiProperties::")
LEAF_ALLOC = re.compile(r"malloc|free|calloc|realloc|operator new|operator delete|scalable_|rml::|tbb::detail::.*alloc|_int_malloc|_int_free|cfree")


def frames(path):
    """Yields each sample as a list of symbol names, leaf first."""
    cur = []
    with open(path, errors="replace") as f:
        for line in f:
            s = line.strip()
            if not s:
                if cur:
                    yield cur
                    cur = []
                continue
            parts = s.split(None, 1)
            sym = parts[1] if len(parts) > 1 else parts[0]
            cur.append(sym.rsplit(" (", 1)[0])
    if cur:
        yield cur


def fname(sym):
    """The function name of a frame without its argument list, so that argument types do not decide a category."""
    depth = 0
    for i, ch in enumerate(sym):
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth -= 1
        elif ch == "(" and depth == 0 and not sym.startswith("operator", max(0, i - 8)):
            return sym[:i]
    return sym


def sample_cats(st):
    """None if the sample is outside the cascade, else (leaf name, leaf in cascade code, sampling, partner, inner)."""
    top = next((i for i, f in enumerate(st) if ENTRY in f), None)
    if top is None:
        return None
    below = st[:top]
    samp = any(SAMPLING.search(f) for f in below)
    part = any(PARTNER.search(f) for f in below)
    fate = next((i for i, f in enumerate(below) if FATE.search(f)), None)
    if fate is not None and not any(COLLIDER.search(f) for f in below[:fate]):
        part = True
    lf = fname(below[0] if below else st[top])
    inner = part or any(BALANCE.search(f) or SORTING.search(f) for f in below) or \
        any(r.search(lf) for r in (LEAF_RECORDS, LEAF_CONTAINERS, LEAF_TYPES, LEAF_ALLOC))
    return (st[0].split("(")[0], bool(CASCADE_CODE.search(st[0])), samp, part, inner)


def leaf_mix(path):
    """Leaf functions of all samples whose leaf is cascade code; needs no unwinding."""
    c = {}
    for st in frames(path):
        if CASCADE_CODE.search(st[0]):
            k = st[0].split("(")[0]
            c[k] = c.get(k, 0) + 1
    return c


def reweighted(path, ref):
    """Shares of the three ideas in the replay, with each sample whose leaf is cascade code weighted so that the replay's
    leaf mix equals that of the reference profile; other samples keep weight 1. Returns shares, standard errors, n_eff."""
    rows = [r for r in (sample_cats(st) for st in frames(path)) if r]
    mine = {}
    for r in rows:
        if r[1]:
            mine[r[0]] = mine.get(r[0], 0) + 1
    P, R = sum(ref.values()), sum(mine.values())
    tv = 0.5 * sum(abs(ref.get(k, 0) / P - mine.get(k, 0) / R) for k in set(ref) | set(mine))
    unmatched = sum(v for k, v in ref.items() if k not in mine) / P
    w = [((ref.get(r[0], 0) / P) / (mine[r[0]] / R)) if r[1] else 1.0 for r in rows]
    S, S2 = sum(w), sum(x * x for x in w)
    neff = S * S / S2
    out = {}
    for name, idx in (("sampling", 2), ("partner", 3), ("inner", 4)):
        p = sum(x for x, r in zip(w, rows) if r[idx]) / S
        out[name] = (p, math.sqrt(p * (1 - p) / neff))
    return out, neff, len(rows), tv, P, unmatched


def classify(path):
    n = dict(samples=0, cascade_leaf=0, cascade_leaf_unwound=0, cascade=0, sampling=0, partner=0, inner=0,
             balance=0, sorting=0, records=0, containers=0, types=0, alloc=0)
    for st in frames(path):
        n["samples"] += 1
        top = next((i for i, f in enumerate(st) if ENTRY in f), None)
        leaf_casc = bool(CASCADE_CODE.search(st[0]))
        n["cascade_leaf"] += leaf_casc
        if top is None:
            continue
        n["cascade_leaf_unwound"] += leaf_casc
        n["cascade"] += 1
        below = st[:top]
        if any(SAMPLING.search(f) for f in below):
            n["sampling"] += 1
        part = any(PARTNER.search(f) for f in below)
        fate = next((i for i, f in enumerate(below) if FATE.search(f)), None)
        if fate is not None and not any(COLLIDER.search(f) for f in below[:fate]):
            part = True
        n["partner"] += part
        leaf = fname(below[0] if below else st[top])
        cats = dict(balance=any(BALANCE.search(f) for f in below), sorting=any(SORTING.search(f) for f in below),
                    records=bool(LEAF_RECORDS.search(leaf)), containers=bool(LEAF_CONTAINERS.search(leaf)),
                    types=bool(LEAF_TYPES.search(leaf)), alloc=bool(LEAF_ALLOC.search(leaf)))
        for k, v in cats.items():
            n[k] += v
        n["inner"] += part or any(cats.values())
    return n


def counts(d, bertini_only=True):
    man = open(sorted(glob.glob(d + "/manifest_*.txt"))[0]).read().splitlines()
    kind = {}
    for l in man:
        if l.startswith("G5_CASCADE_SLOT"):
            kind[int(l.split("instance=")[1].split()[0])] = l.endswith("bertini=1")
    ns = {True: 0, False: 0}
    calls = {True: 0, False: 0}
    for f in glob.glob(d + "/counts_*.txt"):
        for l in open(f):
            i, p, c, t = l.split()
            ns[kind[int(i)]] += int(t)
            calls[kind[int(i)]] += int(c)
    unreached = sum(1 for l in man if l.startswith("G5_CASCADE_UNREACHED"))
    return dict(bertini_ns=ns[True], other_ns=ns[False], bertini_calls=calls[True], other_calls=calls[False], unreached=unreached)


def cpu(pool):
    return json.load(open(pool))["pool"]["cpu_s_per_event_loop"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stacks", required=True)
    ap.add_argument("--stacks2")
    ap.add_argument("--reweight", help="replay stacks to reweight to the leaf mix of --stacks (the main estimate)")
    ap.add_argument("--counts", nargs=2, required=True)
    ap.add_argument("--plain", nargs=2, required=True)
    ap.add_argument("--counting", nargs=2, required=True)
    ap.add_argument("--events", type=int, required=True, help="events of one pool, all processes")
    ap.add_argument("--json")
    a = ap.parse_args()

    c = [counts(d) for d in a.counts]
    W = [1000.0 * x["bertini_ns"] * 1e-9 / (256 * a.events) for x in c]
    Wo = [1000.0 * x["other_ns"] * 1e-9 / (256 * a.events) for x in c]
    Wm, Wse = sum(W) / 2, abs(W[0] - W[1]) / 2
    cp, cc = [cpu(p) for p in a.plain], [cpu(p) for p in a.counting]
    share_cpu = [x["bertini_ns"] * 1e-9 / a.events / cc[i] for i, x in enumerate(c)]
    over = (sum(cc) / 2) / (sum(cp) / 2) - 1
    plain_diff = abs(cp[0] - cp[1]) / (sum(cp) / 2)
    out = dict(W=W, W_mean=Wm, W_se=Wse, other_models_upper=Wo, unreached=[x["unreached"] for x in c],
               calls=[x["bertini_calls"] for x in c], cascade_share_of_loop_cpu=share_cpu,
               cpu_plain=cp, cpu_counting=cc, counting_overhead=over, plain_difference=plain_diff,
               W_counts=abs(over) <= 0.01 + plain_diff)
    for tag, path in (("pool", a.stacks), ("replay", a.stacks2)):
        if not path:
            continue
        n = classify(path)
        res = dict(counts=n, unwound=(n["cascade_leaf_unwound"] / n["cascade_leaf"]) if n["cascade_leaf"] else 0.0, ideas={})
        for idea in ("sampling", "partner", "inner"):
            N = n["cascade"]
            p = n[idea] / N if N else 0.0
            pse = math.sqrt(p * (1 - p) / N) if N else 0.0
            U = p * Wm
            Use = math.sqrt((Wm * pse) ** 2 + (p * Wse) ** 2)
            lo, hi = U - 2 * Use, U + 2 * Use
            verdict = "stop" if hi < 1.0 else ("go" if lo >= 1.0 else "open")
            res["ideas"][idea] = dict(share=p, share_se=pse, U=U, U_se=Use, low=lo, high=hi, verdict=verdict)
        out[tag] = res
    if a.reweight:
        sh, neff, n, tv, nref, unm = reweighted(a.reweight, leaf_mix(a.stacks))
        rw = dict(samples=n, n_eff=neff, leaf_total_variation=tv, reference_leaves=nref, reference_unmatched=unm, ideas={})
        for k, (p, pse) in sh.items():
            U = p * Wm
            Use = math.sqrt((Wm * pse) ** 2 + (p * Wse) ** 2)
            lo, hi = U - 2 * Use, U + 2 * Use
            rw["ideas"][k] = dict(share=p, share_se=pse, U=U, U_se=Use, low=lo, high=hi,
                                  verdict="stop" if hi < 1.0 else ("go" if lo >= 1.0 else "open"))
        out["reweighted"] = rw
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)
    print("W %.2f +- %.2f node-ms per event (pools %s), cascade share of loop CPU %s, counting overhead %+.2f%% (plain pools differ %.2f%%), W counts: %s"
          % (Wm, Wse, " ".join("%.2f" % w for w in W), " ".join("%.1f%%" % (100 * s) for s in share_cpu), 100 * over, 100 * plain_diff, out["W_counts"]))
    print("electro- and muon-nuclear models, upper limit: %s node-ms; Bertini instances not reached: %s" % (" ".join("%.3f" % w for w in Wo), out["unreached"]))
    if "reweighted" in out:
        r = out["reweighted"]
        print("reweighted replay: %d cascade samples, n_eff %.0f, leaf total variation before %.3f; reference: %d cascade-code leaves, %.1f%% of them with no replay counterpart"
              % (r["samples"], r["n_eff"], r["leaf_total_variation"], r["reference_leaves"], 100 * r["reference_unmatched"]))
        for k, v in r["ideas"].items():
            print("  %-8s share %.3f +- %.3f  U %.2f node-ms  [%.2f, %.2f]  %s" % (k, v["share"], v["share_se"], v["U"], v["low"], v["high"], v["verdict"]))
    for tag in ("pool", "replay"):
        if tag in out:
            r = out[tag]
            print("%s: %d samples, %d in the cascade, %.0f%% of cascade leaves unwound" % (tag, r["counts"]["samples"], r["counts"]["cascade"], 100 * r["unwound"]))
            for k, v in r["ideas"].items():
                print("  %-8s share %.3f +- %.3f  U %.2f node-ms  [%.2f, %.2f]  %s" % (k, v["share"], v["share_se"], v["U"], v["low"], v["high"], v["verdict"]))
            print("  parts of inner: " + " ".join("%s=%d" % (k, r["counts"][k]) for k in ("partner", "balance", "sorting", "records", "containers", "types", "alloc")))


if __name__ == "__main__":
    sys.exit(main())
