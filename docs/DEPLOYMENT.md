# Contracts and Local Deployment Guide

Local-only workflow (no public network deployment required).

## Compile and Test

```bash
cd contracts
npm install
npx hardhat compile
npx hardhat test
```

## Start Local Chain

```bash
npx hardhat node
```

## Deploy to Local Hardhat Node

In another terminal:

```bash
cd contracts
npx hardhat run scripts/deploy-local.js --network localhost
```

Deploys only `VerificationContract`.

## Contract Purpose

- Accepts claim hash + result hash + zk commitment
- Verifies proof signer (`PROVER_ROLE`)
- Stores immutable verification record
- Emits `Verified` event for public attestation

## Optional Polygon Testnet Later

If needed later, set `RPC_URL`, `VERIFICATION_CONTRACT_ADDRESS`, and `SERVER_SIGNER_PRIVATE_KEY` for Polygon submission from `blockchain-service`.
