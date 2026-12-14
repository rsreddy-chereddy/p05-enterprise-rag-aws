#!/usr/bin/env bash
# One-time AWS setup for p05: ECR repo, encrypted S3 bucket, secrets, IAM roles, App Runner service,
# and a GitHub OIDC role for CI/CD. Needs AWS CLI v2 logged in as an admin.
set -euo pipefail
REGION=${AWS_REGION:-ap-south-1}
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
APP=p05-enterprise-rag
BUCKET=${S3_BUCKET:-$APP-docs-$ACCOUNT}
GITHUB_REPO=${GITHUB_REPO:?owner/repo for the OIDC trust, e.g. rsreddy-chereddy/p05-enterprise-rag-aws}

aws ecr describe-repositories --repository-names $APP --region $REGION >/dev/null 2>&1 || \
  aws ecr create-repository --repository-name $APP --image-scanning-configuration scanOnPush=true --region $REGION
aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null || \
  aws s3api create-bucket --bucket "$BUCKET" --region $REGION --create-bucket-configuration LocationConstraint=$REGION
aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
  BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true

for s in openai-api-key qdrant-api-key api-keys; do
  aws secretsmanager describe-secret --secret-id "$APP/$s" --region $REGION >/dev/null 2>&1 || \
    aws secretsmanager create-secret --name "$APP/$s" --secret-string "CHANGE_ME" --region $REGION >/dev/null
done
echo "Set real values: aws secretsmanager put-secret-value --secret-id $APP/openai-api-key --secret-string sk-..."

# App Runner roles: access role pulls from ECR; instance role reads S3 + secrets
cat > /tmp/apprunner-trust.json <<'EOF'
{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":["build.apprunner.amazonaws.com","tasks.apprunner.amazonaws.com"]},"Action":"sts:AssumeRole"}]}
EOF
aws iam get-role --role-name $APP-access >/dev/null 2>&1 || {
  aws iam create-role --role-name $APP-access --assume-role-policy-document file:///tmp/apprunner-trust.json
  aws iam attach-role-policy --role-name $APP-access --policy-arn arn:aws:iam::aws:policy/service-role/AWSAppRunnerServicePolicyForECRAccess; }
aws iam get-role --role-name $APP-instance >/dev/null 2>&1 || \
  aws iam create-role --role-name $APP-instance --assume-role-policy-document file:///tmp/apprunner-trust.json
aws iam put-role-policy --role-name $APP-instance --policy-name app --policy-document "{
 \"Version\":\"2012-10-17\",\"Statement\":[
  {\"Effect\":\"Allow\",\"Action\":[\"s3:PutObject\",\"s3:GetObject\"],\"Resource\":\"arn:aws:s3:::$BUCKET/*\"},
  {\"Effect\":\"Allow\",\"Action\":\"secretsmanager:GetSecretValue\",\"Resource\":\"arn:aws:secretsmanager:$REGION:$ACCOUNT:secret:$APP/*\"}]}"

# GitHub OIDC provider + deploy role (push to ECR, update App Runner)
aws iam list-open-id-connect-providers | grep -q token.actions.githubusercontent.com || \
  aws iam create-open-id-connect-provider --url https://token.actions.githubusercontent.com \
    --client-id-list sts.amazonaws.com --thumbprint-list 6938fd4d98bab03faadb97b34396831e3780aea1
cat > /tmp/gh-trust.json <<EOF
{"Version":"2012-10-17","Statement":[{"Effect":"Allow",
 "Principal":{"Federated":"arn:aws:iam::$ACCOUNT:oidc-provider/token.actions.githubusercontent.com"},
 "Action":"sts:AssumeRoleWithWebIdentity",
 "Condition":{"StringEquals":{"token.actions.githubusercontent.com:aud":"sts.amazonaws.com"},
              "StringLike":{"token.actions.githubusercontent.com:sub":"repo:$GITHUB_REPO:ref:refs/heads/main"}}}]}
EOF
aws iam get-role --role-name $APP-github >/dev/null 2>&1 || \
  aws iam create-role --role-name $APP-github --assume-role-policy-document file:///tmp/gh-trust.json
aws iam attach-role-policy --role-name $APP-github --policy-arn arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryPowerUser
aws iam put-role-policy --role-name $APP-github --policy-name apprunner --policy-document "{
 \"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":[\"apprunner:*\",\"iam:PassRole\"],\"Resource\":\"*\"}]}"

echo "ECR: $ACCOUNT.dkr.ecr.$REGION.amazonaws.com/$APP"
echo "GitHub repo variables: AWS_ROLE_ARN=arn:aws:iam::$ACCOUNT:role/$APP-github AWS_REGION=$REGION S3_BUCKET=$BUCKET"
