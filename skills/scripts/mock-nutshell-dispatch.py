#!/usr/bin/env python3
"""Simulate dispatching a compliant voicemail lead draft to the Nutshell REST API."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import uuid
from pathlib import Path
from typing import Any

NUTSHELL_API_URL = "https://app.nutshell.com/rest"


def _load_compliance_module() -> Any:
    compliance_path = Path(__file__).with_name("nutshell-compliance.py")
    spec = importlib.util.spec_from_file_location(
        "nutshell_compliance", compliance_path
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load {compliance_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Simulate sending a validated lead draft to the Nutshell CRM API."
    )
    parser.add_argument(
        "draft",
        nargs="?",
        help="Path to the lead draft JSON file (or '-' for stdin).",
    )
    parser.add_argument(
        "--draft",
        dest="draft_flag",
        help="Path to the lead draft JSON file (alternative to positional argument).",
    )
    parser.add_argument(
        "--assignee",
        default="Sky",
        help="Simulated next salesperson in the Nutshell round-robin queue (default: Sky).",
    )
    parser.add_argument(
        "--assignee-email",
        default="sky@billboardsource.example",
        help="Simulated assignee email address.",
    )
    args = parser.parse_args(argv)
    draft_path = args.draft_flag or args.draft
    if not draft_path:
        parser.error("Provide a draft JSON path (positional or --draft).")

    compliance = _load_compliance_module()
    try:
        raw = compliance.load_draft(draft_path)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(
            json.dumps({"status": "blocked", "errors": [str(error)]}, indent=2),
            file=sys.stderr,
        )
        return 1

    errors, lead, payloads = compliance.validate_draft(raw)
    if errors:
        print(
            json.dumps(
                {
                    "status": "blocked",
                    "reason": "Compliance failed; fix draft and run nutshell-compliance.py before dispatching.",
                    "errors": errors,
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        return 1

    suffix = uuid.uuid4().hex[:8]
    account_id = f"mock-account-{suffix}"
    contact_id = f"mock-contact-{suffix}"
    lead_id = f"mock-lead-{suffix}"

    dispatched_lead = dict(payloads["lead"]["leads"][0])
    dispatched_lead["links"] = {
        "sources": ["mock-source-ai-voice"],
    }
    related = []
    for kind, record_id in (("account", account_id), ("contact", contact_id)):
        if kind in payloads:
            dispatched_lead["links"][kind + "s"] = [record_id]
            related.append(
                {
                    "method": "POST",
                    "path": kind + "s",
                    "payload": payloads[kind],
                    "response_id": record_id,
                }
            )
    dispatched_note = {
        "data": {
            "body": payloads["note"]["data"]["body"],
            "links": {"parent": lead_id},
        }
    }

    result = {
        "status": "mock_dispatched",
        "mode": "simulation",
        "api_base_url": NUTSHELL_API_URL,
        "requests": [
            *related,
            {
                "method": "POST",
                "path": "leads",
                "payload": {"leads": [dispatched_lead]},
                "response_id": lead_id,
            },
            {
                "method": "POST",
                "path": "notes",
                "payload": dispatched_note,
                "response_id": f"mock-note-{suffix}",
            },
        ],
        "lead": {
            "id": lead_id,
            "caller": lead,
            "assignee": {
                "name": args.assignee,
                "email": args.assignee_email,
            },
        },
        "caller_response": f"{args.assignee} will reach out to you soon.",
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
