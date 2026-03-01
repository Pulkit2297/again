import unittest

from test_helpers import load_module


engine = load_module("verification_engine_app", "apps/verification-engine/app.py")


class VerificationEngineTests(unittest.TestCase):
    def test_verified_and_insufficient_data_status(self) -> None:
        claims = [
            {
                "id": "c1",
                "claim_key": "earth_orbits_sun",
                "claim_type": "boolean",
                "value": True,
            }
        ]
        observations = [
            {
                "claim_id": "c1",
                "dataset_id": "nasa",
                "dataset_version": "v1",
                "endpoint": "x",
                "source_category": "science",
                "reliability_weight": 0.96,
                "normalized_observed_value": True,
                "match_type": "exact_or_alias",
            }
        ]
        steps = engine.verify_claim(claims[0], observations, 0.01)
        truth = engine.compute_truth_score(steps, observations)
        cov = engine.compute_coverage(steps)
        status = engine.classify_status(truth, cov)
        self.assertIn(status, {"verified", "uncertain"})
        self.assertGreater(cov, 0)

        empty_status = engine.classify_status(0.0, 0.0)
        self.assertEqual(empty_status, "insufficient_data")


if __name__ == "__main__":
    unittest.main()
