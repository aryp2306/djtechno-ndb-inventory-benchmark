"""Initialize identical table layouts; differences only storage engine and endpoint."""
import argparse,csv,json
from pathlib import Path
from db_common import connect

SCHEMA='supplylab'
TABLES=[
  "CREATE TABLE branch (branch_id INT PRIMARY KEY, branch_name VARCHAR(50) NOT NULL) ENGINE={engine}",
  "CREATE TABLE product (product_id INT PRIMARY KEY, sku VARCHAR(40) NOT NULL UNIQUE, category VARCHAR(40) NOT NULL) ENGINE={engine}",
  "CREATE TABLE inventory (branch_id INT NOT NULL, product_id INT NOT NULL, quantity INT NOT NULL, PRIMARY KEY(branch_id,product_id)) ENGINE={engine}",
  "CREATE TABLE order_txn (order_id BIGINT PRIMARY KEY, request_id VARCHAR(64) NOT NULL UNIQUE, branch_id INT NOT NULL, product_id INT NOT NULL, quantity INT NOT NULL) ENGINE={engine}",
  "CREATE TABLE stock_event (event_id BIGINT PRIMARY KEY, request_id VARCHAR(64) NOT NULL UNIQUE, branch_id INT NOT NULL, product_id INT NOT NULL, delta_qty INT NOT NULL) ENGINE={engine}",
]

def load_csv(path):
    with (path).open(newline='',encoding='utf-8') as f:return list(csv.DictReader(f))

def initialize(port, engine, dataset):
    con=connect(port)
    try:
        with con.cursor() as c:
            c.execute('CREATE DATABASE IF NOT EXISTS supplylab')
            c.execute('USE supplylab')
            # Destroys old lab data; explicit reset is by design and documented.
            for name in ('stock_event','order_txn','inventory','product','branch'):
                c.execute(f'DROP TABLE IF EXISTS {name}')
            for table in TABLES:c.execute(table.format(engine=engine))
            for table,cols in [('branch','branch_id,branch_name'),('product','product_id,sku,category'),('inventory','branch_id,product_id,quantity')]:
                rows=load_csv(dataset/({'branch':'branches.csv','product':'products.csv','inventory':'inventory.csv'}[table]))
                values=[[int(v) if k in ('branch_id','product_id','quantity') else v for k,v in r.items()] for r in rows]
                ph=','.join(['%s']*len(values[0]))
                c.executemany(f'INSERT INTO {table} ({cols}) VALUES ({ph})',values)
            con.commit()
            c.execute("SELECT table_name,engine FROM information_schema.tables WHERE table_schema='supplylab' ORDER BY table_name")
            found={a.upper():b.upper() for a,b in c.fetchall()}
            if len(found)!=5 or any(x!=engine.upper() for x in found.values()):
                raise RuntimeError(f'Engine mismatch: expected {engine}, got {found}')
            print(json.dumps({'port':port,'actual_engines':found,'dataset':str(dataset)},indent=2))
    finally:con.close()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--target',choices=['baseline','ndb'],required=True)
    p.add_argument('--dataset',default='artifacts/dataset');a=p.parse_args()
    initialize(3306 if a.target=='baseline' else 3307,'InnoDB' if a.target=='baseline' else 'NDBCLUSTER',Path(a.dataset))
