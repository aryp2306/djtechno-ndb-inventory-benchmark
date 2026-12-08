"""NDB smoke test: assert that both SQL endpoints see the same NDB data/engine."""
import json
from db_common import connect
out={}
for port in (3307,3308):
    con=connect(port,'supplylab')
    try:
        with con.cursor() as c:
            c.execute("SELECT engine FROM information_schema.tables WHERE table_schema='supplylab' AND table_name='inventory'")
            engine=c.fetchone()[0]
            c.execute('SELECT COUNT(*),SUM(quantity) FROM inventory')
            rows,total=c.fetchone()
            c.execute('SELECT VERSION()')
            version=c.fetchone()[0]
        out[port]={'engine':engine,'rows':rows,'total_quantity':int(total),'server_version':version}
    finally:
        con.close()
assert all(x['engine'].upper() == 'NDBCLUSTER' for x in out.values()),out
assert out[3307]['rows']==out[3308]['rows']==400,out
assert out[3307]['total_quantity']==out[3308]['total_quantity'],out
print(json.dumps(out,indent=2))
