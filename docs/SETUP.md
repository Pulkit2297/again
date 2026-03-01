# Local Setup Guide

## Prerequisites

- Docker Desktop
- Node.js 20+ (for frontend/contracts local commands)

## Environment

```bash
cp .env.example .env
```

Keep `LOCAL_CHAIN_MODE=true` for laptop-only simulation.
Set:
- `PROVER_PRIVATE_KEY` for zk proof signer
- `SERVER_SIGNER_PRIVATE_KEY` for on-chain submission signer

## Boot Services

```bash
docker compose up --build
```

## Service Health Checks

- `GET http://localhost:8080/health`
- `GET http://localhost:8081/health`
- `GET http://localhost:8082/health`
- `GET http://localhost:8083/health`
- `GET http://localhost:8084/health`
- `GET http://localhost:8085/health`

## Frontend

Open `http://localhost:5173`.
