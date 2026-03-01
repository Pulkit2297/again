import os
from typing import Any

from eth_account import Account
from eth_account.messages import encode_defunct
from flask import Flask, jsonify, request
from pydantic import BaseModel, Field, ValidationError

from common_py.protocol_common import deterministic_hash

app = Flask(__name__)
PROVER_PRIVATE_KEY = os.getenv("PROVER_PRIVATE_KEY", "0x59c6995e998f97a5a0044966f094538df7f16553a3be5b07b1f08de3cf7f7dc6")
prover = Account.from_key(PROVER_PRIVATE_KEY)


class ProveRequest(BaseModel):
    request_id: str = Field(min_length=8)
    claim_hash: str = Field(min_length=32)
    dataset_registry_hash: str = Field(min_length=32)
    trace_hash: str = Field(min_length=32)
    result_hash: str = Field(min_length=32)
    truth_score: float = Field(ge=0, le=1)


class VerifyProofRequest(BaseModel):
    commitment: str
    signature: str
    prover_address: str


@app.get("/health")
def health() -> tuple[dict[str, str], int]:
    return {"status": "ok", "service": "zk-proof-service"}, 200


@app.post("/prove")
def prove() -> tuple[Any, int]:
    try:
        payload = ProveRequest.model_validate(request.get_json(force=True, silent=False))
    except ValidationError as exc:
        return jsonify({"error": "invalid payload", "details": exc.errors()}), 400

    public_inputs = {
        "claim_hash": payload.claim_hash,
        "dataset_registry_hash": payload.dataset_registry_hash,
        "trace_hash": payload.trace_hash,
        "result_hash": payload.result_hash,
        "truth_score": payload.truth_score,
    }
    commitment = deterministic_hash(public_inputs)
    signature = Account.sign_message(encode_defunct(text=commitment), private_key=PROVER_PRIVATE_KEY).signature.hex()

    return (
        jsonify(
            {
                "request_id": payload.request_id,
                "zk_system": "simulated-zkvm",
                "public_inputs": public_inputs,
                "commitment": commitment,
                "proof": {
                    "receipt": f"sim_receipt_{commitment[:24]}",
                    "signature": signature,
                    "prover_address": prover.address,
                },
            }
        ),
        200,
    )


@app.post("/verify")
def verify() -> tuple[Any, int]:
    try:
        payload = VerifyProofRequest.model_validate(request.get_json(force=True, silent=False))
    except ValidationError as exc:
        return jsonify({"error": "invalid payload", "details": exc.errors()}), 400

    recovered = Account.recover_message(encode_defunct(text=payload.commitment), signature=payload.signature)
    return jsonify({"valid": recovered.lower() == payload.prover_address.lower(), "recovered": recovered}), 200


if __name__ == "__main__":
    port = int(os.getenv("ZK_PROOF_SERVICE_PORT", "8084"))
    app.run(host="0.0.0.0", port=port)
