#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 || ( $1 != --dry-run && $1 != --deploy ) ]]; then
  echo 'Usage: bash deployment/cloud-run.sh --dry-run|--deploy' >&2
  exit 2
fi
args=()
if [[ $1 == --dry-run ]]; then args+=(--dry-run); fi

# agents-cli reads .env even when .gcloudignore excludes it from the image.
root=$(cd "$(dirname "$0")/.." && pwd)
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/app"
cp "$root"/{Dockerfile,README.md,agents-cli-manifest.yaml,pyproject.toml,uv.lock} "$stage/"
cp "$root"/app/{__init__,agent,lead,nutshell,tools,twilio_client,voice}.py "$stage/app/"
cd "$stage"
agents-cli deploy "${args[@]}" --project "${GOOGLE_CLOUD_PROJECT:?Set GOOGLE_CLOUD_PROJECT}" \
  --region us-east1 --service-name voicemail-agent-gcp --ingress all \
  --min-instances 0 --max-instances 1 --concurrency 8 --timeout 1200 \
  --env-vars "GOOGLE_CLOUD_PROJECT=$GOOGLE_CLOUD_PROJECT,GOOGLE_GENAI_USE_ENTERPRISE=true,GOOGLE_CLOUD_LOCATION=global,LIVE_LOCATION=us-central1,NUTSHELL_LEAD_SUBMISSION_ENABLED=false" \
  --secrets TWILIO_ACCOUNT_SID=TWILIO_ACCOUNT_SID,TWILIO_AUTH_TOKEN=TWILIO_AUTH_TOKEN
