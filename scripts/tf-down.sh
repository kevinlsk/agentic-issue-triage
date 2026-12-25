#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INFRA_DIR="${ROOT_DIR}/infra"
DEMO_MODE="${DEMO_MODE:-true}"
CONFIRM_DESTROY="${CONFIRM_DESTROY:-0}"
TF_PLAN_ONLY="${TF_PLAN_ONLY:-0}"
AWS_REGION="${AWS_REGION:-us-east-1}"
NAME_PREFIX="${NAME_PREFIX:-issue-triage}"
BEDROCK_EMBEDDING_MODEL_ARN="${BEDROCK_EMBEDDING_MODEL_ARN:-arn:aws:bedrock:us-east-1::foundation-model/amazon.titan-embed-text-v2:0}"
BEDROCK_TRIAGE_MODEL_ARN="${BEDROCK_TRIAGE_MODEL_ARN:-arn:aws:bedrock:us-east-1::foundation-model/anthropic.claude-3-haiku-20240307-v1:0}"
OTEL_EXPORTER_OTLP_ENDPOINT="${OTEL_EXPORTER_OTLP_ENDPOINT:-http://otel-collector.internal:4317}"
CONTAINER_IMAGE="${CONTAINER_IMAGE:-public.ecr.aws/docker/library/python:3.12-slim}"
STATE_FILE="${INFRA_DIR}/terraform.tfstate"

if [[ "${DEMO_MODE}" != "true" && "${CONFIRM_DESTROY}" != "1" ]]; then
  echo "refusing non-demo destroy without CONFIRM_DESTROY=1" >&2
  exit 1
fi

if [[ -f "${STATE_FILE}" ]] && grep -q '"deletion_protection": true' "${STATE_FILE}" && [[ "${CONFIRM_DESTROY}" != "1" ]]; then
  echo "refusing destroy of a non-demo workspace without CONFIRM_DESTROY=1" >&2
  exit 1
fi

cd "${INFRA_DIR}"
terraform init -backend=false -input=false

TF_VARS=(
  -var "aws_region=${AWS_REGION}"
  -var "name_prefix=${NAME_PREFIX}"
  -var "demo_mode=${DEMO_MODE}"
  -var "bedrock_embedding_model_arn=${BEDROCK_EMBEDDING_MODEL_ARN}"
  -var "bedrock_triage_model_arn=${BEDROCK_TRIAGE_MODEL_ARN}"
  -var "otel_exporter_otlp_endpoint=${OTEL_EXPORTER_OTLP_ENDPOINT}"
  -var "container_image=${CONTAINER_IMAGE}"
)

if [[ "${TF_PLAN_ONLY}" == "1" ]]; then
  terraform plan -destroy -input=false "${TF_VARS[@]}"
else
  terraform destroy -auto-approve -input=false "${TF_VARS[@]}"
fi
