import unittest
from eda import analyze
class TestEDA(unittest.TestCase):
 def test_no_estimate(self): self.assertIsNone(analyze()['market_estimate'])
 def test_partial_cost(self): self.assertEqual(analyze()['bulk_partial_resource_cost_usd_sq'],'136.58')
 def test_bulk_savings(self): self.assertEqual(analyze()['bulk_savings_usd_reference_job'],'292.40')
 def test_sensitivity(self):
  rows=analyze()['sensitivity']; self.assertEqual(len(rows),9); self.assertEqual(rows[4]['modeled_components_usd_sq'],'196.58')
 def test_observations(self):
  r=analyze(); self.assertEqual(r['quote_rows'],0); self.assertEqual(r['shingle_providers'],2)
