# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the stack

```bash
# Start all containers (builds api and worker images)
docker compose up --build

# Rebuild a single service after code changes
docker compose up --build api
docker compose up --build worker

# Tear down
docker compose down
```

## Running locally without Docker

The `.venv` (Python 3.11, conda) is the shared local environment.

The fake `AWS_ACCESS_KEY_ID=test` / `AWS_SECRET_ACCESS_KEY=test` credentials are required even locally — LocalStack ignores their value, but boto3 will error without them. Your real AWS CLI profile is irrelevant here because `endpoint_url` is hardcoded to LocalStack in the boto3 clients.

```bash
# Start just LocalStack first
docker compose up localstack

# API
set -a && source .env && set +a
LOCALSTACK_ENDPOINT=http://localhost:4566 \
  .venv/bin/uvicorn api.main:app --reload --port 8000

# Worker
set -a && source .env && set +a
LOCALSTACK_ENDPOINT=http://localhost:4566 \
  .venv/bin/python worker/worker.py
```

## Architecture

**Async job flow:**
1. `POST /jobs` (api) → writes `PENDING` to DynamoDB → sends `{job_id}` to SQS → returns `job_id`
2. Worker long-polls SQS (20s wait), picks up the message, updates DynamoDB to `RUNNING`, then sleeps 6.5s per step for 10 steps, writing `10%`…`100%` progress each time, then sets `DONE`
3. `GET /jobs/{job_id}` (api) → reads DynamoDB directly, returns current state

**Container startup order** (enforced by `depends_on` conditions):
`localstack` (healthcheck) → `init` (creates SQS queue + DLQ + DynamoDB table, then exits) → `api` + `worker`

**LocalStack** runs at `http://localstack:4566` (within Docker) or `http://localhost:4566` (from host). All boto3 clients take their endpoint from the `LOCALSTACK_ENDPOINT` env var — never hardcoded.

**SQS design choices:**
- Visibility timeout: 90s (job takes ~65s; buffer prevents redelivery mid-processing)
- Message is deleted **only after** `DONE` is written — a crash during processing lets SQS redeliver after timeout
- Dead-letter queue `jobs-queue-dlq` catches messages after 3 failed receive attempts

**DynamoDB:**
- Table `jobs`, partition key `job_id` (String), on-demand capacity
- `status` is a DynamoDB reserved word — all `UpdateItem` calls use `ExpressionAttributeNames={"#s": "status"}`

## Environment variables

All services read from `.env` (committed, uses fake `test` credentials for LocalStack):

| Variable | Default | Purpose |
|---|---|---|
| `LOCALSTACK_ENDPOINT` | — | boto3 endpoint override (required) |
| `QUEUE_NAME` | `jobs-queue` | SQS queue name |
| `DYNAMODB_TABLE` | `jobs` | DynamoDB table name |
| `AWS_DEFAULT_REGION` | `us-east-1` | AWS region |

## Inspecting LocalStack resources

All `aws` CLI commands below must use `--endpoint-url` to avoid hitting your real AWS account.

```bash
# List jobs in DynamoDB
aws --endpoint-url http://localhost:4566 dynamodb scan --table-name jobs

# Check queue depth
aws --endpoint-url http://localhost:4566 sqs get-queue-attributes \
  --queue-url http://sqs.us-east-1.localhost.localstack.cloud:4566/000000000000/jobs-queue \
  --attribute-names ApproximateNumberOfMessages

# Watch worker logs live
docker compose logs -f worker
```
