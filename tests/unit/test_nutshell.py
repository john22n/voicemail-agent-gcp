"""Offline coverage of the REST boundary, including partial writes."""

import logging
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest

from app.nutshell import NutshellError, submit_lead

pytestmark = pytest.mark.asyncio


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("NUTSHELL_LEAD_SUBMISSION_ENABLED", "true")
    monkeypatch.setenv("NUTSHELL_EMAIL", "sales@example.org")
    monkeypatch.setenv("NUTSHELL_API_KEY", "test-token")
    monkeypatch.delenv("NUTSHELL_SOURCE_ID", raising=False)
    with patch("app.nutshell.aiohttp.ClientSession") as session:
        session.return_value.__aenter__.return_value = session.return_value
        yield session


def response(data=None, status=201):
    manager = MagicMock()
    manager.__aenter__.return_value = MagicMock(
        status=status, json=AsyncMock(return_value=data)
    )
    return manager


async def test_disabled_by_default(client, monkeypatch):
    monkeypatch.delenv("NUTSHELL_LEAD_SUBMISSION_ENABLED")
    assert (
        await submit_lead(
            {"phone": "+12125550101", "interrupted": True, "notes": "Test"}
        )
        is None
    )
    client.assert_not_called()


async def test_enabled_requires_credentials(client, monkeypatch):
    monkeypatch.delenv("NUTSHELL_API_KEY")
    with pytest.raises(NutshellError):
        await submit_lead(
            {"phone": "+12125550101", "interrupted": True, "notes": "Test"}
        )
    client.assert_not_called()


async def test_full_lead(client, monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    monkeypatch.setenv("NUTSHELL_SOURCE_ID", "4-sources")
    request = client.return_value.__aenter__.return_value.request
    request.side_effect = [
        response({"accounts": [{"id": "1-accounts"}]}),
        response({"contacts": [{"id": "2-contacts"}]}, 200),
        response({"leads": [{"id": "3-leads", "links": {"owner": "5-users"}}]}),
        response(),
        response({"users": [{"name": "Sky"}]}, 200),
    ]
    notes = "Twilio caller number: +12125550102."
    draft = {
        "name": "Morgan",
        "business": "Example Studio",
        "email": "caller@example.org",
        "phone": "+12125550101",
        "calling_phone": "+12125550102",
        "notes": notes,
        "billboard_location": "Chicago",
        "transcript": "Looking for a billboard.",
    }
    assert await submit_lead(draft) == "Sky"
    assert all(value not in caplog.text for value in draft.values())
    auth = client.call_args.kwargs["headers"]["Authorization"]
    assert auth == aiohttp.encode_basic_auth("sales@example.org", "test-token")
    calls = request.call_args_list
    assert [call.args for call in calls] == [
        ("POST", "https://app.nutshell.com/rest/accounts"),
        ("POST", "https://app.nutshell.com/rest/contacts"),
        ("POST", "https://app.nutshell.com/rest/leads"),
        ("POST", "https://app.nutshell.com/rest/notes"),
        ("GET", "https://app.nutshell.com/rest/users/5-users"),
    ]
    assert calls[0].kwargs["json"] == {"accounts": [{"name": "Example Studio"}]}
    assert calls[1].kwargs["json"]["contacts"] == [
        {
            "name": "Morgan",
            "emails": [{"value": "caller@example.org", "isPrimary": True}],
            "phones": [{"value": "+12125550101", "isPrimary": True}],
        }
    ]
    assert calls[2].kwargs["json"]["leads"] == [
        {
            "description": "Example Studio",
            "links": {
                "accounts": ["1-accounts"],
                "contacts": ["2-contacts"],
                "sources": ["4-sources"],
            },
            "customFields": {
                "Notes:": notes,
                "Target Market(s) - City/State/Area": "Chicago",
            },
        }
    ]
    assert calls[3].kwargs["json"]["data"] == {
        "links": {"parent": "3-leads"},
        "body": f"--- CALL SUMMARY ---\n\n{notes}\n\n--- CALL TRANSCRIPT ---\n\nLooking for a billboard.",
    }


@pytest.mark.parametrize("key", ["calling_phone", "unconfirmed_phone"])
async def test_notes_only_no_empty_entities(client, key):
    request = client.return_value.__aenter__.return_value.request
    request.side_effect = [response({"id": "1-leads"}), response()]
    notes = "Unconfirmed: +12125550101"
    draft = {
        key: "+12125550101",
        "phone": " ",
        "name": "",
        "notes": notes,
        "interrupted": True,
    }
    assert await submit_lead(draft) is None
    lead, note = request.call_args_list
    assert lead.kwargs["json"] == {"leads": [{"customFields": {"Notes:": notes}}]}
    assert note.kwargs["json"]["data"]["body"] == f"--- CALL SUMMARY ---\n\n{notes}"


async def test_email_only_and_inline_name(client):
    request = client.return_value.__aenter__.return_value.request
    request.side_effect = [
        response({"id": "1-contacts"}),
        response({"id": "2-leads", "assignee": {"name": " Sky "}}),
        response(),
    ]
    assert (
        await submit_lead(
            {"email": "caller@example.org", "interrupted": True, "notes": "Test"}
        )
        == "Sky"
    )
    contact, lead, note = request.call_args_list
    assert contact.kwargs["json"]["contacts"] == [
        {"emails": [{"value": "caller@example.org", "isPrimary": True}]}
    ]
    assert lead.kwargs["json"] == {
        "leads": [
            {"links": {"contacts": ["1-contacts"]}, "customFields": {"Notes:": "Test"}}
        ]
    }
    assert note.kwargs["json"]["data"]["links"]["parent"] == "2-leads"


async def test_failed_owner_read_is_still_success(client):
    request = client.return_value.__aenter__.return_value.request
    request.side_effect = [
        response({"id": "2-leads", "links": {"owner": "5-users"}}),
        response(),
        TimeoutError(),
    ]
    assert (
        await submit_lead(
            {
                "calling_phone": "+12125550101",
                "notes": "Twilio: +12125550101",
                "interrupted": True,
            }
        )
        is None
    )
    assert request.call_count == 3


@pytest.mark.parametrize(
    "failure",
    [response(status=503), response({"leads": []}), aiohttp.ClientError("private")],
)
async def test_failure_stops_without_retry_or_leak(client, caplog, failure):
    request = client.return_value.__aenter__.return_value.request
    request.side_effect = [response({"id": "1-contacts"}), failure]
    with pytest.raises(NutshellError) as exc:
        await submit_lead(
            {"email": "private@example.org", "notes": "private", "interrupted": True}
        )
    assert request.call_count == 2
    assert "private" not in caplog.text + str(exc.value)
