# Eval & Safe Local Testing

How to simulate and test `voicemail-agent` call flows without creating live Nutshell CRM leads (`voicemail-agent/scenarios/README.md` and `voicemail-agent/dev-eval.sh`).

## Safety Rule

- Always keep `NUTSHELL_LEAD_SUBMISSION_ENABLED=false` during local evaluations and simulations so test runs do not create real Nutshell leads. (`dev-eval.sh` sets this automatically.)

## Commands (Run from `voicemail-agent/`)

- **Full eval suite**:
  ```bash
  uv run dotenv -f .env run -- uv run pipecat eval suite scenarios/suite.yml
  ```
- **Single scenario**:
  ```bash
  SCENARIO="$PWD/scenarios/property_inquiry.yml" ./dev-eval.sh --verbose
  ```
- **Incoming caller-number scenario** (uses simulated caller payload):
  ```bash
  SCENARIO="$PWD/scenarios/advertising_incoming_callback_accepted.yml" \
  RUNNER_BODY="$PWD/scenarios/incoming_call.json" \
  ./dev-eval.sh --verbose
  ```
- **Unit tests**:
  ```bash
  uv run python -m unittest discover -s tests -v
  ```
