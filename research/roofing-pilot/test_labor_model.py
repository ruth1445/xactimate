import unittest
from decimal import Decimal as D
from labor_model import payroll_scenario_2026, allocated_labor_rate, pooled_yield, fit_shared_rate, experiment

class LaborModelTests(unittest.TestCase):
    def test_tax(self):
        self.assertEqual(payroll_scenario_2026(56100,'.02','.006'),{'social_security':D('3478.2'),'medicare':D('813.45'),'futa':D(42),'md_ui':D(170)})
    def test_caps(self):
        x=payroll_scenario_2026(200000,'.02','.06')
        self.assertEqual(x['social_security'],D('11439')); self.assertEqual(x['medicare'],D(2900)); self.assertEqual(x['futa'],D(420))
    def test_allocation(self):
        self.assertEqual(allocated_labor_rate(100,20,30,40,50,10),24)
    def test_pooled(self):
        self.assertEqual(pooled_yield([(20,30,10),(10,8,2)]),D('.6'))
    def test_fit(self):
        self.assertEqual(fit_shared_rate([(20,1200),(30,1800)])['ratio'],60)
        self.assertEqual(fit_shared_rate([(20,1200),(30,1800)])['ols_origin'],60)
    def test_guard(self):
        for fn,args in [(pooled_yield,([],)),(fit_shared_rate,([],)),(allocated_labor_rate,(1,2,3,4,5,0)),(payroll_scenario_2026,(100,'.2','.006')),(pooled_yield,([(1,1,-1)],))]:
            with self.assertRaises(ValueError): fn(*args)
    def test_no_calibration(self):
        self.assertIsNone(experiment()['calibrated_local_rate']); self.assertIsNone(experiment()['calibrated_local_yield'])
