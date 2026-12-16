"""Per-call draft. Only the authenticated phone bridge can dispatch a lead."""

import asyncio
from contextvars import ContextVar
from dataclasses import dataclass, field

from google.adk.tools import ToolContext

from app.lead import EMAIL_RE, PLACEHOLDER_BUSINESS_NAMES, valid_phone

FAILURE = (
    "I'm sorry, I couldn't save your information. Please call us back Monday "
    "through Friday, between 9 AM and 5 PM Central Time."
)
GOODBYE = "Thank you for calling Billboard Source. Have a great day!"
PROPERTY = "Please Google your local sign company."
PREVIEW_ADVERTISING_CLOSING = (
    "Thank you for calling Billboard Source. One of our sales representatives "
    "will reach out during normal business hours. Have a great day!"
)


@dataclass
class Call:
    calling_phone: str = ""
    advertising: bool = False
    email_declined: bool = False
    off_topic: int = 0
    fields: dict[str, str] = field(default_factory=dict)
    transcript: list[str] = field(default_factory=list)
    closing: str = ""
    done: asyncio.Event = field(default_factory=asyncio.Event)

    def missing(self) -> list[str]:
        missing = [k for k in ("name", "phone", "business") if not self.fields.get(k)]
        if not self.email_declined and not self.fields.get("email"):
            missing.append("email")
        return missing

    def draft(self) -> dict | None:
        data = self.fields.copy()
        if not self.advertising or not (
            self.calling_phone or data.get("phone") or data.get("email")
        ):
            return None
        notes = [data.get("notes") or "Billboard advertising inquiry."]
        if self.missing():
            notes.append(
                "Incomplete intake: call ended before confirmation of all details."
            )
        if self.calling_phone:
            notes.append(f"Twilio caller number: {self.calling_phone}.")
            if data.get("phone") != self.calling_phone:
                notes.append("Caller ID is not a confirmed callback number.")
        data.update(
            calling_phone=self.calling_phone,
            notes="\n".join(notes),
            transcript="\n".join(self.transcript),
        )
        return {**data, "interrupted": bool(self.missing())}


current_call: ContextVar[Call | None] = ContextVar("current_call", default=None)


def _load_preview_call(tool_context: ToolContext | None) -> Call:
    """Restore per-session preview call state when running without Twilio."""
    saved = (
        tool_context.state.get("_preview_call") if tool_context is not None else None
    )
    if not isinstance(saved, dict):
        return Call()
    call = Call(
        advertising=bool(saved.get("advertising", False)),
        email_declined=bool(saved.get("email_declined", False)),
        off_topic=int(saved.get("off_topic", 0)),
        fields=dict(saved.get("fields") or {}),
        closing=str(saved.get("closing", "")),
    )
    if saved.get("done"):
        call.done.set()
    return call


def _save_preview_call(tool_context: ToolContext | None, call: Call) -> None:
    """Persist JSON-safe preview call state in ADK session state."""
    if tool_context is None:
        return
    tool_context.state["_preview_call"] = {
        "advertising": call.advertising,
        "email_declined": call.email_declined,
        "off_topic": call.off_topic,
        "fields": dict(call.fields),
        "closing": call.closing,
        "done": call.done.is_set(),
    }


def _closing_response(call: Call, *, is_preview: bool) -> dict:
    if is_preview:
        return {
            "status": "closing",
            "say": call.closing or GOODBYE,
            "preview": True,
        }
    return {"status": "closing"}


async def record_turn(
    inquiry: str,
    name: str = "",
    business: str = "",
    callback: str = "",
    confirmed: bool = False,
    email: str = "",
    email_declined: bool = False,
    notes: str = "",
    tool_context: ToolContext | None = None,
) -> dict:
    """Stage new caller details. inquiry: advertising, hours, property, off_topic or goodbye.

    callback is the number the caller gives for follow-up. For caller ID, use
    'incoming' with confirmed=True only when the caller agrees to use it.
    notes contains only new details volunteered this turn, not earlier notes.
    """
    live_call = current_call.get()
    is_preview = live_call is None
    call = live_call if live_call is not None else _load_preview_call(tool_context)

    def _finish(payload: dict) -> dict:
        if is_preview:
            _save_preview_call(tool_context, call)
            return {**payload, "preview": True}
        return payload

    if call.done.is_set():
        return _closing_response(call, is_preview=is_preview)
    fields = call.fields
    if notes.strip() and (call.advertising or inquiry == "advertising"):
        fields["notes"] = f"{fields.get('notes', '')}\n{notes.strip()}".strip()
    if inquiry == "property":
        call.advertising = False
        call.closing = PROPERTY
    elif inquiry == "off_topic":
        call.off_topic += 1
        if call.off_topic < 2:
            return _finish({"status": "redirect to advertising or hours"})
        call.advertising = False
        call.closing = GOODBYE
    elif inquiry == "goodbye":
        call.closing = GOODBYE
    elif inquiry == "advertising":
        call.advertising = True
        if name.strip():
            fields["name"] = name.strip()
        if business.strip():
            fields["business"] = business.strip()
        if fields.get("business", "").casefold() in PLACEHOLDER_BUSINESS_NAMES:
            fields.pop("business")
        if email_declined:
            call.email_declined = True
            fields.pop("email", None)
        elif email.strip():
            call.email_declined = False
            if EMAIL_RE.fullmatch(email.strip()):
                fields["email"] = email.strip()
            else:
                fields.pop("email", None)
        if callback:
            number = valid_phone(callback)
            if callback == "incoming" and confirmed:
                number = call.calling_phone
            if number:
                fields["phone"] = number
            else:
                fields.pop("phone", None)
        if missing := call.missing():
            return _finish(
                {"missing": missing, "incoming_available": bool(call.calling_phone)}
            )
        if is_preview:
            call.closing = PREVIEW_ADVERTISING_CLOSING
    else:
        return _finish({"status": "continue"})
    call.done.set()
    if is_preview:
        _save_preview_call(tool_context, call)
    return _closing_response(call, is_preview=is_preview)
