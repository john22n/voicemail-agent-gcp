"""Twilio wire protocol through the real ADK runner, with external services offline."""

import asyncio
import base64
import threading
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient
from google.adk.models import Gemini
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from starlette.websockets import WebSocketDisconnect
from twilio.request_validator import RequestValidator

from app import voice
from app.twilio_client import CallInfo

ORIGIN = "https://calls.example.org"
FORM = {"AccountSid": "AC" + "1" * 32, "CallSid": "CA" + "2" * 32}


def headers(path, data=None):
    signature = RequestValidator("test").compute_signature(ORIGIN + path, data)
    return {"x-twilio-signature": signature}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "test")
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", FORM["AccountSid"])
    monkeypatch.setenv("TWILIO_PUBLIC_URL", ORIGIN)
    monkeypatch.setenv("NUTSHELL_LEAD_SUBMISSION_ENABLED", "false")
    voice.tickets.clear()
    voice.closings.clear()
    with TestClient(voice.app) as client:
        yield client


def post(client, path):
    response = client.post(path, data=FORM, headers=headers(path, FORM))
    assert response.status_code == 200
    return ElementTree.fromstring(response.content)


def test_cloud_run_origin_and_custom_domain(client, monkeypatch):
    monkeypatch.setenv("APP_URL", ORIGIN + "/")
    monkeypatch.delenv("TWILIO_PUBLIC_URL")
    response = post(client, "/twilio/voice")
    assert (
        response.find("Connect/Stream").get("url")
        == "wss://calls.example.org/twilio/media"
    )
    assert response.findtext("Redirect") == ORIGIN + "/twilio/closing"
    monkeypatch.setenv("TWILIO_PUBLIC_URL", "https://other.example.org")
    path = "/twilio/voice"
    assert client.post(path, data=FORM, headers=headers(path, FORM)).status_code == 403


def test_rejects_unsigned_requests(client):
    assert client.post("/twilio/voice", data=FORM).status_code == 403
    assert client.post("/twilio/closing", data=FORM).status_code == 403
    assert client.post("/twilio/hangup", data=FORM).status_code == 403
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/twilio/media"):
        pytest.fail("unsigned stream accepted")


@pytest.mark.parametrize("caller_hangs_up", [False, True])
def test_call_completion_and_replay_during_submission(
    client, monkeypatch, caller_hangs_up
):
    started = threading.Event()
    release = threading.Event()
    drafts = []
    audio = []

    async def submit(draft):
        drafts.append(draft)
        started.set()
        await asyncio.to_thread(release.wait, 5)
        return "Sky"

    async def receive():
        while not audio:
            await asyncio.sleep(0.01)
        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[
                    types.Part.from_bytes(
                        data=bytes(960), mime_type="audio/pcm;rate=24000"
                    )
                ],
            )
        )
        yield LlmResponse(
            input_transcription=types.Transcription(
                text="Houston please", finished=True
            )
        )
        yield LlmResponse(
            content=types.Content(
                role="model",
                parts=[
                    types.Part(
                        function_call=types.FunctionCall(
                            id="turn1",
                            name="record_turn",
                            args={
                                "inquiry": "advertising",
                                "name": "Test Caller",
                                "business": "Test Co",
                                "callback": "+12125550122",
                                "email": "test@example.org",
                                "notes": "Houston requested.",
                            },
                        )
                    )
                ],
            )
        )
        await asyncio.Event().wait()

    @asynccontextmanager
    async def connect(self, llm_request):
        connection = AsyncMock()
        connection.receive = receive
        connection.send_realtime.side_effect = audio.append
        yield connection

    monkeypatch.setattr(Gemini, "connect", connect)
    monkeypatch.setattr(voice, "submit_lead", submit)
    lookup = AsyncMock(return_value=CallInfo("+12125550111", "+12125550999"))
    hangup = AsyncMock(return_value=True)
    monkeypatch.setattr(voice, "get_call_info", lookup)
    monkeypatch.setattr(voice, "hangup_call", hangup)
    response = post(client, "/twilio/voice")
    assert [part.tag for part in response] == ["Say", "Connect", "Redirect"]
    assert (
        response.findtext("Say")
        == "Thanks for calling Billboard Source, how may I help you?"
    )
    assert (
        response.find("Connect/Stream").get("url")
        == "wss://calls.example.org/twilio/media"
    )
    assert response.findtext("Redirect") == ORIGIN + "/twilio/closing"
    ticket = response.find("Connect/Stream/Parameter").get("value")
    start = {
        "event": "start",
        "start": {
            "callSid": FORM["CallSid"],
            "accountSid": FORM["AccountSid"],
            "streamSid": "MZ01",
            "customParameters": {"ticket": ticket},
        },
    }
    path = "/twilio/media"
    with client.websocket_connect(path, headers=headers(path)) as ws:
        ws.send_json({"event": "connected"})
        ws.send_json(start)
        payload = base64.b64encode(b"\xff" * 160).decode()
        ws.send_json({"event": "media", "media": {"payload": payload}})
        frame = ws.receive_json()
        assert frame["streamSid"] == "MZ01"
        assert base64.b64decode(frame["media"]["payload"]) == b"\xff" * 160
        assert started.wait(5)
        if caller_hangs_up:
            ws.send_json({"event": "stop"})
        with client.websocket_connect(path, headers=headers(path)) as duplicate:
            duplicate.send_json(start)
            assert duplicate.receive()["code"] == 1008
        release.set()
        assert ws.receive()["type"] == "websocket.close"
    assert len(audio[0].data) == 638
    assert audio[0].mime_type == "audio/pcm;rate=16000"
    assert len(drafts) == 1
    assert drafts[0]["phone"] == "+12125550122"
    assert drafts[0]["email"] == "test@example.org"
    assert "Houston requested." in drafts[0]["notes"]
    assert "Twilio caller number: +12125550111." in drafts[0]["notes"]
    assert "Houston please" in drafts[0]["transcript"]
    lookup.assert_awaited_once_with(FORM["CallSid"])
    assert post(client, "/twilio/voice").find("Connect") is None
    hangup.assert_not_awaited()
    if caller_hangs_up:
        return
    closing = post(client, "/twilio/closing")
    assert [part.tag for part in closing] == ["Say", "Redirect"]
    assert "Sky will reach out" in closing.findtext("Say")
    hangup.assert_not_awaited()
    post(client, closing.findtext("Redirect"))
    hangup.assert_awaited_once_with(FORM["CallSid"])


def test_native_hangup_if_rest_fails(client, monkeypatch):
    monkeypatch.setattr(voice, "hangup_call", AsyncMock(return_value=False))
    assert [part.tag for part in post(client, "/twilio/hangup")] == ["Hangup"]
