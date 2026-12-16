from unittest.mock import AsyncMock

import pytest

from app import voice
from app.lead import validate_draft
from app.tools import FAILURE, GOODBYE, PROPERTY, Call, current_call, record_turn

pytestmark = pytest.mark.asyncio


@pytest.fixture
def call(monkeypatch):
    call = Call()
    token = current_call.set(call)
    monkeypatch.setattr(voice, "submit_lead", AsyncMock(return_value=None))
    yield call
    current_call.reset(token)


async def test_partial_from_caller_id_only(call):
    call.calling_phone = "+12125550123"
    await record_turn("advertising", business="N/A")
    assert not call.done.is_set()
    assert "sales representatives" in await voice.finish(call)
    voice.submit_lead.assert_awaited_once()
    draft = voice.submit_lead.await_args.args[0]
    errors, _, payloads = validate_draft(draft)
    assert not errors
    assert set(payloads) == {"lead", "note"}
    assert call.calling_phone in payloads["note"]["data"]["body"]
    assert validate_draft({**draft, "interrupted": False})[0]


async def test_anonymous_inquiry_and_invalid_contact(call):
    await record_turn("advertising", name="Test Person", callback="private")
    await voice.finish(call)
    voice.submit_lead.assert_not_awaited()


async def test_email_and_volunteered_notes(call):
    first = await record_turn("advertising", notes="Houston near I-10.")
    assert first["missing"] == ["name", "phone", "business", "email"]
    second = await record_turn("advertising", name="Jamie", callback="5125550199")
    assert second["missing"] == ["business", "email"]
    third = await record_turn("advertising", business="Example", email="jamie@")
    assert third["missing"] == ["email"]
    done = await record_turn(
        "advertising", email="jamie@example.org", notes="Starts in May."
    )
    assert done == {"status": "closing"}
    draft = call.draft()
    assert draft["interrupted"] is False
    errors, _, payloads = validate_draft(draft)
    assert not errors
    assert "Houston near I-10.\nStarts in May." in payloads["note"]["data"]["body"]
    assert payloads["contact"]["contacts"] == [
        {
            "name": "Jamie",
            "phones": [{"value": "5125550199", "isPrimary": True}],
            "emails": [{"value": "jamie@example.org", "isPrimary": True}],
        }
    ]


async def test_email_only_partial_keeps_last_note(call):
    await record_turn("advertising", email="jamie@example.org")
    await record_turn("goodbye", notes="Email after noon.")
    draft = call.draft()
    assert draft["interrupted"] is True
    assert "Email after noon." in draft["notes"]
    assert not validate_draft(draft)[0]


@pytest.mark.parametrize("route", ["property", "hours", "off_topic"])
async def test_non_sales_calls_never_submit(call, route):
    call.calling_phone = "+12125550123"
    if route == "property":
        await record_turn("advertising")
    await record_turn(route)
    if route != "property":
        assert not call.done.is_set()
        await record_turn("goodbye" if route == "hours" else "off_topic")
    assert call.done.is_set()
    assert await voice.finish(call) == (PROPERTY if route == "property" else GOODBYE)
    voice.submit_lead.assert_not_awaited()


async def test_corrected_details_and_failure(call):
    call.calling_phone = "+12125550123"
    missing = await record_turn(
        "advertising",
        name="Jamie Smith",
        business="none",
        email_declined=True,
    )
    assert missing["missing"] == ["phone", "business"]
    await record_turn("advertising", business="Example", callback="incoming")
    assert not call.done.is_set()
    await record_turn("advertising", callback="incoming", confirmed=True)
    assert call.done.is_set()
    assert call.draft()["phone"] == call.calling_phone
    voice.submit_lead.side_effect = voice.NutshellError()
    assert await voice.finish(call) == FAILURE
    voice.submit_lead.assert_awaited_once()


async def test_preview_mode_property_and_advertising():
    class _Ctx:
        def __init__(self):
            self.state = {}

    ctx = _Ctx()
    prop = await record_turn("property", tool_context=ctx)
    assert prop == {"status": "closing", "say": PROPERTY, "preview": True}
    # Subsequent turns in preview remain closed with the property closing message.
    assert await record_turn("advertising", tool_context=ctx) == prop

    adv_ctx = _Ctx()
    first = await record_turn("advertising", name="Alex Rivera", tool_context=adv_ctx)
    assert first["missing"] == ["phone", "business", "email"]
    assert first["preview"] is True
    done = await record_turn(
        "advertising",
        business="Rivera Co",
        callback="5125550199",
        email="alex@example.org",
        tool_context=adv_ctx,
    )
    assert done["status"] == "closing"
    assert "sales representatives" in done["say"]
    assert done["preview"] is True
