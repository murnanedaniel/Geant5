"""Events whose stored summaries differ between two attempts at the same runs. unsorted_attempts.py <summary dir> <summary dir> <run>..."""
import sys
import pandas as pd
L = lambda d: pd.concat([pd.read_parquet("%s/run_%s.parquet" % (d, r)) for r in sys.argv[3:]]).set_index(["run", "gen_event"]).sort_index()
x, y = L(sys.argv[1]), L(sys.argv[2])
c = [k for k in x.columns if k != "event_id"]
d = ((x[c] != y[c]) & ~(x[c].isna() & y[c].isna())).any(axis=1)
n = x.event_id != y.event_id
print("%d events; %d with another position in the file; %d differ; %d of those at the same position" % (len(x), n.sum(), d.sum(), (d & ~n).sum()))
