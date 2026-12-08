import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from benchmark import percentile
class PercentileTest(unittest.TestCase):
    def test_order_and_interpolation(self):
        self.assertEqual(percentile([5,1,2,4,3],50),3)
        self.assertEqual(percentile([1,2,3,4,5],95),4.8)
        self.assertIsNone(percentile([],99))
if __name__=='__main__': unittest.main()
