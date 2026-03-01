import os
from typing import Any

from eth_account import Account
from eth_account.messages import encode_defunct
from flask import Flask, jsonify, request
from pydantic import BaseModel, Field, ValidationError
from web3 import Web3

from common_py.protocol_common import deterministic_hash

app = Flask(__name__)

RPC_URL = os.getenv("RPC_URL", "")
LOCAL_CHAIN_MODE = os.getenv("LOCAL_CHAIN_MODE", "true").lower() == "true"
VERIFICATION_CONTRACT_ADDRESS = os.getenv("VERIFICATION_CONTRACT_ADDRESS", "0x0000000000000000000000000000000000000000")
SERVER_SIGNER_PRIVATE_KEY = os.getenv(
    "SERVER_SIGNER_PRIVATE_KEY",
    "0x59c6995e998f97a5a0044966f094538df7f16553a3be5b07b1f08de3cf7f7dc6",
)
POLYGONSCAN_BASE = "https://amoy.polygonscan.com/tx/"

w3 = Web3(Web3.HTTPProvider(RPC_URL)) if RPC_URL else None
server_signer = Account.from_key(SERVER_SIGNER_PRIVATE_KEY)

VERIFICATION_ABI = [
    {
        "inputs": [
            {"internalType": "bytes32", "name": "claimHash", "type": "bytes32"},
            {"internalType": "bytes32", "name": "resultHash", "type": "bytes32"},
            {"internalType": "bytes32", "name": "commitment", "type": "bytes32"},
            {"internalType": "uint16", "name": "truthScoreBps", "type": "uint16"},
            {"internalType": "bytes", "name": "signature", "type": "bytes"},
        ],
        "name": "submitVerification",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    }
]


class SubmitRequest(BaseModel):
    request_id: str = Field(min_length=8)
    claim_hash: str = Field(min_length=32)
    result_hash: str = Field(min_length=32)
    commitment: str = Field(min_length=32)
    truth_score: float = Field(ge=0, le=1)
    proof_signature: str = Field(min_length=20)
    prover_address: str = Field(min_length=20)


def to_bytes32(hex_or_text: str) -> bytes:
    raw = hex_or_text[2:] if hex_or_text.startswith("0x") else hex_or_text
    return Web3.to_bytes(hexstr=f"0x{raw}")[:32].ljust(32, b"\x00")


@app.get("/health")
def health() -> tuple[dict[str, str], int]:
    return {"status": "ok", "service": "blockchain-service"}, 200


@app.post("/submit")
def submit() -> tuple[Any, int]:
    try:
        payload = SubmitRequest.model_validate(request.get_json(force=True, silent=False))
    except ValidationError as exc:
        return jsonify({"error": "invalid payload", "details": exc.errors()}), 400

    recovered = Account.recover_message(encode_defunct(text=payload.commitment), signature=payload.proof_signature)
    if recovered.lower() != payload.prover_address.lower():
        return jsonify({"error": "invalid proof signature"}), 400

    truth_score_bps = int(payload.truth_score * 10000)
    if LOCAL_CHAIN_MODE or not RPC_URL or VERIFICATION_CONTRACT_ADDRESS.endswith("0000"):
        tx_hash = deterministic_hash(
            {
                "request_id": payload.request_id,
                "claim_hash": payload.claim_hash,
                "result_hash": payload.result_hash,
                "commitment": payload.commitment,
                "truth_score_bps": truth_score_bps,
                "server_signer": server_signer.address,
            }
        )
        return (
            jsonify(
                {
                    "mode": "local-simulated",
                    "tx_hash": f"0x{tx_hash}",
                    "polygonscan_url": None,
                    "contract_address": VERIFICATION_CONTRACT_ADDRESS,
                    "server_signer": server_signer.address,
                }
            ),
            200,
        )

    contract = w3.eth.contract(address=Web3.to_checksum_address(VERIFICATION_CONTRACT_ADDRESS), abi=VERIFICATION_ABI)
    nonce = w3.eth.get_transaction_count(server_signer.address)
    tx = contract.functions.submitVerification(
        to_bytes32(payload.claim_hash),
        to_bytes32(payload.result_hash),
        to_bytes32(payload.commitment),
        truth_score_bps,
        bytes.fromhex(payload.proof_signature[2:]),
    ).build_transaction(
        {
            "from": server_signer.address,
            "nonce": nonce,
            "gas": 500000,
            "gasPrice": w3.eth.gas_price,
            "chainId": w3.eth.chain_id,
        }
    )
    signed = w3.eth.account.sign_transaction(tx, private_key=SERVER_SIGNER_PRIVATE_KEY)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction).hex()

    return (
        jsonify(
            {
                "mode": "polygon",
                "tx_hash": tx_hash,
                "polygonscan_url": f"{POLYGONSCAN_BASE}{tx_hash}",
                "contract_address": VERIFICATION_CONTRACT_ADDRESS,
                "server_signer": server_signer.address,
            }
        ),
        200,
    )


@app.post("/proof/compat")
def proof_compat() -> tuple[Any, int]:
    payload = request.get_json(force=True, silent=False)
    return (
        jsonify(
            {
                "claim_hash_bytes32": f"0x{payload.get('claim_hash', '')}",
                "result_hash_bytes32": f"0x{payload.get('result_hash', '')}",
                "commitment_bytes32": f"0x{payload.get('commitment', '')}",
                "signature_bytes": payload.get("proof_signature", ""),
            }
        ),
        200,
    )


if __name__ == "__main__":
    port = int(os.getenv("BLOCKCHAIN_SERVICE_PORT", "8085"))
    app.run(host="0.0.0.0", port=port)
