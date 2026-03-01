# Deterministic Fact Verification Protocol (Option B)

Production-grade, modular, full-stack verification protocol using:
- AI-assisted claim extraction only
- Deterministic dataset-backed verification only
- zk integrity proof generation
- Polygon-compatible on-chain attestation via server-side signer

No wallet connection is used in the frontend.
No token, staking, or governance logic is included.

## Architecture

`apps/api-gateway`
- Claim intake and orchestration
- Rate limiting and validation
- Audit log persistence

`apps/claim-extractor`
- Extracts structured claims:
  - `subject`
  - `metric`
  - `value`
  - `year`
- Produces deterministic `claim_hash`

`apps/dataset-connector`
- Dataset registry with:
  - `dataset_id`
  - `version`
  - `endpoint`
  - `reliability_weight`
- Normalizes multi-dataset observations per claim
- Adapter-based connectors for:
  - World Bank
  - IMF (extensible hook)
  - WHO (extensible hook)
  - NASA facts
- Deterministic snapshot + optional live fetch merge (`ALLOW_LIVE_DATASETS=true`)
- Caches dataset query results

`datasets/library`
- Multi-domain deterministic dataset packs are preloaded in local mode:
  - demographics (World Bank)
  - macroeconomics (IMF)
  - health (WHO)
  - climate (NOAA)
  - energy (IEA)
  - education (UNESCO)
  - technology (ITU)
  - agriculture (FAO)
  - labor (ILO)
  - science/geography reference facts

`apps/verification-engine`
- Pure deterministic comparison and scoring
- Numeric tolerance handling
- Claim-type weighted policy + match-quality factors
- Contradiction penalty + coverage score
- Explicit `insufficient_data` classification
- Deterministic `result_hash` and `trace_hash`

`apps/zk-proof-service`
- Simulated zk receipt generation over:
  - claim hash
  - dataset registry hash
  - scoring trace hash
  - result hash
  - truth score

`apps/blockchain-service`
- Verifies proof signature
- Uses server-side signer (`SERVER_SIGNER_PRIVATE_KEY`)
- Submits to `VerificationContract` (or local simulation)

`contracts/contracts/VerificationContract.sol`
- Verifies prover signature over commitment
- Stores `claimHash + resultHash + commitment + truthScore`
- Emits `Verified` event

`apps/frontend`
- Verification dashboard only:
  - claim input
  - progress indicator
  - dataset comparison
  - truth score chart
  - zk proof status
  - on-chain badge + Polygonscan link

## Local Run

1. `cp .env.example .env`
2. `docker compose up --build`
3. Open `http://localhost:5173`

To enable live adapter fetch overlays during local execution:
- set `ALLOW_LIVE_DATASETS=true` for `dataset-connector`

## Contract Test

```bash
cd contracts
npm install
npx hardhat test
```

## Backend Tests

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

## Option B Guarantees

- No AI-to-AI truth judgment
- No voting/human validation in verification path
- Truth decided only by deterministic dataset comparisons
- Blockchain used only for proof verification and public attestation

## AI Fact Analysis Module

Added deterministic AI-assisted flow (without changing core verification):
- Frontend tab: `AI Fact Analysis`
- API route: `POST /api/ai-verify`
- Gateway services:
  - `apps/api-gateway/services/ai_service.py` (LLM answer generation)
  - `apps/api-gateway/services/claim_extractor.py` (atomic-claim extraction as strict JSON)
- Flow: `User Question -> AI Answer -> Atomic Claims -> Existing Deterministic Dataset Verification -> zk Proof -> On-chain Attestation`

Required env vars:
- `GEMINI_API_KEY` (or `GOOGLE_API_KEY`)
- `AI_MODEL` (default `gemini-2.5-flash`)
- AI_TIMEOUT_SECONDS (default 30)
- AI_MODEL_FALLBACKS (comma-separated model fallback chain)


