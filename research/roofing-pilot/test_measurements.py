import unittest
from decimal import Decimal
from measurements import *

class MeasurementTests(unittest.TestCase):
    def test_sq(self): self.assertEqual(squares(2000),20)
    def test_pitch(self): self.assertAlmostEqual(float(sloped_area(1000,6)),1118.03398875)
    def test_flat(self): self.assertEqual(sloped_area(1000,0),1000)
    def test_bundle_nominal(self): self.assertEqual(purchase_bundles(2000,'.1',100,3),66)
    def test_bundle_actual(self): self.assertEqual(purchase_bundles(2000,'.1','98.4',3),68)
    def test_yield(self): self.assertEqual(effective_yield(2,'.25'),Decimal('1.50'))
    def test_hours(self): self.assertEqual(labor_hours(20,2),10)
    def test_cost(self): self.assertEqual(resource_cost(100,20,60,2),150)
    def test_invalid(self):
        for fn,args in [(squares,(-1,)),(effective_yield,(2,1)),(purchase_bundles,(10,0,0,3)),(resource_cost,(100,20,60,0)),(squares,('NaN',))]:
            with self.assertRaises(ValueError): fn(*args)

if __name__=='__main__': unittest.main()
