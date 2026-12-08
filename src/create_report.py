"""Generate an auditable CI experiment report only from measured benchmark files."""
from pathlib import Path
from datetime import datetime,timezone
import json,csv,hashlib,platform
base=Path('artifacts')
files=sorted(base.glob('benchmark_*.json'))
if not files: raise SystemExit('No benchmark evidence present')
rows=[]
for f in files:
    r=json.loads(f.read_text());r['file']=str(f)
    if r.get('operations',0)<1: raise SystemExit(f'Empty benchmark: {f}')
    rows.append(r)
failed=[str(p) for p in base.glob('integrity_*.json') if not (lambda d:d.get('balanced') is True and d.get('no_negative_stock') is True)(json.loads(p.read_text()))]
if failed: raise SystemExit(f'Integrity failures: {failed}')
manifest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in base.glob('*') if p.is_file() and p.name!='checksums.json'}
(base/'checksums.json').write_text(json.dumps(manifest,indent=2))
report=['# MySQL NDB / InnoDB reproducible smoke experiment',
        '',f'Generated (UTC): {datetime.now(timezone.utc).isoformat()}',
        '', '**This is an ephemeral single-host GitHub Actions runner experiment, NOT an inter-island WAN test, NOT a production throughput benchmark, and NOT a publication-ready claim.**',
        '',f'Completed benchmark runs: {len(rows)}',
        'Integrity checks: passed (see integrity_*.json).',
        'Raw request logs, run-level JSON, cluster topology and failure timeline are retained in this artifact directory.',
        '','|Target|Scenario|Workers|Run|Successes|Failures|Throughput (ops/s)|p50 (ms)|p95 (ms)|p99 (ms)|',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|']
for x in rows:
    report.append('|{}|{}|{}|{}|{}|{}|{}|{}|{}|{}|'.format(x['target'],x['scenario'],x['workers'],x['run'],x['successes'],x['failures'],x['successful_throughput_ops_s'],x['latency_ms_p50'],x['latency_ms_p95'],x['latency_ms_p99']))
(base/'EXPERIMENT_REPORT.md').write_text('\n'.join(report)+'\n')
print('\n'.join(report))
