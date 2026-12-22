import json,unittest
from pathlib import Path
from audit import warm,FEATURES,rank
class FiveTests(unittest.TestCase):
    def test_seed_dates(self):
        rows=json.loads(Path('seed.json').read_text())['rows']
        self.assertTrue(all(r['day']<r['end']<='2026-12-22' and len(r['x'])==13 for r in rows))
    def test_reproduction(self):
        model,meta=warm([],'2026-12-22')
        self.assertIsNone(model)
        self.assertEqual(meta['seed_n'],5721)
        self.assertLess(meta['candidate']['last_label'],meta['validation']['start'])
        self.assertEqual(meta['validation']['wins'],3)
        self.assertEqual(meta['test']['wins'],7)
        self.assertAlmostEqual(meta['test']['ridge'],.0558,places=4)
    def test_past(self):
        self.assertNotIn('candidate',warm([],'2022-01-01')[1])
