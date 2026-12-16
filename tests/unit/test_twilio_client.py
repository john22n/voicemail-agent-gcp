from unittest.mock import AsyncMock, patch

import pytest

from app.twilio_client import CallInfo, get_call_info, hangup_call

pytestmark = pytest.mark.asyncio
ACCOUNT = "AC" + "1" * 32
SID = "CA" + "2" * 32
URL = f"https://api.twilio.com/2010-04-01/Accounts/{ACCOUNT}/Calls/{SID}.json"


@pytest.fixture
def request_call(monkeypatch):
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", ACCOUNT)
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "test")
    with patch("app.twilio_client.aiohttp.ClientSession") as session:
        session.return_value.__aenter__.return_value = session.return_value
        request = session.return_value.request
        response = request.return_value.__aenter__.return_value
        response.status = 200
        response.json = AsyncMock()
        yield request, response


async def test_lookup_keeps_destination_separate(request_call):
    request, response = request_call
    response.json.return_value = {"from": "+12125550111", "to": "+12125550999"}
    assert await get_call_info(SID) == CallInfo("+12125550111", "+12125550999")
    request.assert_called_once_with("GET", URL, data=None, allow_redirects=False)
    response.json.return_value["from"] = "anonymous"
    assert await get_call_info(SID) == CallInfo(None, "+12125550999")


async def test_hangup_completes_the_same_call(request_call):
    request, response = request_call
    response.json.return_value = {"status": "completed"}
    assert await hangup_call(SID)
    request.assert_called_once_with(
        "POST", URL, data={"Status": "completed"}, allow_redirects=False
    )


async def test_provider_failures(request_call):
    request, response = request_call
    response.status = 403
    assert await get_call_info(SID) is None
    request.side_effect = TimeoutError
    assert not await hangup_call(SID)


async def test_missing_configuration_or_sid_skips_request(request_call, monkeypatch):
    request, _ = request_call
    assert not await hangup_call(None)
    monkeypatch.delenv("TWILIO_AUTH_TOKEN")
    assert await get_call_info(SID) is None
    request.assert_not_called()
