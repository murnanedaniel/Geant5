"""Figure of merit of options that were not run, scaled from published tables to our merged sample.

Per parton multiplicity the published change is applied to our fractions (gen_sh_merged.py, job 62992446); the last row uses the total. The signed
cross-section of a multiplicity stays, so its number of events scales with (1 - 2 f) / (1 - 2 f_new).
"""
REST, GEN = 93.8 + 13.5, 23.5
# share of the merged events, negative S and negative H, all as fractions of the merged events
C = [(.2219 + .0814, .0173, .0514), (.2579 + .1502, .0555, .0966), (.1601 + .1285, .0537, .0648)]


def f_all(new):  # new(i, s, h) gives the negative fraction within multiplicity i
    tot = neg = 0
    for i, (n, s, h) in enumerate(C):
        fi = new(i, s / n, h / n)
        k = n * (1 - 2 * (s + h) / n) / (1 - 2 * fi)
        tot += k
        neg += k * fi
    return neg / tot


def row(name, new, cost):
    f = f_all(new)
    p = (1 - 2 * f) ** 2
    print("%-46s f %.1f%%  power %.3f  " % (name, 100 * f, p) + "  ".join(
        "gen x%.1f: %.0f (%+.0f%%)" % (c, (c * GEN + REST) / p, 100 * ((c * GEN + REST) / p / BASE - 1)) for c in cost))


f0 = f_all(lambda i, s, h: s + h)
BASE = (GEN + REST) / (1 - 2 * f0) ** 2
row("now", lambda i, s, h: s + h, [1])
# arXiv:2002.12716 table 1, ttbar, W + jet, Hbb: total f without and with Delta, folding 111 and 221
d111, d221 = [13.6 / 23.0, 14.2 / 21.7, 36.6 / 40.3], [9.3 / 23.0, 7.9 / 21.7, 32.6 / 40.3]
row("MC@NLO-Delta", lambda i, s, h: (s + h) * d111[i], [2, 3])
row("MC@NLO-Delta, 2 partons as W + jet", lambda i, s, h: (s + h) * d111[min(i, 1)], [2, 3])
row("MC@NLO-Delta, folding 221", lambda i, s, h: (s + h) * d221[i], [6, 9])
# arXiv:2611.06769 section 7.2, W + 0, 1, 2 jets: negative S fraction per multiplicity without and with Born spreading
b = [1.8 / 6.8, 8.1 / 13.0, 17.7 / 20.0]


def only_s(i, s, h):  # the share of negative S events becomes b s; H events stay in number, so their share rises
    d = s * (1 - b[i]) / (1 - 2 * b[i] * s)   # removed negative S events, and as many positive ones
    return (s - d + h) / (1 - 2 * d)


row("Born spreading", only_s, [1.1, 1.3])
# the same table: all options without Delta, merging scale 40 GeV, total f 14.3% -> 8.6%, CPU per merged event 774/190 * 42.4/47.4
# the paper's baseline is the new implementation with the options off; the change is applied to the total f, not per multiplicity
f_new = f0 * 8.6 / 14.3
row("all options of the new version without Delta", lambda i, s, h: f_new, [774 / 190 * 42.4 / 47.4])
