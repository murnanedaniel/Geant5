"""Step 2 decision of docs/benchmarks/generation_sampling_design.md: whole-chain node-ms per effective event with the
fitted bounds of fit_bounds.py, on the held-out runs.

    gate.py <channels.json> [--times <json channel -> seconds per trial point>] [--out <file>]

Model, per channel c (events n_c, proportional to its absolute cross-section):
  - trial points: non-virtual ones scale with the trial points per event of the new bound, the virtual ones stay;
  - generation = 23.5 * (s * T_new / T_today + 1 - s), with T the sum of trial points times the time per trial point
    and s = 0.92 the share of the matrix-element stage in job 62992446;
  - effective events: 1 / (n-weighted mean of k_c), k_c = E[w^2] / E[w]^2 of its events (non-virtual with the new
    bound, virtual with today's bound and exact weights). This assumes that the sign doesn't depend on w in a channel;
  - whole chain = (generation + 107.3) / effective share.
The penalty is chosen per channel on the tuning runs, by the change of the whole chain it causes, and the result is
read on the check runs. "Today, weight 1" is the official 130.8 with its bias; "today, exact" adds the weights.
"""
import argparse, json

G0, REST, S_ME = 23.5, 107.3, 0.92


def evaluate(chans, choice, which, tau):
    T0 = T1 = 0.0; nk = n = 0.0
    for c in chans:
        if tau:   # seconds of the channel: without and in the virtuals
            sn, sv = tau.get(c["chan"], [0.0, 0.0])
            tr_novi, tr_virt, t = sn, sv, 1.0
        else:
            tr_novi, tr_virt, t = c["novi_trials"], c["virt_trials"], 1.0
        T0 += (tr_novi + tr_virt) * t
        nev = c["novi_acc"] + c["virt_acc"]
        if nev == 0:
            continue
        kv = c.get("virt_k", 1.0)
        ch = None if c.get("skipped") else choice.get(c["chan"])
        if ch is None:
            T1 += (tr_novi + tr_virt) * t
            kn = 1.0
        else:
            w = "check" if which == "weight1" else which
            m = c["today"][w] if ch == "today" else c["lam"][ch][w]
            T1 += (tr_novi * m["tpe"] / c["today"][w]["tpe"] + tr_virt) * t
            kn = m["k"]
        if which == "weight1":
            kn, kv = 1.0, 1.0
        k = (c["novi_acc"] * kn + c["virt_acc"] * kv) / nev
        nk += nev * k; n += nev
    gen = G0 * (S_ME * T1 / T0 + 1 - S_ME)
    eff = n / nk
    return {"generation": gen, "effective": eff, "chain": (gen + REST) / eff}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("channels"); ap.add_argument("--times", default="", help="channel_times.py output"); ap.add_argument("--out", default="")
    a = ap.parse_args()
    chans = json.load(open(a.channels))
    tau = json.load(open(a.times)) if a.times else {}
    fitted = [c for c in chans if not c.get("skipped")]
    lams = list(fitted[0]["lam"]) if fitted else []
    lines = []
    sec = (lambda c: tau.get(c["chan"], [0.0, 0.0])) if tau else (lambda c: [c["novi_trials"], c["virt_trials"]])
    T0 = sum(sum(sec(c)) for c in chans)
    N = sum(c["novi_acc"] + c["virt_acc"] for c in chans)
    # per channel: the penalty with the smallest change of the whole chain on the tuning runs
    choice = {}
    for c in fitted:
        nev = c["novi_acc"] + c["virt_acc"]
        best, bestv = "today", None
        for lam in ["today"] + lams:
            m = c["today"]["tune"] if lam == "today" else c["lam"][lam]["tune"]
            dgen = G0 * S_ME * sec(c)[0] * (m["tpe"] / c["today"]["tune"]["tpe"] - 1) / T0
            v = dgen + (G0 + REST) * c["novi_acc"] * (m["k"] - 1) / N
            if bestv is None or v < bestv:
                best, bestv = lam, v
        choice[c["chan"]] = best
    # weight 1 as today, per channel the cheapest penalty whose excess on the tuning runs is at most today's
    choice1 = {}
    for c in fitted:
        e0 = c["today"]["tune"]["excess"]
        ok = [(c["lam"][l]["tune"]["tpe"], l) for l in lams if c["lam"][l]["tune"]["excess"] <= e0]
        choice1[c["chan"]] = min(ok)[1] if ok and min(ok)[0] < c["today"]["tune"]["tpe"] else "today"

    def excess(ch):
        num = den = 0.0
        for c in fitted:
            l = ch.get(c["chan"], "today")
            m = c["today"]["check"] if l == "today" else c["lam"][l]["check"]
            num += c["novi_acc"] * m["excess"]; den += c["novi_acc"]
        return num / den
    res = {
        "weight1_same_excess_check": dict(evaluate(chans, choice1, "weight1", tau), excess_novi=excess(choice1)),
        "today_excess_novi_check": excess({}),
        "today_weight1": evaluate(chans, {c["chan"]: None for c in chans}, "weight1", tau),
        "today_exact": evaluate(chans, {c["chan"]: "today" for c in fitted}, "check", tau),
        "per_channel_check": evaluate(chans, choice, "check", tau),
        "per_channel_tune": evaluate(chans, choice, "tune", tau),
    }
    for lam in lams:
        res["lam_" + lam + "_check"] = evaluate(chans, {c["chan"]: lam for c in fitted}, "check", tau)
    from collections import Counter
    res["choice_counts"] = dict(Counter(choice.values()))
    res["channels"] = len(chans); res["fitted"] = len(fitted)
    res["times"] = "seconds per channel from the logs" if tau else "equal time per trial point"
    txt = json.dumps(res, indent=1)
    print(txt)
    if a.out:
        open(a.out, "w").write(txt)


if __name__ == "__main__":
    main()
