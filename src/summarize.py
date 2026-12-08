"""Aggregate genuine JSON benchmark summaries. Does not invent missing test runs."""
import argparse,csv,json,statistics
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--directory',default='artifacts');p.add_argument('--output',default='artifacts/results_summary.csv')
a=p.parse_args()
files=sorted(Path(a.directory).glob('benchmark_*.json'))
records=[]
for f in files:
    obj=json.loads(f.read_text())
    if not {'latency_ms_p95','target','scenario','successful_throughput_ops_s'}.issubset(obj):continue
    records.append(obj)
if not records:raise SystemExit('No actual benchmark JSON files found; refusing to make up results')
keys=['target','scenario','workers'];groups={}
for x in records:groups.setdefault(tuple(x.get(k) for k in keys),[]).append(x)
out=[]
for k,items in sorted(groups.items()):
    out.append(dict(zip(keys,k))|{'n_runs':len(items),
        'mean_p95_ms':round(statistics.mean(x['latency_ms_p95'] for x in items if x['latency_ms_p95'] is not None),3),
        'mean_throughput_ops_s':round(statistics.mean(x['successful_throughput_ops_s'] for x in items),3),
        'mean_availability_pct':round(statistics.mean(x['availability_percent'] for x in items if x['availability_percent'] is not None),3)})
with open(a.output,'w',newline='') as f:
    wr=csv.DictWriter(f,fieldnames=list(out[0]));wr.writeheader();wr.writerows(out)
print('Aggregated real observations:',len(records),'runs into',a.output)
