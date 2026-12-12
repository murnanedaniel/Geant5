"""Step 2 of docs/benchmarks/generation_sampling_design.md: fit option A (the product form of the bound of MINT) to the
trial points of the recording run, and predict the cost per effective event of the whole chain on held-out runs.

    fit_bounds.py <dir with run_*/g5rec.tar> <out dir> [--workers N] [--times <channel times json>]

Runs are split by seed: the first half fits, the next quarter chooses the penalty, the last quarter is the check.

For one channel and the non-virtual part (vn 2), with F = f(1) >= 0, the old bound Mo and a new bound Mn, both
products over dimensions of one number per interval:
  - The points were drawn from Mo / Zo, so for any g: int g = Zo * mean(g / Mo) over all trial points.
  - Trial points per event: Zn / An, with Zn / Zo = prod_d (sum_i yn_di / sum_i yo_di) and An = int min(F, Mn).
  - An event of the new sampler has weight w = max(1, F / Mn); E[w] and E[w^2] per event follow from the old points
    with the factor Mn / Mo of the new proposal, as on the design page.
  - The loss of effective events of a channel is k = E[w^2] / E[w]^2; the sample has 1 / (sigma-weighted mean of k)
    of today's effective events, assuming the sign of an event doesn't depend on w within a channel.
The virtual part (vn 1) keeps its bound; it enters with its exact weights.
The fit minimises log(Zn) + lam * P + mu * |delta|^2 with log yn = log yo + delta and
P = int F (F / Mn - 1)_+ / int min(F, Mo), estimated from the fit runs.
"""
import argparse, glob, io, json, os, struct, sys, tarfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy.optimize import minimize
from scipy import sparse
from scipy.sparse.linalg import lsqr

LAMS = [0.0, 0.3, 1, 3, 10, 30, 100, 1000]
MU = 1e-3


def read_bin(b):
    if b[:4] != b"G5R1":
        raise ValueError("not a g5rec file")
    ndim, nint = struct.unpack("<ii", b[4:12])
    off = 12 + 4 * ndim
    dt = np.dtype([("vn", "i1"), ("acc", "i1"), ("f", "<f8"), ("bd", "<f8"), ("c", "i1", (ndim,))])
    n = (len(b) - off) // dt.itemsize
    return ndim, nint, np.frombuffer(b[off:off + n * dt.itemsize], dtype=dt)


def load(src, only=""):
    """channel -> list of (run, records, accepted signs and S/H in order)"""
    data = defaultdict(list)
    runs = sorted(glob.glob(os.path.join(src, "run_*", "g5rec.tar")))
    for ir, t in enumerate(runs):
        with tarfile.open(t) as tf:
            members = {os.path.normpath(m.name): m for m in tf.getmembers()}
            for name, m in members.items():
                if not name.endswith("g5rec.bin"):
                    continue
                g = os.path.dirname(name)
                p, gdir = g.split("/")[-2], g.split("/")[-1]
                chan = p + "/" + gdir.split("_")[0]
                if only and only not in chan:
                    continue
                ndim, nint, r = read_bin(tf.extractfile(m).read())
                ev = members.get(g + "/g5rec_events.txt")
                lines = tf.extractfile(ev).read().decode().split() if ev else []
                sign = [x for x in lines if x in "+-"]
                data[chan].append((ir, ndim, nint, r, sign))
    return data, len(runs)


def old_logy(r, ndim, nint):
    """log yo per (dimension, interval) from the recorded bounds, by least squares (exact up to offsets)."""
    rows = r[r["bd"] > 0]
    n = len(rows)
    cols = (np.arange(ndim) * nint + rows["c"].astype(int) - 1).ravel()
    A = sparse.csr_matrix((np.ones(n * ndim), (np.repeat(np.arange(n), ndim), cols)), shape=(n, ndim * nint))
    sol = lsqr(A, np.log(rows["bd"]), atol=1e-14, btol=1e-14, iter_lim=20000)[0]
    seen = np.asarray(A.sum(0)).ravel() > 0
    a = sol.reshape(ndim, nint)
    resid = np.abs(A @ sol - np.log(rows["bd"])).max()
    # intervals never drawn have small bounds: set them far below the smallest seen in their dimension
    for d in range(ndim):
        s = seen.reshape(ndim, nint)[d]
        if (~s).any():
            a[d, ~s] = a[d, s].min() - 5.0
    return a, resid


def metrics(r, a_old, delta):
    """trial points per event, excess, E[w], E[w^2] for the new bound a_old + delta, from points drawn with a_old"""
    ndim = a_old.shape[0]
    c = r["c"].astype(int) - 1
    s = (delta[np.arange(ndim), c]).sum(1)          # log(Mn / Mo) per point
    ratio = np.exp(s)
    Mo = r["bd"]; F = r["f"]; Mn = Mo * ratio
    zrat = np.prod(np.exp(a_old + delta).sum(1) / np.exp(a_old).sum(1))
    an = np.mean(np.minimum(F, Mn) / Mo)            # An / Zo
    tpe = zrat / an
    exc = np.mean(np.maximum(F - Mn, 0) / Mo) / max(np.mean(F / Mo), 1e-300)
    # per event of the new sampler: density ~ (Mn/Mo) * min(1, F/Mn); w = max(1, F/Mn)
    acc = ratio * np.minimum(1.0, F / Mn)
    w = np.maximum(1.0, F / Mn)
    ew = np.sum(acc * w) / np.sum(acc)
    ew2 = np.sum(acc * w * w) / np.sum(acc)
    return {"tpe": float(tpe), "excess": float(exc), "k": float(ew2 / ew ** 2), "wmax": float(w[acc > 0].max())}


def fit(r, a_old, lam):
    ndim, nint = a_old.shape
    c = r["c"].astype(int) - 1
    Mo = r["bd"]; F = r["f"]
    keep = F > 0                                     # points with F = 0 don't enter the penalty
    cF, MoF, FF = c[keep], Mo[keep], F[keep]
    norm = np.mean(np.minimum(F, Mo) / Mo) * len(F)
    eo = np.exp(a_old)

    def fun(x):
        d = x.reshape(ndim, nint)
        e = eo * np.exp(d)
        se = e.sum(1)
        val = np.log(se).sum() - np.log(eo.sum(1)).sum()
        grad = e / se[:, None]
        s = d[np.arange(ndim), cF].sum(1)
        Mn = MoF * np.exp(s)
        h = FF * (FF / Mn - 1.0) / MoF
        on = h > 0
        val += lam * h[on].sum() / norm
        gh = -(FF[on] ** 2 / Mn[on]) / MoF[on] / norm * lam   # d h / d s
        for dd in range(ndim):
            grad[dd] += np.bincount(cF[on, dd], weights=gh, minlength=nint)
        val += MU * (d ** 2).sum()
        grad += 2 * MU * d
        return val, grad.ravel()

    res = minimize(fun, np.zeros(ndim * nint), jac=True, method="L-BFGS-B",
                   bounds=[(-5, 5)] * (ndim * nint), options={"maxiter": 500})
    return res.x.reshape(ndim, nint)


def one_channel(args):
    chan, parts, nruns = args
    fit_runs = set(range(nruns // 2)); tune_runs = set(range(nruns // 2, 3 * nruns // 4))
    ndim, nint = parts[0][1], parts[0][2]

    def cat(sel, vn):
        rs = [p[3][p[3]["vn"] == vn] for p in parts if p[0] in sel]
        return np.concatenate(rs) if rs else np.zeros(0, dtype=parts[0][3].dtype)

    allr = set(range(nruns)); check_runs = allr - fit_runs - tune_runs
    out = {"chan": chan, "ndim": ndim}
    signs = sum((p[4] for p in parts), [])
    out["events"] = len(signs)
    out["sign_mean"] = (signs.count("+") - signs.count("-")) / max(len(signs), 1)
    for vn, name in ((2, "novi"), (1, "virt")):
        allpts = cat(allr, vn)
        out[name + "_trials"] = int(len(allpts)); out[name + "_acc"] = int(allpts["acc"].sum()) if len(allpts) else 0
    rf, rt, rc = cat(fit_runs, 2), cat(tune_runs, 2), cat(check_runs, 2)
    if min(len(rf), len(rt), len(rc)) < 50 or (rf["f"] > 0).sum() < 20:
        out["skipped"] = True
        return out
    a_old, resid = old_logy(np.concatenate([rf, rt, rc]), ndim, nint)
    out["bound_resid"] = float(resid)
    zero = np.zeros_like(a_old)
    out["today"] = {"tune": metrics(rt, a_old, zero), "check": metrics(rc, a_old, zero)}
    out["lam"] = {}
    for lam in LAMS:
        d = fit(rf, a_old, lam)
        out["lam"][str(lam)] = {"tune": metrics(rt, a_old, d), "check": metrics(rc, a_old, d),
                                "fit": metrics(rf, a_old, d)}
    v = cat(allr, 1)
    if len(v) > 0 and (v["f"] > 0).any():   # virtual part, today's bound, exact weights
        F, M = v["f"], v["bd"]
        acc = np.minimum(1.0, F / M); w = np.maximum(1.0, F / M)
        out["virt_k"] = float((np.sum(acc * w * w) / np.sum(acc)) / (np.sum(acc * w) / np.sum(acc)) ** 2)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("out")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    data, nruns = load(a.src, a.only)
    chans = sorted(data)
    if a.only:
        chans = [c for c in chans if a.only in c]
    print(f"{nruns} runs, {len(chans)} channels", flush=True)
    with ProcessPoolExecutor(a.workers) as ex:
        res = list(ex.map(one_channel, [(c, data[c], nruns) for c in chans], chunksize=1))
    with open(os.path.join(a.out, "channels.json"), "w") as f:
        json.dump(res, f)
    print("written", len(res), flush=True)


if __name__ == "__main__":
    main()
