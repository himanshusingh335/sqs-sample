import json
import os
import uuid
from datetime import datetime, timezone

import boto3
from fastapi import FastAPI, HTTPException

app = FastAPI(title="Job Queue API")

ENDPOINT = os.environ["LOCALSTACK_ENDPOINT"]
REGION = os.environ.get("AWS_DEFAULT_REGION", "us-east-1")
QUEUE_NAME = os.environ.get("QUEUE_NAME", "jobs-queue")
TABLE_NAME = os.environ.get("DYNAMODB_TABLE", "jobs")

_sqs = None
_ddb_table = None


def get_sqs():
    global _sqs
    if _sqs is None:
        _sqs = boto3.client(
            "sqs",
            endpoint_url=ENDPOINT,
            region_name=REGION,
        )
    return _sqs


def get_table():
    global _ddb_table
    if _ddb_table is None:
        ddb = boto3.resource("dynamodb", endpoint_url=ENDPOINT, region_name=REGION)
        _ddb_table = ddb.Table(TABLE_NAME)
    return _ddb_table


def _queue_url() -> str:
    sqs = get_sqs()
    return sqs.get_queue_url(QueueName=QUEUE_NAME)["QueueUrl"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/jobs", status_code=201)
def create_job():
    job_id = str(uuid.uuid4())
    now = _now()

    get_table().put_item(
        Item={
            "job_id": job_id,
            "status": "PENDING",
            "progress": "0%",
            "result": None,
            "created_at": now,
            "updated_at": now,
        }
    )

    get_sqs().send_message(
        QueueUrl=_queue_url(),
        MessageBody=json.dumps({"job_id": job_id}),
    )

    return {"job_id": job_id}


@app.get("/jobs/{job_id}")
def get_job(job_id: str):
    response = get_table().get_item(Key={"job_id": job_id})
    item = response.get("Item")
    if not item:
        raise HTTPException(status_code=404, detail="Job not found")
    return item
