import sys
import unittest
from pathlib import Path

from test_helpers import load_module


APP_DIR = Path(__file__).resolve().parents[1] / "apps" / "dataset-connector"
sys.path.insert(0, str(APP_DIR))
connector = load_module("dataset_connector_app", "apps/dataset-connector/app.py")


class DatasetConnectorTests(unittest.TestCase):
    def test_observe_claim_uses_candidate_key(self) -> None:
        dataset = {
            "dataset_id": "nasa_planetary",
            "version": "v1",
            "endpoint": "x",
            "source_category": "science",
            "reliability_weight": 0.9,
            "data": {"records": {"earth_orbits_sun": True}},
        }
        claim = {
            "id": "c1",
            "claim_key": "earth_revolves_around_sun",
            "candidate_keys": ["earth_revolves_around_sun", "earth_orbits_sun"],
        }
        obs = connector.observe_claim(dataset, claim)
        self.assertEqual(obs["observed_value"], True)
        self.assertEqual(obs["matched_record_key"], "earth_orbits_sun")
        self.assertEqual(obs["match_type"], "exact_or_alias")

    def test_normalized_key_match(self) -> None:
        dataset = {
            "dataset_id": "wb",
            "version": "v1",
            "endpoint": "x",
            "source_category": "gov",
            "reliability_weight": 0.9,
            "data": {"records": {"india-population-2023": 1}},
        }
        claim = {
            "id": "c2",
            "claim_key": "india_population_2023",
            "candidate_keys": ["india_population_2023"],
        }
        obs = connector.observe_claim(dataset, claim)
        self.assertEqual(obs["observed_value"], 1)
        self.assertEqual(obs["match_type"], "normalized")


if __name__ == "__main__":
    unittest.main()
