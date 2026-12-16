"""One-shot Nutshell REST handoff for an eligible voicemail draft."""

import logging
import os
import re

import aiohttp

from app.lead import validate_draft

_BASE = "https://app.nutshell.com/rest"
_log = logging.getLogger("VOICEMAIL_AUDIT_LOG")


class NutshellError(Exception):
    """Submission failed. Earlier writes may have succeeded; do not retry."""


async def _request(
    session: aiohttp.ClientSession, path: str, payload: dict | None = None
) -> dict:
    method = "GET" if payload is None else "POST"
    async with session.request(
        method, f"{_BASE}/{path}", json=payload, allow_redirects=False
    ) as response:
        if not 200 <= response.status < 300:
            raise NutshellError(f"HTTP {response.status}")
        if path == "notes":
            return {}  # Only the acknowledgement is needed.
        data = await response.json()
        if not isinstance(data, dict) or data.get("errors"):
            raise NutshellError("Invalid response")
        return data


async def _create(session: aiohttp.ClientSession, kind: str, fields: dict) -> dict:
    data = await _request(session, kind, {kind: [fields]})
    # REST returns collection envelopes or a single created resource (FullLead).
    records = data.get(kind, [data])
    if isinstance(records, list) and len(records) == 1:
        record = records[0]
        if isinstance(record, dict) and isinstance(record.get("id"), str):
            if record["id"].strip():
                return record
    raise NutshellError("Missing created record ID")


async def _assignee(session: aiohttp.ClientSession, lead: dict) -> str | None:
    assignee = lead.get("assignee")
    name = assignee.get("name") if isinstance(assignee, dict) else None
    if isinstance(name, str) and name.strip():
        return name.strip()

    links = lead.get("links")
    owner = links.get("owner") if isinstance(links, dict) else None
    if not isinstance(owner, str) or not re.fullmatch(r"[0-9]+-users", owner):
        return None
    try:
        data = await _request(session, f"users/{owner}")
    except (NutshellError, aiohttp.ClientError, TimeoutError, ValueError):
        # The lead is already saved; an unavailable name is not a failed handoff.
        return None
    users = data.get("users")
    if isinstance(users, list) and users and isinstance(users[0], dict):
        name = users[0].get("name")
        if isinstance(name, str) and name.strip():
            return name.strip()
    return None


async def _dispatch(session: aiohttp.ClientSession, payloads: dict) -> str | None:
    links = {}
    if source := os.getenv("NUTSHELL_SOURCE_ID", "").strip():
        links["sources"] = [source]
    for kind in ("account", "contact"):
        if kind in payloads:
            collection = kind + "s"
            record = await _create(session, collection, payloads[kind][collection][0])
            links[collection] = [record["id"]]
    lead = payloads["lead"]["leads"][0]
    if links:
        lead["links"] = links
    created = await _create(session, "leads", lead)
    payloads["note"]["data"]["links"] = {"parent": created["id"]}
    await _request(session, "notes", payloads["note"])
    return await _assignee(session, created)


async def submit_lead(draft: dict) -> str | None:
    """Return the salesperson, or None for mock or success without a name."""
    errors, _, payloads = validate_draft(draft)
    if errors:
        _log.error("Invalid lead draft")
        raise NutshellError("Invalid draft")
    if os.getenv("NUTSHELL_LEAD_SUBMISSION_ENABLED", "").strip().lower() != "true":
        _log.info("Nutshell submission disabled")
        return None

    email = os.getenv("NUTSHELL_EMAIL", "").strip()
    key = os.getenv("NUTSHELL_API_KEY", "").strip()
    if not email or not key:
        _log.error("Nutshell credentials missing")
        raise NutshellError("Missing credentials")
    try:
        async with aiohttp.ClientSession(
            headers={"Authorization": aiohttp.encode_basic_auth(email, key)},
            timeout=aiohttp.ClientTimeout(total=5),
        ) as session:
            name = await _dispatch(session, payloads)
    except (NutshellError, aiohttp.ClientError, TimeoutError, ValueError) as exc:
        _log.error("Nutshell submission failed: %s", type(exc).__name__)
        raise NutshellError("Submission failed") from None
    _log.info("Nutshell submission succeeded; named assignee=%s", bool(name))
    return name
