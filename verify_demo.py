"""Independent arithmetic checks only. Run with Python 3 without -O."""
import json
from pathlib import Path

data=json.loads(Path(__file__).with_name('DEMO_WEDDING.json').read_text())
def minute(t):
    h,m=map(int,t.split(':'))
    return 60*h+m
items={v['id']:v for v in data['items']}
changes=data['changes']
for updated in (False,True):
    raw=data['expectedStarts'] if updated else {k:v['baseline'] for k,v in items.items() if v['baseline']}
    starts={k:minute(t) for k,t in raw.items()}
    ends={k:s+items[k]['minutes'] for k,s in starts.items()}
    if updated:
        assert set(starts)==set(items)
        ends[data['active']]=minute(data['now'])+changes['remainingMinutes']
        assert ends[changes['insert']]<=starts[changes['before']]
        assert starts['dance']-ends['cake']==5
    for k,s in starts.items():
        a=items[k]
        if a['fixed'] or k==data['active']:
            assert s==minute(a['baseline'])
        assert ends[k]<=minute(data['end'])
        assert all(ends[p]<=s for p in a['after'])
        for j in starts:
            if j!=k and set(a['resources']).intersection(items[j]['resources']):
                assert ends[j]<=s or ends[k]<=starts[j],(j,k)
    print('Revised' if updated else 'Baseline','valid')
b=data['blockedVariant']
u,v=b['edge']
earliest=ends['shoot']+items[u]['minutes']+b['lagMinutes']
assert earliest-starts[v]==5
print('Blocked variant misses dinner by 5 minutes')
