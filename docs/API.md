# API Reference

## API Gateway

### `POST /api/v1/verify`

Request:

```json
{
  "claim_text": "india population is 1428627663 in 2023"
}
```

Response includes:

- `request_id`
- `claim_hash`
- `dataset_registry_hash`
- `truth_score`
- `confidence`
- `result_hash`
- `verification_steps`
- `zk_proof`
- `onchain`

### `GET /api/v1/audit/{request_id}`

Requires header `x-role: admin`.

### `GET /api/v1/metrics`

Returns total verification count.

## Claim Extractor

### `POST /extract`

Input claim text, output normalized atomic claims + `claim_hash`.

## Dataset Connector

### `GET /datasets/active`

Returns active versioned datasets + deterministic `dataset_registry_hash`.

### `POST /datasets/query`

Request:

```json
{
  "claims": [{ "id": "...", "claim_key": "india_population_2023" }]
}
```

Returns normalized multi-dataset observations for deterministic verification.
Connector applies deterministic adapter resolution with optional live fetch when `ALLOW_LIVE_DATASETS=true`.

### `POST /datasets/register`

Requires:

- `x-service-api-key`
- `x-role` in `admin|provider`

## Verification Engine

### `POST /verify`

Deterministic scoring endpoint with numeric tolerance support.
Consumes structured claims + dataset observations.
Returns:
- `truth_score`
- `confidence`
- `coverage`
- `verification_status` (`verified|uncertain|likely_false|insufficient_data`)
- `result_hash`

## ZK Proof Service

### `POST /prove`

Generates simulated zk artifact and signer proof commitment.

### `POST /verify`

Verifies proof signature against commitment.

## Blockchain Service

### `POST /submit`

Verifies prover signature and submits attestation using server-side signer.

### `POST /proof/compat`

Returns contract-compatible `bytes32` encoding payload.
