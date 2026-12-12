#!/usr/bin/env bash
set -euo pipefail
REGION=${AWS_REGION:-ap-south-1}; APP=p05-enterprise-rag
ARN=$(aws apprunner list-services --region $REGION --query "ServiceSummaryList[?ServiceName=='$APP'].ServiceArn" --output text)
[ -n "$ARN" ] && aws apprunner delete-service --service-arn "$ARN" --region $REGION
aws ecr delete-repository --repository-name $APP --force --region $REGION || true
for s in openai-api-key qdrant-api-key api-keys; do
  aws secretsmanager delete-secret --secret-id "$APP/$s" --force-delete-without-recovery --region $REGION || true
done
echo "Empty and delete the S3 bucket manually if you no longer need the documents: aws s3 rb s3://\$S3_BUCKET --force"
