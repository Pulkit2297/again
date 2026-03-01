import json
import os

import requests


def main() -> None:
    zk_url = os.getenv("ZK_PROOF_SERVICE_URL", "http://localhost:8084")
    payload = {
        "request_id": "00000000-0000-0000-0000-000000000001",
        "claim_hash": "abc123" * 10,
        "dataset_registry_hash": "def456" * 10,
        "trace_hash": "789abc" * 10,
        "result_hash": "fed321" * 10,
        "truth_score": 0.84,
    }
    response = requests.post(f"{zk_url}/prove", json=payload, timeout=15)
    response.raise_for_status()
    print(json.dumps(response.json(), indent=2))


if __name__ == "__main__":
    main()
