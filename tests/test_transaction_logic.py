"""SQLite LOGIC-ONLY unit test; explicitly NOT NDB Cluster benchmarking."""
import random, sqlite3, unittest
class TransactionLogicTests(unittest.TestCase):
    def test_1000_transactions_and_conservation(self):
        conn=sqlite3.connect(':memory:')
        conn.execute('CREATE TABLE inventory(branch INT, product INT, quantity INT, PRIMARY KEY(branch,product))')
        conn.execute('CREATE TABLE journal(request_id TEXT PRIMARY KEY, kind TEXT, delta INT)')
        for b in range(1,5):
            for p in range(1,101):conn.execute('INSERT INTO inventory VALUES (?,?,?)',(b,p,500))
        initial=conn.execute('SELECT SUM(quantity) FROM inventory').fetchone()[0]
        rng=random.Random(20261024);delta=0
        for i in range(1000):
            b=rng.randint(1,4);p=rng.randint(1,100);sale=(rng.random()<0.7)
            d=-1 if sale else 1
            with conn:
                # Correctness test: atomic, conditional update and unique event identity
                x=conn.execute('UPDATE inventory SET quantity=quantity+? WHERE branch=? AND product=? AND quantity+?>=0',(d,b,p,d))
                self.assertEqual(x.rowcount,1)
                conn.execute('INSERT INTO journal VALUES (?,?,?)',(f'req-{i}','order' if sale else 'restock',d))
            delta+=d
        ending=conn.execute('SELECT SUM(quantity) FROM inventory').fetchone()[0]
        self.assertEqual(ending,initial+delta)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM journal').fetchone()[0],1000)
        self.assertGreaterEqual(conn.execute('SELECT MIN(quantity) FROM inventory').fetchone()[0],0)
        with self.assertRaises(sqlite3.IntegrityError):
            with conn:conn.execute('INSERT INTO journal VALUES (?,?,?)',('req-0','order',-1))
        conn.close()
if __name__=='__main__':unittest.main()
