# Evaluation Datasets

This directory contains evaluation datasets for testing agent behavior.

`basic-dataset.json` checks the greeting, an off-topic weather question and local hours.
Run from the project root. Keep `NUTSHELL_LEAD_SUBMISSION_ENABLED=false` for testing.
The Live model and grading judge need Google credentials. The evaluation does not place a Twilio call.

## Running Evaluations

### Text turns over Gemini Live (agents-cli 1.18)
```bash
NUTSHELL_LEAD_SUBMISSION_ENABLED=false agents-cli eval run --mode adk_live
```

Always pass `--mode adk_live` for inference. The CLI defaults to `/run_sse`, which calls `generateContent` and fails for `gemini-3.8-live`. The CLI's `eval_config.yaml` controls grading, not the transport.

The CLI sends text turns over `/run_live` and grades the spoken reply's transcript using `custom_response_quality`. It does not synthesize caller audio. Check the inference summary for all three cases before reviewing the HTML and JSON reports in `artifacts/grade_results/`.

### Custom Dataset
```bash
agents-cli eval run --mode adk_live --dataset tests/eval/datasets/custom-dataset.json
```

### Decoupled Runs

Split the run when you want traces in a custom location, or want to re-grade
existing traces without re-running the agent:

```bash
agents-cli eval generate --mode adk_live --dataset tests/eval/datasets/custom-dataset.json --output custom_traces/
agents-cli eval grade --config tests/eval/eval_config.yaml --traces custom_traces/
```

### Deployed Agent

By default, `eval generate` starts a local HTTP server to run your agent in, dispatches each case in parallel and then tears the server down. Pass `--url <base_url> --app-name <name>` to target an already-running or deployed agent instead.

```bash
agents-cli eval generate --mode adk_live --url https://my-private-adk-server.example.org --app-name app
```

## Dataset Format

Each dataset file follows the Gemini platform evaluation
dataset format. An eval case may use **either** of two shapes — both are
valid input to `agents-cli eval generate`:

**Shape A — single-prompt case:**

```json
{
  "eval_cases": [
    {
      "eval_case_id": "unique_case_id",
      "prompt": {
        "role": "user",
        "parts": [{"text": "User message"}]
      }
    }
  ]
}
```

**Shape B — continued-conversation case (the "N+1" pattern):**
The case carries prior turns in `agent_data` and the last turn ends with a
user message; `eval generate` appends the next agent response.

```json
{
  "eval_cases": [
    {
      "eval_case_id": "unique_case_id",
      "agent_data": {
        "turns": [
          {
            "turn_index": 0,
            "events": [
              {"author": "user",  "content": {"role": "user",  "parts": [{"text": "First user message"}]}},
              {"author": "agent", "content": {"role": "model", "parts": [{"text": "First agent reply"}]}},
              {"author": "user",  "content": {"role": "user",  "parts": [{"text": "Follow-up user message"}]}}
            ]
          }
        ]
      }
    }
  ]
}
```

## Key Fields

- `eval_cases`: Array of evaluation cases.
- `eval_case_id`: Unique identifier for the evaluation case (optional).
- `prompt`: A single user message — Shape A.
- `agent_data.turns`: Prior conversation turns ending with a user message — Shape B.

## Creating Custom Datasets

You can create custom datasets in two ways:

1. **By Hand**: Copy `basic-dataset.json` as a template and manually add evaluation cases.
2. **Synthesize**: Use the synthetic dataset generation command to generate conversation scenarios:
   ```bash
   agents-cli eval dataset synthesize --count 10
   ```

## Discovering Metrics

You can discover available out-of-the-box evaluation metrics by running:

```bash
agents-cli eval metric list
```

## Beyond Generate and Grade

Once you have a baseline, the eval surface has a few more commands worth knowing about:

- `agents-cli eval compare BASE CAND` — diff two grade-results files (regression check).
- `agents-cli eval analyze RESULTS` — cluster failure modes from a grade-results file.
- `agents-cli eval optimize` — auto-tune your agent's prompts using eval data.

See the [Evaluation Guide](https://google.github.io/agents-cli/guide/evaluation/) for the full surface and metric reference.
