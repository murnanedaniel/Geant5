#!/usr/bin/env python3
"""Was the limit on late tracks on in every candidate run and off in every reference run?

    limit_check.py --limit 25.5 --cand-g4 DIR --ref-g4 DIR --cand-chain RUNS_DIR --ref-chain RUNS_DIR
                   --window 25 --truth birth|keep-rule --runs 1000 1002 ... [--no-log-line]

A gate compares two samples; it does not say what was simulated. If the option never reaches Geant4, the candidate is
the reference and nothing fails. This check has to pass before a verdict is read. For every run:
  candidate log     one line "G5_WINDOW limit_ns=<limit> ... stopped=<n> born_late=<m>" with the requested limit and
                    both counts above zero (written by the actions themselves, bench/plugin/src/Geant5Window.cpp)
  reference log     no such line with a limit, and ddsim ended with code 0
  Geant4 output     share of tracker hits past the window before the window is applied (window.json of
                    bench/window/readout_window): below 1% in the candidate, above 3% in the reference
  window            window.json of both samples names the window and the truth rule asked for. birth is the rule of
                    decision 0010. A file without these entries fails.
--no-log-line skips the first item, for logs made before that line existed; the result then says so.
Exit code 0 only if every item holds for every run.
"""
import argparse, json, re, sys

CAND_MAX, REF_MIN = 0.01, 0.03


def late_share(path):
    d = json.load(open(path))
    return 1 - d["tracker_hits_out"] / d["tracker_hits_in"], d["particles_late"] / d["particles_in"]


def setting(path):
    """(window in ns, truth rule) of a window.json, None for a missing entry."""
    d = json.load(open(path))
    return d.get("window_ns"), {True: "keep-rule", False: "birth"}.get(d.get("keep_rule"))


def check(a):
    bad = []
    for r in a.runs:
        c = open("%s/run_%d/ddsim.log" % (a.cand_g4, r), errors="replace").read()
        lines = re.findall(r"^G5_WINDOW (.*)$", c, re.M)
        kv = dict(x.split("=", 1) for x in lines[0].split() if "=" in x) if len(lines) == 1 else {}
        stopped, born = int(kv.get("stopped", 0)), int(kv.get("born_late", 0))
        if not a.no_log_line and not (float(kv.get("limit_ns", 0)) == a.limit and stopped > 0 and born > 0):
            bad.append("run %d: candidate log does not show an active limit of %g ns: %s" % (r, a.limit, lines))
        ref = open("%s/run_%d/ddsim.log" % (a.ref_g4, r), errors="replace").read()
        if re.search(r"^G5_WINDOW limit_ns=", ref, re.M) or "G5_DDSIM_DONE rc=0" not in ref:
            bad.append("run %d: reference log shows a limit, or no clean end" % r)
        for arm, d in (("candidate", a.cand_chain), ("reference", a.ref_chain)):
            got = setting("%s/%d/window.json" % (d, r - 1000))
            if got != (a.window, a.truth):
                bad.append("run %d: window and truth rule of the %s are %s, not %s" % (r, arm, got, (a.window, a.truth)))
        ch, cp = late_share("%s/%d/window.json" % (a.cand_chain, r - 1000))
        rh, rp = late_share("%s/%d/window.json" % (a.ref_chain, r - 1000))
        if not ch < CAND_MAX:
            bad.append("run %d: %.2f%% of the candidate's tracker hits are late" % (r, 100 * ch))
        if not rh > REF_MIN:
            bad.append("run %d: only %.2f%% of the reference's tracker hits are late" % (r, 100 * rh))
        print("run %d candidate limit_ns=%s stopped=%d born_late=%d late_hits=%.3f%% late_particles=%.3f%% | reference "
              "late_hits=%.3f%% late_particles=%.3f%%" % (r, kv.get("limit_ns"), stopped, born, 100 * ch, 100 * cp, 100 * rh, 100 * rp))
    for b in bad:
        print("BAD " + b)
    print("limit check: %s for %d runs, window %g ns, truth rule %s%s" % ("FAILED" if bad else "passed", len(a.runs), a.window, a.truth, ", log line not checked" if a.no_log_line else ""))
    return 1 if bad or not a.runs else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=float, required=True)
    ap.add_argument("--window", type=float, required=True, help="readout window in ns that both samples must have")
    ap.add_argument("--truth", choices=["birth", "keep-rule"], required=True, help="truth rule that both samples must have")
    for n in ("cand-g4", "ref-g4", "cand-chain", "ref-chain"):
        ap.add_argument("--" + n, required=True)
    ap.add_argument("--runs", type=int, nargs="+", required=True)
    ap.add_argument("--no-log-line", action="store_true")
    return check(ap.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
