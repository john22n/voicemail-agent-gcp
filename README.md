Billboard Source's weekend voicemail assistant uses Google ADK and Gemini Live. Twilio decides which calls to route here. The service answers every routed call, including weekday calls if Twilio sends them.

## Connect a test number

1. Install dependencies with `uv sync --locked`. Configure the variables in `.env.example` in your local `.env` or hosting secret store. Gemini Live needs Google Application Default Credentials and a regional endpoint. Leave `NUTSHELL_LEAD_SUBMISSION_ENABLED=false` during tests: the agent simulates the generic closing without writing a lead.
2. Run `uv run uvicorn app.voice:app --host 0.0.0.0 --port 8080 --workers 1`. Expose it over HTTPS with WebSocket upgrades enabled. Set `TWILIO_PUBLIC_URL` to that exact HTTPS origin, without a path. Only expose this service, never the ADK playground.
3. Set Twilio's weekend voice webhook to POST to `https://YOUR-HOST/twilio/voice`. Twilio plays the greeting before connecting `/twilio/media`. When the agent finishes, the server closes the stream. Twilio follows the redirect to `/twilio/closing`, speaks the farewell, then posts to `/twilio/hangup`. The server ends the call through Twilio's Calls API and returns `<Hangup>` as a fallback. Allow 15 minutes for the WebSocket and concurrent HTTP requests on the same instance.
4. Confirm the Nutshell custom fields `Notes:` and `Target Market(s) - City/State/Area`, assignment rules and optional `NUTSHELL_SOURCE_ID`. Set `NUTSHELL_EMAIL`, `NUTSHELL_API_KEY` and enable submission only for real calls. Nutshell receives the summary and available transcript. Confirm your disclosure and retention requirements before routing callers.

Run **one instance with one worker**. Each CallSid can open one stream. The process remembers up to 10,000 CallSids for 24 hours. Restarts, eviction and multiple replicas break that guarantee. A new call from the same number is a new inquiry. The service does not merge existing records. Failed writes are never retried; earlier writes can remain in Nutshell.

`NUTSHELL_LEAD_SUBMISSION_ENABLED=false uv run pytest -q` runs offline tests with simulated provider responses. `agents-cli run "When are you open?" --mode adk_live` tests Gemini with credentials, without Twilio or CRM access.

For the three evaluation cases, run `NUTSHELL_LEAD_SUBMISSION_ENABLED=false agents-cli eval run --mode adk_live`. See [voice evaluations](tests/eval/datasets/README.md) for transcript grading and reports.

## Project Structure

```
voicemail-agent-gcp/
├── app/         # Core agent code
│   ├── agent.py               # Main agent logic
│   ├── voice.py               # Public Twilio service (Docker entry point)
│   ├── fast_api_app.py        # Private ADK development server
│   └── app_utils/             # App utilities and helpers
├── tests/                     # Unit, integration, and load tests
├── GEMINI.md                  # AI-assisted development guide
└── pyproject.toml             # Project dependencies
```

> 💡 **Tip:** Use [Antigravity CLI](https://antigravity.google/) for AI-assisted development - project context is pre-configured in `GEMINI.md`.

## Requirements

Before you begin, ensure you have:
- **uv**: Python package manager (used for all dependency management in this project) - [Install](https://docs.astral.sh/uv/getting-started/installation/) ([add packages](https://docs.astral.sh/uv/concepts/dependencies/) with `uv add <package>`)
- **agents-cli**: Agents CLI - Install with `uv tool install google-agents-cli`
- **Google Cloud SDK**: For GCP services - [Install](https://cloud.google.com/sdk/docs/install)


## Quick Start

Install `agents-cli` and its skills if not already installed:

```bash
uvx google-agents-cli setup
```

Install required packages:

```bash
agents-cli install
```

Test the agent with a local web server:

```bash
agents-cli playground
```

You can also use features from the [ADK](https://adk.dev/) CLI with `uv run adk`.

## Commands

| Command              | Description                                                                                 |
| -------------------- | ------------------------------------------------------------------------------------------- |
| `agents-cli install` | Install dependencies using uv                                                         |
| `agents-cli playground` | Launch local development environment                                                  |
| `agents-cli lint`    | Run code quality checks                                                               |
| `agents-cli eval`    | Evaluate agent behavior (generate, grade, analyze, and more — see `agents-cli eval --help`) |
| `uv run pytest tests/unit tests/integration` | Run unit and integration tests                                                        |

## 🛠️ Project Management

| Command | What It Does |
|---------|--------------|
| `agents-cli scaffold enhance` | Add CI/CD pipelines and Terraform infrastructure |
| `agents-cli infra cicd` | One-command setup of entire CI/CD pipeline + infrastructure |
| `agents-cli scaffold upgrade` | Auto-upgrade to latest version while preserving customizations |

---

## Development

Edit your agent logic in `app/agent.py` and test with `agents-cli playground` - it auto-reloads on save.

## Cloud Run development deployment

Use `deployment/cloud-run.sh` rather than running `agents-cli deploy` in the repository root. The CLI imports the local `.env` even when `.gcloudignore` excludes it. The script stages only the Twilio service and build files in a temporary directory. It leaves Nutshell writes disabled and uses one instance, eight concurrent requests and a 20-minute timeout for the 15-minute call limit.

1. Authenticate the Google Cloud CLI and Application Default Credentials. Export `GOOGLE_CLOUD_PROJECT` with the dev project ID. Create `TWILIO_ACCOUNT_SID` and `TWILIO_AUTH_TOKEN` in Secret Manager. Grant Secret Accessor on those two secrets to the Cloud Run service account and Agent Identity. The agent also needs access to Gemini Live in `us-central1`.
2. Run `bash deployment/cloud-run.sh --dry-run`, `uv run pytest -q` and `NUTSHELL_LEAD_SUBMISSION_ENABLED=false agents-cli eval run --mode adk_live`. Review every case before approving a deployment.
3. After approval, run `bash deployment/cloud-run.sh --deploy`. This uses a direct source deployment to `voicemail-agent-gcp` in `us-east1`; no Terraform apply is needed. Keep message content out of telemetry.
4. The CLI deploys privately. Verify the image serves only `app.voice:app` before allowing public invocation on this service for Twilio. Public access needs separate approval. Check that an unsigned POST to `/twilio/voice` returns 403 and a signed test call plays the greeting and farewell, then disconnects.
5. Use the exact `APP_URL` injected by the CLI plus `/twilio/voice` for the Twilio POST webhook. If `APP_URL` is absent or you use a custom domain, set `TWILIO_PUBLIC_URL` to the external HTTPS origin. It takes precedence for signature checks, WebSocket URLs and redirects.
