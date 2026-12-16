"""Public Twilio endpoints. Keep the ADK development server private."""

import asyncio
import audioop
import base64
import logging
import os
import re
import secrets
from contextlib import aclosing

from cachetools import TTLCache
from fastapi import (
    FastAPI,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from google.adk.agents.live_request_queue import LiveRequestQueue
from google.adk.agents.run_config import RunConfig
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from starlette.datastructures import FormData, Headers
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import VoiceResponse

from app.agent import app as agent
from app.nutshell import NutshellError, submit_lead
from app.tools import FAILURE, Call, current_call
from app.twilio_client import get_call_info, hangup_call

app = FastAPI(openapi_url=None)
audit = logging.getLogger("VOICEMAIL_AUDIT_LOG")
TWILIO_VOICE = "Polly.Joanna"
# One worker owns the handshake, media stream and final TwiML for each call.
# A consumed nonce remains a tombstone, never a stored lead or transcript.
tickets = TTLCache(maxsize=10000, ttl=86400)
closings = TTLCache(maxsize=1000, ttl=120)


def public_origin() -> str:
    return (os.getenv("TWILIO_PUBLIC_URL") or os.getenv("APP_URL", "")).rstrip("/")


def authenticated(headers: Headers, path: str, form: FormData | None = None) -> bool:
    token = os.getenv("TWILIO_AUTH_TOKEN")
    origin = public_origin()
    if (
        not token
        or not origin.startswith("https://")
        or not os.getenv("TWILIO_ACCOUNT_SID")
    ):
        return False
    signature = headers.get("x-twilio-signature", "")
    validator = RequestValidator(token)
    return validator.validate(origin + path, form, signature) or (
        form is None and validator.validate("wss://" + origin[8:] + path, {}, signature)
    )


async def signed_call(request: Request) -> str:
    form = await request.form()
    sid = str(form.get("CallSid", ""))
    if (
        not authenticated(request.headers, request.url.path, form)
        or form.get("AccountSid") != os.environ["TWILIO_ACCOUNT_SID"]
        or not re.fullmatch(r"CA[0-9a-fA-F]{32}", sid)
    ):
        raise HTTPException(403)
    return sid


@app.post("/twilio/voice")
async def answer(request: Request) -> Response:
    sid = await signed_call(request)
    ticket = tickets.setdefault(sid, secrets.token_urlsafe())
    response = VoiceResponse()
    if ticket:
        origin = public_origin()
        response.say(
            "Thanks for calling Billboard Source, how may I help you?",
            voice=TWILIO_VOICE,
            language="en-US",
        )
        stream = response.connect().stream(url=f"wss://{origin[8:]}/twilio/media")
        stream.parameter(name="ticket", value=ticket)
        # Twilio resumes this document only after the bidirectional stream closes.
        response.redirect(f"{origin}/twilio/closing", method="POST")
    else:
        response.hangup()
    return Response(str(response), media_type="application/xml")


@app.post("/twilio/closing")
async def closing(request: Request) -> Response:
    sid = await signed_call(request)
    response = VoiceResponse()
    response.say(closings.get(sid, FAILURE), voice=TWILIO_VOICE, language="en-US")
    # Twilio requests the next document only after Say finishes playing.
    response.redirect("/twilio/hangup", method="POST")
    return Response(str(response), media_type="application/xml")


@app.post("/twilio/hangup")
async def hangup(request: Request) -> Response:
    sid = await signed_call(request)
    await hangup_call(sid)
    response = VoiceResponse()
    response.hangup()
    return Response(str(response), media_type="application/xml")


async def receive_audio(ws: WebSocket, queue: LiveRequestQueue) -> None:
    state = None
    async for frame in ws.iter_json():
        if frame["event"] == "stop":
            return
        if frame["event"] == "media":
            raw = base64.b64decode(frame["media"]["payload"], validate=True)
            pcm, state = audioop.ratecv(
                audioop.ulaw2lin(raw, 2), 2, 1, 8000, 16000, state
            )
            queue.send_realtime(types.Blob(data=pcm, mime_type="audio/pcm;rate=16000"))


async def converse(
    ws: WebSocket, stream: str, call: Call, queue: LiveRequestQueue
) -> None:
    current_call.set(call)
    sessions = InMemorySessionService()
    session = await sessions.create_session(app_name=agent.name, user_id="caller")
    runner = Runner(app=agent, session_service=sessions)
    events = runner.run_live(
        user_id="caller",
        session_id=session.id,
        live_request_queue=queue,
        run_config=RunConfig(response_modalities=["AUDIO"]),
    )
    state = None
    async with aclosing(events):
        async for event in events:
            if event.error_code:
                audit.error("Live model error")
                return
            if event.interrupted:
                await ws.send_json({"event": "clear", "streamSid": stream})
                state = None
            for speaker, text in (
                ("Caller", event.input_transcription),
                ("Assistant", event.output_transcription),
            ):
                if text and text.finished and text.text:
                    call.transcript.append(f"{speaker}: {text.text}")
            if call.done.is_set():
                return
            if not event.content:
                continue
            for part in event.content.parts or []:
                blob = part.inline_data
                if (
                    blob
                    and blob.data
                    and (blob.mime_type or "").startswith("audio/pcm")
                ):
                    pcm, state = audioop.ratecv(blob.data, 2, 1, 24000, 8000, state)
                    payload = base64.b64encode(audioop.lin2ulaw(pcm, 2)).decode()
                    await ws.send_json(
                        {
                            "event": "media",
                            "streamSid": stream,
                            "media": {"payload": payload},
                        }
                    )


async def finish(call: Call) -> str:
    draft = call.draft()
    if not draft:
        if call.advertising:
            audit.info("Skipped advertising intake without contact details")
        return call.closing or FAILURE
    try:
        owner = await submit_lead(draft)
    except NutshellError:
        return FAILURE
    return (
        f"Thank you for calling Billboard Source. {owner or 'One of our sales representatives'} "
        "will reach out during normal business hours. Have a great day!"
    )


async def bridge(ws: WebSocket, sid: str, stream: str) -> None:
    info = await get_call_info(sid)
    call = Call(calling_phone=info.from_number if info and info.from_number else "")
    queue = LiveRequestQueue()
    tasks = [
        asyncio.create_task(receive_audio(ws, queue)),
        asyncio.create_task(converse(ws, stream, call, queue)),
        asyncio.create_task(call.done.wait()),
    ]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED, timeout=900)
    finally:
        queue.close()
        for task in tasks:
            task.cancel()
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for result in results:
            if isinstance(result, Exception) and not isinstance(
                result, WebSocketDisconnect
            ):
                audit.error("Voice stream failed: %s", type(result).__name__)
        # Both disconnect and completion converge here. No listener can dispatch twice.
        closings[sid] = await finish(call)


@app.websocket("/twilio/media")
async def media(ws: WebSocket) -> None:
    if not authenticated(ws.headers, ws.url.path):
        await ws.close(code=1008)
        return
    await ws.accept()
    try:
        async with asyncio.timeout(10):
            first = await ws.receive_json()
            if first["event"] == "connected":
                first = await ws.receive_json()
            start = first["start"]
            sid = start["callSid"]
            ticket = tickets.get(sid)
            if (
                first["event"] != "start"
                or start["accountSid"] != os.environ["TWILIO_ACCOUNT_SID"]
                or not ticket
                or not secrets.compare_digest(
                    ticket, start["customParameters"]["ticket"]
                )
            ):
                await ws.close(code=1008)
                return
            stream = start["streamSid"]
            tickets[sid] = None
    except (KeyError, ValueError, TypeError, TimeoutError):
        await ws.close(code=1008)
        return
    except WebSocketDisconnect:
        return
    await bridge(ws, sid, stream)
    await ws.close()
