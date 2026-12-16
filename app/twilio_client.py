"""Twilio Calls API for the authenticated voice bridge."""

import logging
import os
import re
from dataclasses import dataclass

import aiohttp

from app.lead import valid_phone

audit = logging.getLogger("VOICEMAIL_AUDIT_LOG")


@dataclass(frozen=True)
class CallInfo:
    from_number: str | None
    to_number: str | None


async def _request_call(
    call_sid: str | None, *, data: dict[str, str] | None = None
) -> dict | None:
    if not call_sid or not re.fullmatch(r"CA[0-9a-fA-F]{32}", call_sid):
        return None
    account = os.getenv("TWILIO_ACCOUNT_SID")
    token = os.getenv("TWILIO_AUTH_TOKEN")
    if not account or not token:
        audit.warning("Missing Twilio credentials")
        return None

    url = f"https://api.twilio.com/2010-04-01/Accounts/{account}/Calls/{call_sid}.json"
    method = "POST" if data is not None else "GET"
    try:
        async with aiohttp.ClientSession(
            headers={"Authorization": aiohttp.encode_basic_auth(account, token)},
            timeout=aiohttp.ClientTimeout(total=3),
        ) as client:
            async with client.request(
                method, url, data=data, allow_redirects=False
            ) as response:
                if response.status != 200:
                    audit.warning(
                        "Twilio Calls %s failed (%s)", method, response.status
                    )
                    return None
                result = await response.json()
                return result if isinstance(result, dict) else None
    except (aiohttp.ClientError, TimeoutError, ValueError):
        audit.warning("Twilio Calls %s failed", method)
        return None


async def get_call_info(call_sid: str | None) -> CallInfo | None:
    result = await _request_call(call_sid)
    if result is None:
        return None

    def number(key: str) -> str | None:
        value = result.get(key)
        return (valid_phone(value) or None) if isinstance(value, str) else None

    return CallInfo(from_number=number("from"), to_number=number("to"))


async def hangup_call(call_sid: str | None) -> bool:
    result = await _request_call(call_sid, data={"Status": "completed"})
    return result is not None and result.get("status") == "completed"
