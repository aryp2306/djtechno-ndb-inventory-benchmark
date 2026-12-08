import csv,hashlib,tempfile,unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from generate_dataset import generate

class DatasetTests(unittest.TestCase):
    def test_determinism_and_row_counts(self):
        with tempfile.TemporaryDirectory() as a,tempfile.TemporaryDirectory() as b:
            x=generate(Path(a),4,100,20261024)
            y=generate(Path(b),4,100,20261024)
            self.assertEqual(x['files'],y['files'])
            self.assertEqual(x['files']['inventory.csv']['rows'],400)
            with (Path(a)/'inventory.csv').open() as f:rows=list(csv.DictReader(f))
            self.assertTrue(all(int(z['quantity'])>=300 for z in rows))
            self.assertEqual(len(set((z['branch_id'],z['product_id']) for z in rows)),400)
    def test_invalid_sizes(self):
        with tempfile.TemporaryDirectory() as a:
            with self.assertRaises(ValueError):generate(Path(a),0,12)
if __name__=='__main__':unittest.main()
