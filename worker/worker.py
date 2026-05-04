import json
import os
import time
from datetime import datetime, timezone

import boto3

ENDPOINT = os.environ["LOCALSTACK_ENDPOINT"]
REGION = os.environ.get("AWS_DEFAULT_REGION", "us-east-1")
QUEUE_NAME = os.environ.get("QUEUE_NAME", "jobs-queue")
TABLE_NAME = os.environ.get("DYNAMODB_TABLE", "jobs")

PROGRESS_STEPS = 10
STEP_SECONDS = 6.5

sqs = boto3.client("sqs", endpoint_url=ENDPOINT, region_name=REGION)
ddb = boto3.resource("dynamodb", endpoint_url=ENDPOINT, region_name=REGION)
table = ddb.Table(TABLE_NAME)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def set_status(job_id: str, status: str, progress: str, result=None):
    expr = "SET #s = :s, #p = :p, updated_at = :u"
    names = {"#s": "status", "#p": "progress"}
    values = {":s": status, ":p": progress, ":u": now()}

    if result is not None:
        expr += ", #r = :r"
        names["#r"] = "result"
        values[":r"] = result

    table.update_item(
        Key={"job_id": job_id},
        UpdateExpression=expr,
        ExpressionAttributeNames=names,
        ExpressionAttributeValues=values,
    )


def process(job_id: str):
    print(f"[{job_id}] Starting — status=RUNNING", flush=True)
    set_status(job_id, "RUNNING", "0%")

    for step in range(1, PROGRESS_STEPS + 1):
        time.sleep(STEP_SECONDS)
        pct = f"{step * 10}%"
        set_status(job_id, "RUNNING", pct)
        print(f"[{job_id}] Progress {pct}", flush=True)

    set_status(job_id, "DONE", "100%", result="Job completed successfully")
    print(f"[{job_id}] Done", flush=True)


def main():
    queue_url = sqs.get_queue_url(QueueName=QUEUE_NAME)["QueueUrl"]
    print(f"Worker listening on {queue_url}", flush=True)

    while True:
        resp = sqs.receive_message(
            QueueUrl=queue_url,
            WaitTimeSeconds=20,
            MaxNumberOfMessages=1,
        )

        for msg in resp.get("Messages", []):
            body = json.loads(msg["Body"])
            job_id = body["job_id"]

            try:
                process(job_id)
            except Exception as exc:
                print(f"[{job_id}] ERROR: {exc}", flush=True)
                set_status(job_id, "FAILED", "0%", result=str(exc))

            sqs.delete_message(
                QueueUrl=queue_url,
                ReceiptHandle=msg["ReceiptHandle"],
            )


if __name__ == "__main__":
    main()
