"""Workload benchmark with per-operation raw event log; no simulated benchmark numbers.

Use separate runs per scenario. SQL-node failover mode is application-level retry,
not a native automatic SQL-node failover feature of NDB Cluster.
"""
import argparse,csv,datetime as dt,json,random,threading,time,uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from db_common import connect

FIELDS=['timestamp_utc','scenario','target','run','worker','op','request_id','success','latency_ms','port','error']

def percentile(nums,q):
    if not nums:return None
    nums=sorted(nums);position=(len(nums)-1)*(q/100);i=int(position);f=position-i
    return round(nums[i]*(1-f)+nums[min(i+1,len(nums)-1)]*f,3)

def transact(con,op,b,p,rid,oid):
    try:
        with con.cursor() as c:
            c.execute('USE supplylab')
            if op=='read':
                c.execute('SELECT quantity FROM inventory WHERE branch_id=%s AND product_id=%s',(b,p))
                row=c.fetchone()
                if row is None: raise RuntimeError('missing inventory row')
            else:
                is_sale=op=='order';table='order_txn' if is_sale else 'stock_event'
                field='quantity' if is_sale else 'delta_qty'
                c.execute(f'INSERT INTO {table} ({"order_id" if is_sale else "event_id"},request_id,branch_id,product_id,{field}) VALUES (%s,%s,%s,%s,%s)',
                          (oid,rid,b,p,1))
                if is_sale:
                    c.execute('UPDATE inventory SET quantity=quantity-1 WHERE branch_id=%s AND product_id=%s AND quantity>=1',(b,p))
                else:
                    c.execute('UPDATE inventory SET quantity=quantity+1 WHERE branch_id=%s AND product_id=%s',(b,p))
                if c.rowcount!=1: raise RuntimeError('stock condition rejected')
        con.commit()
    except Exception:
        con.rollback();raise

def already_committed(con,op,rid):
    if op=='read':return False
    table='order_txn' if op=='order' else 'stock_event'
    try:
        with con.cursor() as c:
            c.execute(f'SELECT 1 FROM supplylab.{table} WHERE request_id=%s',(rid,))
            out=c.fetchone() is not None
        con.rollback();return out
    except Exception:
        try:con.rollback()
        except:pass
        return False

def worker(w,a,start,stop,out,lock,run_uuid):
    rng=random.Random(a.seed + w*7919 + a.run*131)
    ports=[3306] if a.target=='baseline' else [3307,3308]
    con=None;endpoint=ports[w%len(ports)]
    i=0
    while time.monotonic()<stop:
        x=rng.random();op='read' if x<0.7 else 'order' if x<0.9 else 'restock'
        b=rng.randint(1,a.branches);p=rng.randint(1,a.products)
        request_id=f'{run_uuid}-w{w}-i{i}';oid=(a.run+1)*10**11 + (w+1)*10**7+i
        t0=time.perf_counter();success=False;error=''
        for attempt in range(3 if a.failover else 1):
            try:
                if con is None:con=connect(endpoint,'supplylab')
                if attempt>0 and already_committed(con,op,request_id):
                    success=True;break
                transact(con,op,b,p,request_id,oid)
                success=True;break
            except Exception as exc:
                error=type(exc).__name__+': '+str(exc)[:130]
                try:
                    if con:con.close()
                except:pass
                con=None
                if a.failover and len(ports)>1:
                    endpoint=ports[(ports.index(endpoint)+1)%len(ports)]
                    time.sleep(0.03*(attempt+1))
        t1=time.perf_counter()
        # startup/warm-up records are not counted in final benchmark
        if t1>=start:
            event=[dt.datetime.now(dt.timezone.utc).isoformat(),a.scenario,a.target,a.run,w,op,request_id,
                   int(success),round((t1-t0)*1000,4),endpoint,error]
            with lock:out.append(event)
        i+=1
    if con:con.close()

def execute(a):
    a.output=Path(a.output);a.output.parent.mkdir(parents=True,exist_ok=True)
    run_uuid=uuid.uuid4().hex[:10]
    now=time.monotonic();start=now+a.warmup;stop=start+a.duration
    rows=[];lock=threading.Lock()
    with ThreadPoolExecutor(max_workers=a.workers) as executor:
        futures=[executor.submit(worker,w,a,start,stop,rows,lock,run_uuid) for w in range(a.workers)]
        for f in futures:f.result()
    with a.output.open('w',newline='',encoding='utf-8') as f:
        cw=csv.writer(f);cw.writerow(FIELDS);cw.writerows(rows)
    good=[float(r[8]) for r in rows if int(r[7])==1]
    summary={'scenario':a.scenario,'target':a.target,'run':a.run,'workers':a.workers,
             'planned_duration_sec':a.duration,'warmup_sec':a.warmup,'operations':len(rows),
             'successes':len(good),'failures':len(rows)-len(good),
             'availability_percent':round(100*len(good)/len(rows),3) if rows else None,
             'successful_throughput_ops_s':round(len(good)/a.duration,3),
             'latency_ms_p50':percentile(good,50),'latency_ms_p95':percentile(good,95),
             'latency_ms_p99':percentile(good,99),'raw_events':str(a.output),
             'note':'Observed end-to-end client-side data; no synthetic values substituted.'}
    a.output.with_suffix('.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2))
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--target',choices=['baseline','ndb'],required=True)
    p.add_argument('--scenario',default='normal');p.add_argument('--run',type=int,default=1)
    p.add_argument('--workers',type=int,default=4);p.add_argument('--warmup',type=float,default=5)
    p.add_argument('--duration',type=float,default=30);p.add_argument('--seed',type=int,default=20261024)
    p.add_argument('--branches',type=int,default=4);p.add_argument('--products',type=int,default=100)
    p.add_argument('--failover',action='store_true');p.add_argument('--output',default='artifacts/benchmark.csv')
    a=p.parse_args()
    if a.workers<1 or a.duration<=0 or a.warmup<0:raise ValueError('invalid run settings')
    execute(a)
