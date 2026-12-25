#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INFRA_DIR="${ROOT_DIR}/infra"
TF_PLAN_ONLY="${TF_PLAN_ONLY:-0}"
AWS_REGION="${AWS_REGION:-us-east-1}"
NAME_PREFIX="${NAME_PREFIX:-issue-triage}"
BEDROCK_EMBEDDING_MODEL_ARN="${BEDROCK_EMBEDDING_MODEL_ARN:-arn:aws:bedrock:us-east-1::foundation-model/amazon.titan-embed-text-v2:0}"
BEDROCK_TRIAGE_MODEL_ARN="${BEDROCK_TRIAGE_MODEL_ARN:-arn:aws:bedrock:us-east-1::foundation-model/anthropic.claude-3-haiku-20240307-v1:0}"
OTEL_EXPORTER_OTLP_ENDPOINT="${OTEL_EXPORTER_OTLP_ENDPOINT:-http://otel-collector.internal:4317}"
CONTAINER_IMAGE="${CONTAINER_IMAGE:-public.ecr.aws/docker/library/python:3.12-slim}"

cd "${INFRA_DIR}"
terraform init -backend=false -input=false

TF_VARS=(
  -var "aws_region=${AWS_REGION}"
  -var "name_prefix=${NAME_PREFIX}"
  -var "demo_mode=true"
  -var "bedrock_embedding_model_arn=${BEDROCK_EMBEDDING_MODEL_ARN}"
  -var "bedrock_triage_model_arn=${BEDROCK_TRIAGE_MODEL_ARN}"
  -var "otel_exporter_otlp_endpoint=${OTEL_EXPORTER_OTLP_ENDPOINT}"
  -var "container_image=${CONTAINER_IMAGE}"
)

if [[ "${TF_PLAN_ONLY}" == "1" ]]; then
  terraform plan -input=false "${TF_VARS[@]}"
else
  terraform apply -input=false -auto-approve "${TF_VARS[@]}"
fi
