"""Cross-check the long, regrouped delivery pass against its recorded prefix."""
from collections import defaultdict
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys

from compare_delivery import load
from fresh_report import table


def inspect(root, trial):
    original, first=load(root,'63120471')
    extended, all_groups=load(root,trial)
    assert original['events']==1024 and extended['events']==5120
    assert len(first)==40 and len(all_groups)==200

    def groups(tag):
        folder=root/('p3-scale-'+tag)
        data=defaultdict(list)
        source={}
        for row in table(folder,'assignment.csv'):
            event=int(row['event'])
            key=(int(row['rank']),int(row['part']))
            assert event//1024==key[1]//10 and event not in source
            source[event]=(row['incident_mev'],row['roots'])
            data[key].append(event)
        return source, {tuple(events):key for key,events in data.items()}, table(folder,'mapping.csv')

    before,a,old=groups('63120471')
    after,b,new=groups(trial)
    assert old==new[:1024] and before=={i:after[i] for i in range(1024)}
    common=set(a)&set(b)
    # The final four groups are light only at the end of the *whole*
    # pass. Never compare order-dependent digests of unequal event lists.
    mismatch=[k for k in common if first[a[k]]!=all_groups[b[k]]]
    assert not mismatch
    fields=('ends','returns','births','records','cells')
    prefix={name:sum(value[j] for (_,part),value in all_groups.items() if part<10)
            for j,name in enumerate(fields)}
    assert prefix==original['totals'], (prefix,original['totals'])
    return dict(reference=original,trial=extended,matching_event_inputs=len(before),
                identical_group_membership_and_receipts=len(common),
                groups_with_different_membership=len(a)-len(common),prefix_totals=prefix)


if __name__=='__main__':
    with redirect_stdout(sys.stderr):
        data=inspect(Path(sys.argv[1]),sys.argv[2])
    print(json.dumps(data,indent=2))
