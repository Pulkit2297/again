import unittest

from test_helpers import load_module


gateway = load_module("api_gateway_app", "apps/api-gateway/app.py")


class ApiGatewayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = gateway.app.test_client()

    def test_verify_orchestration_response_shape(self) -> None:
        def fake_call_json(method: str, url: str, payload: dict, headers=None):  # noqa: ANN001
            if url.endswith("/extract"):
                return {
                    "claim_hash": "a" * 64,
                    "claims": [{"id": "c1", "claim_key": "earth_orbits_sun", "claim_type": "boolean", "value": True}],
                }
            if url.endswith("/datasets/active"):
                return {"datasets": [{"dataset_id": "nasa", "version": "v1", "data": {"records": {}}}], "dataset_registry_hash": "b" * 64}
            if url.endswith("/datasets/query"):
                return {
                    "observations": [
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
                }
            if "8082/verify" in url:
                return {
                    "truth_score": 0.9,
                    "confidence": 1.0,
                    "coverage": 1.0,
                    "verification_status": "verified",
                    "steps": [],
                    "result_hash": "c" * 64,
                    "trace_hash": "d" * 64,
                }
            if url.endswith("/prove"):
                return {"commitment": "e" * 64, "proof": {"signature": "0x11", "prover_address": "0xabc"}}
            if url.endswith("/submit"):
                return {"tx_hash": "0x123", "polygonscan_url": None}
            raise AssertionError(f"Unexpected URL: {url}")

        original_call_json = gateway.call_json
        original_audit = gateway.audit
        original_cache_setex = gateway.cache_setex
        gateway.call_json = fake_call_json
        gateway.audit = lambda *args, **kwargs: None
        gateway.cache_setex = lambda *args, **kwargs: None
        gateway.USE_LOCAL_FALLBACK = True
        gateway.local_verification_requests.clear()

        try:
            resp = self.client.post("/api/v1/verify", json={"claim_text": "earth orbits sun is true"})
            self.assertEqual(resp.status_code, 200)
            body = resp.get_json()
            self.assertEqual(body["verification_status"], "verified")
            self.assertEqual(body["coverage"], 1.0)
            self.assertEqual(body["claim_hash"], "a" * 64)
            self.assertEqual(body["result_hash"], "c" * 64)
        finally:
            gateway.call_json = original_call_json
            gateway.audit = original_audit
            gateway.cache_setex = original_cache_setex


if __name__ == "__main__":
    unittest.main()
