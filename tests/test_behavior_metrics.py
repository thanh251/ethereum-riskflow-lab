from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from riskflow.experiment_store import ExperimentStore
from riskflow.metrics import behavior_detection
from riskflow.storage import write_json


class BehaviorMetricsTests(unittest.TestCase):
    def test_observed_roles_and_normal_false_positives(self):
        labels = {'a': 'relay', 'b': 'relay', 'c': 'disperse', 'd': 'normal',
                  'e': 'normal', 'unobserved': 'adaptive'}
        result = behavior_detection({'a', 'd', 'outside'}, labels, set('abcde'))
        self.assertEqual(result['relay'], {'total': 2, 'detected': 1, 'missed': 1, 'recall': 0.5})
        self.assertEqual(result['disperse'], {'total': 1, 'detected': 0, 'missed': 1, 'recall': 0.0})
        self.assertEqual(result['normal'], {'total': 2, 'false_positives': 1, 'false_positive_rate': 0.5})
        self.assertEqual(result['adaptive']['total'], 0)
        self.assertIsNone(result['adaptive']['recall'])
        empty = behavior_detection(set(), labels, set())
        self.assertTrue(all(value['total'] == 0 for value in empty.values()))
        self.assertIsNone(empty['normal']['false_positive_rate'])

    def test_saved_breakdown_matches_counts_and_old_reports_still_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = ExperimentStore(Path(tmp))
            experiment = store.create({'agents': 60, 'steps': 24, 'calibration_seeds': [1],
                                       'evaluation_seeds': [2], 'intensities': [0]})
            for index, row in enumerate(experiment['report']['runs']):
                detail = store.run(experiment['id'], index)
                for detector, metrics in row['result']['detectors'].items():
                    groups = metrics['by_behavior']
                    self.assertEqual(groups, detail['behavior_breakdown'][detector])
                    self.assertEqual(sum(value['total'] for value in groups.values()), row['result']['observed_wallets'])
                    self.assertEqual(sum(value['detected'] for role, value in groups.items() if role != 'normal'), metrics['tp'])
                    self.assertEqual(sum(value['missed'] for role, value in groups.items() if role != 'normal'), metrics['fn'])
                    self.assertEqual(groups['normal']['false_positives'], metrics['fp'])
                    del metrics['by_behavior']  # Emulate a report created before this feature.
            write_json(store.root / experiment['id'] / 'report.json', experiment['report'])
            self.assertEqual(store.load(experiment['id']), experiment)
            detail = store.run(experiment['id'], 1)
            self.assertIn('relay', detail['behavior_breakdown']['rules'])
            self.assertNotIn('by_behavior', detail['row']['result']['detectors']['rules'])
            self.assertIn('python_source_sha256', detail['analysis_code'])


if __name__ == '__main__':
    unittest.main()
