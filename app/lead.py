"""Shared validation and Nutshell payloads for voice calls and offline checks."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

PLACEHOLDER_BUSINESS_NAMES = frozenset(
    {"n/a", "na", "none", "not given", "not provided", "unknown"}
)
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def valid_phone(value: str) -> str:
    value = value.strip()
    if (
        re.fullmatch(r"\+?[\d ().-]+", value)
        and 7 <= len(re.sub(r"\D", "", value)) <= 15
    ):
        return value
    return ""


def _first_str(data: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def normalize_draft(raw: dict[str, Any]) -> dict[str, str]:
    """Normalize supported draft field aliases into canonical Nutshell lead fields."""
    return {
        "inquiry_type": _first_str(raw, "inquiry_type") or "advertising",
        "name": _first_str(raw, "name", "full_name"),
        "business": _first_str(raw, "business", "business_name"),
        "email": _first_str(raw, "email"),
        "phone": _first_str(raw, "phone", "callback_phone"),
        "unconfirmed_phone": _first_str(raw, "unconfirmed_phone"),
        "calling_phone": _first_str(
            raw, "calling_phone", "twilio_caller_phone", "from_number"
        ),
        "billboard_location": _first_str(raw, "billboard_location"),
        "notes": _first_str(raw, "notes", "call_summary"),
        "transcript": _first_str(raw, "transcript"),
    }


def build_nutshell_payloads(lead: dict[str, str]) -> dict[str, Any]:
    """Build the Nutshell REST payloads that will be dispatched for this lead."""
    contact: dict[str, Any] = {}
    if lead["name"]:
        contact["name"] = lead["name"]
    for key in ("email", "phone"):
        if lead[key]:
            contact[key + "s"] = [{"value": lead[key], "isPrimary": True}]
    custom_fields: dict[str, str] = {}
    if lead["notes"]:
        custom_fields["Notes:"] = lead["notes"]
    if lead["billboard_location"]:
        custom_fields["Target Market(s) - City/State/Area"] = lead["billboard_location"]

    note_sections = []
    if lead["notes"]:
        note_sections.append(f"--- CALL SUMMARY ---\n\n{lead['notes']}")
    if lead["transcript"]:
        note_sections.append(f"--- CALL TRANSCRIPT ---\n\n{lead['transcript']}")

    record: dict[str, Any] = {}
    if description := lead["business"] or lead["name"]:
        record["description"] = description
    if custom_fields:
        record["customFields"] = custom_fields
    payloads: dict[str, Any] = {"lead": {"leads": [record]}}
    if lead["business"]:
        payloads["account"] = {"accounts": [{"name": lead["business"]}]}
    if contact:
        payloads["contact"] = {"contacts": [contact]}
    if note_sections:
        payloads["note"] = {"data": {"body": "\n\n".join(note_sections)}}
    return payloads


def validate_draft(
    raw: dict[str, Any],
) -> tuple[list[str], dict[str, str], dict[str, Any]]:
    """Validate caller fields and Nutshell payload readiness.

    Returns (errors, normalized_lead, nutshell_payloads).
    """
    lead = normalize_draft(raw)
    errors: list[str] = []

    if lead["inquiry_type"].casefold() != "advertising":
        errors.append("Only advertising inquiries qualify for Nutshell.")
    partial = raw.get("interrupted") is True
    if partial and not any(
        lead[k] for k in ("phone", "email", "calling_phone", "unconfirmed_phone")
    ):
        errors.append("No contact details for follow-up.")

    if not partial and not lead["name"]:
        errors.append("Missing required caller field: name (or full_name).")

    if not partial and not lead["business"]:
        errors.append("Missing required caller field: business (or business_name).")
    elif lead["business"].casefold() in PLACEHOLDER_BUSINESS_NAMES:
        errors.append(
            f"Invalid business name {lead['business']!r}: placeholder values are not allowed."
        )

    if lead["email"] and not EMAIL_RE.fullmatch(lead["email"]):
        errors.append(f"Invalid email format: {lead['email']!r}.")

    if not partial and not lead["phone"]:
        errors.append("Missing required caller field: phone (callback number).")
    elif lead["phone"] and not valid_phone(lead["phone"]):
        errors.append("Invalid callback phone.")
    if number := lead["unconfirmed_phone"]:
        if not valid_phone(number) or number not in lead["notes"]:
            errors.append("Unconfirmed phone must be valid and included in notes.")

    if lead["calling_phone"]:
        calling_digits = re.sub(r"\D", "", lead["calling_phone"])
        if not valid_phone(lead["calling_phone"]):
            errors.append(
                f"Invalid Twilio caller phone {lead['calling_phone']!r}: expected at least 7 digits."
            )
        elif lead["calling_phone"] not in lead[
            "notes"
        ] and calling_digits not in re.sub(r"\D", "", lead["notes"]):
            errors.append(
                "Twilio caller phone is set but missing from notes/call_summary "
                f"(include e.g. 'Twilio caller number: {lead['calling_phone']}.')."
            )

    if not lead["notes"]:
        errors.append(
            "Missing required field: notes (or call_summary) for the Nutshell lead."
        )

    return errors, lead, build_nutshell_payloads(lead)


def load_draft(path_arg: str) -> dict[str, Any]:
    if path_arg == "-":
        data = json.load(sys.stdin)
    else:
        path = Path(path_arg)
        if not path.is_file():
            raise FileNotFoundError(f"Draft file not found: {path}")
        data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Draft JSON must be a JSON object.")
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify caller fields are ready for the Nutshell CRM API call."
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
    args = parser.parse_args(argv)
    draft_path = args.draft_flag or args.draft
    if not draft_path:
        parser.error("Provide a draft JSON path (positional or --draft).")

    try:
        raw = load_draft(draft_path)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(
            json.dumps({"status": "failed", "errors": [str(error)]}, indent=2),
            file=sys.stderr,
        )
        return 1

    errors, lead, payloads = validate_draft(raw)
    if errors:
        print(
            json.dumps(
                {"status": "failed", "errors": errors, "normalized": lead},
                indent=2,
            ),
            file=sys.stderr,
        )
        return 1

    print(
        json.dumps(
            {
                "status": "passed",
                "verified_fields": [
                    key
                    for key, value in lead.items()
                    if value and key != "inquiry_type"
                ],
                "nutshell_payloads": payloads,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
