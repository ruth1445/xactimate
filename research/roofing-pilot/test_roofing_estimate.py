import copy
import json
import unittest
from decimal import Decimal as D
from roofing_estimate import ROOT, estimate, gable_geometry

class RoofingEstimateTests(unittest.TestCase):
    def setUp(self):
        self.job=json.loads((ROOT/'sample_roof_job.json').read_text())
    def test_geometry(self):
        self.assertEqual(gable_geometry(40,25),{'surface_sq':20,'eave_lf':80,'rake_lf':100,'ridge_lf':40})
    def test_totals(self):
        r=estimate(self.job)
        self.assertEqual(len(r['lines']),11)
        self.assertEqual(r['direct_subtotal'],sum(l['total'] for l in r['lines']))
        self.assertEqual(r['material_tax'],(r['material_subtotal']*D('.06')).quantize(D('.01')))
        self.assertEqual(r['total'],r['direct_subtotal']+r['material_tax']+r['overhead']+r['profit'])
    def test_missing_rate(self):
        del self.job['rates']['RFG-001']
        with self.assertRaises(ValueError): estimate(self.job)
    def test_missing_quantity(self):
        del self.job['quantities']['deck_replace_sf']
        with self.assertRaises(ValueError): estimate(self.job)
    def test_overlapping_underlay(self):
        self.job['quantities']['underlay_install_sq']=20
        with self.assertRaises(ValueError): estimate(self.job)
        self.job['overlap_review_note']='Illustrative reviewed overlap'
        estimate(self.job)
    def test_vent_bound(self):
        self.job['quantities']['vent_lf']=41
        with self.assertRaises(ValueError): estimate(self.job)
    def test_fractional_count(self):
        self.job['quantities']['pipe_flashing_count']=1.5
        with self.assertRaises(ValueError): estimate(self.job)
    def test_double_surcharge(self):
        self.job['quantities'].update(steep_sq=20,high_sq=20)
        self.job['rates'].update({k:{'material':0,'labor':5,'equipment':0,'source':'fictional'} for k in ('RFG-012','RFG-013')})
        with self.assertRaises(ValueError): estimate(self.job)
    def test_negative(self):
        self.job['rates']['RFG-001']['material']=-1
        with self.assertRaises(ValueError): estimate(self.job)
    def test_markup_base(self):
        a=estimate(self.job); b=copy.deepcopy(self.job); b['markup_base']='direct'
        self.assertLess(estimate(b)['total'],a['total'])

if __name__=='__main__': unittest.main()
