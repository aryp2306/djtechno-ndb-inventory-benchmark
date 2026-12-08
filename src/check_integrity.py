"""Audit the inventory ledger after benchmark (one target and one initialized dataset)."""
import argparse,json
from db_common import connect

def check(port):
    con=connect(port,'supplylab')
    with con.cursor() as cur:
        cur.execute('SELECT COUNT(*), MIN(quantity) FROM inventory');size,smallest=cur.fetchone()
        cur.execute('SELECT COUNT(*), COALESCE(SUM(quantity),0) FROM order_txn');orders,units_sold=cur.fetchone()
        cur.execute('SELECT COUNT(*), COALESCE(SUM(delta_qty),0) FROM stock_event');events,restock_units=cur.fetchone()
        cur.execute('SELECT COALESCE(SUM(quantity),0) FROM inventory');stock_now=cur.fetchone()[0]
        # Compare against seed manifest original starting quantities, not merely stock>=0.
    con.close()
    return dict(port=port,inventory_rows=size,minimum_stock=smallest,orders=orders,units_sold=int(units_sold),
                stock_events=events,restocked=int(restock_units),ending_stock=int(stock_now))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--target',choices=['baseline','ndb'],required=True);args=a.parse_args()
    from pathlib import Path
    import csv
    results=check(3306 if args.target=='baseline' else 3307)
    with Path('artifacts/dataset/inventory.csv').open() as f:
        initial=sum(int(r['quantity']) for r in csv.DictReader(f))
    expected=initial+results['restocked']-results['units_sold']
    results.update(initial_stock=initial,expected_ending_stock=expected,balanced=(expected==results['ending_stock']),
                   no_negative_stock=results['minimum_stock']>=0)
    print(json.dumps(results,indent=2))
    if not results['balanced'] or not results['no_negative_stock']:raise SystemExit('INTEGRITY CHECK FAILED')
