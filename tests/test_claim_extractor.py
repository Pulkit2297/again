import unittest

from test_helpers import load_module


extractor = load_module("claim_extractor_app", "apps/claim-extractor/app.py")


class ClaimExtractorTests(unittest.TestCase):
    def test_alias_and_pattern_normalization(self) -> None:
        claim = extractor.parse_structured("Earth revolves around sun was true.")
        self.assertEqual(claim["subject"], "earth")
        self.assertEqual(claim["metric"], "orbits_sun")
        self.assertEqual(claim["value"], True)
        self.assertIn("earth_orbits_sun", claim["candidate_keys"])

    def test_year_and_numeric_key(self) -> None:
        claim = extractor.parse_structured("India population is 1428627663 in 2023")
        self.assertEqual(claim["claim_type"], "numeric")
        self.assertEqual(claim["year"], 2023)
        self.assertIn("india_population_2023", claim["candidate_keys"])


if __name__ == "__main__":
    unittest.main()
