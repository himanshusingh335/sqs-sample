#!/bin/sh
set -e

ENDPOINT="http://localstack:4566"
REGION="us-east-1"

echo "Waiting for LocalStack to be ready..."
until aws --endpoint-url "$ENDPOINT" --region "$REGION" sqs list-queues > /dev/null 2>&1; do
  sleep 2
done
echo "LocalStack is ready."

echo "Creating DLQ..."
aws --endpoint-url "$ENDPOINT" --region "$REGION" sqs create-queue \
  --queue-name jobs-queue-dlq

DLQ_URL=$(aws --endpoint-url "$ENDPOINT" --region "$REGION" sqs get-queue-url \
  --queue-name jobs-queue-dlq --query QueueUrl --output text)

DLQ_ARN=$(aws --endpoint-url "$ENDPOINT" --region "$REGION" sqs get-queue-attributes \
  --queue-url "$DLQ_URL" --attribute-names QueueArn \
  --query Attributes.QueueArn --output text)

echo "Creating main SQS queue (visibility timeout=90s, long-poll=20s)..."
aws --endpoint-url "$ENDPOINT" --region "$REGION" sqs create-queue \
  --queue-name jobs-queue \
  --attributes "{
    \"VisibilityTimeout\": \"90\",
    \"ReceiveMessageWaitTimeSeconds\": \"20\",
    \"RedrivePolicy\": \"{\\\"deadLetterTargetArn\\\":\\\"$DLQ_ARN\\\",\\\"maxReceiveCount\\\":\\\"3\\\"}\"
  }"

echo "Creating DynamoDB table..."
aws --endpoint-url "$ENDPOINT" --region "$REGION" dynamodb create-table \
  --table-name jobs \
  --attribute-definitions AttributeName=job_id,AttributeType=S \
  --key-schema AttributeName=job_id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST

echo "Infrastructure ready."
