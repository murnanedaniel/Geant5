"""Prediction before the first run of the study: trial points, excess and effective events when all bounds are multiplied with a factor.

Two measured points of the non-virtual part: 1.62% of the cross-section above the bound with today's bounds, 3.6% with bounds 2.51 times lower.
With r = value / bound this gives excess(x) = 1.62% * x^-a and a density of r that falls as r^-(a + 2). It ends at an unknown largest value R,
which matters for the weighted events, because the sum of squared weights grows with R. R is taken as 10 and as 100 times today's bound.
"""
import math
E1, E2, X, TRIALS, GEN, REST = .0162, .036, 1 / 2.51, 181, 23.5, 93.8 + 13.5
a = math.log(E1 / E2) / math.log(X)          # excess(x) = E1 x^-a
m = 1 / TRIALS                               # mean of r, one accepted event per TRIALS points
C = E1 * m / (1 / a - 1 / (a + 1))           # density C r^-(a+2) above the bound
print("a = %.2f" % a)
for x in (1 / 10, 1 / 5, 1 / 2.51, 1 / 1.5, 1, 2, 3.9, 25):
    e = E1 * x ** -a
    loss = []
    for R in (10, 100):
        s2 = C * (R ** (1 - a) - x ** (1 - a)) / (1 - a)     # integral of r^2 above the bound
        above1 = C * (x ** -a - R ** -a) / a                 # integral of r above the bound
        loss.append(m * m / (x * (m - above1) + s2) / (m / x))   # effective events per point, against one event per point without excess
    gen = GEN * (.01 + .99 * x)
    print("bound x %-5.2f trial points %5.0f  excess %5.2f%%  generation %5.0f node-ms  effective events with weights, R = 10: %.2f, R = 100: %.2f   chain cost per effective event against today's unweighted %+.0f%% to %+.0f%%"
          % (x, TRIALS * x, 100 * e, gen, loss[0], loss[1], 100 * ((gen + REST) / (GEN + REST) / loss[0] - 1), 100 * ((gen + REST) / (GEN + REST) / loss[1] - 1)))
