# Twilio Call Log Intake

Procedure for capturing caller metadata from Twilio (such as the phone number used to place the call) and sending it to the Nutshell CRM lead.

## Workflow

1. **Fetch Twilio Call Metadata**: Using the call's Twilio `CallSid`, retrieve the call record from Twilio's Calls API (`get_call_info` in `voicemail-agent/src/data_source/twilio.py`) to obtain the caller's `from` number (`from_number`) and dialed `to` number (`to_number`).
2. **Stage Caller Number**: Save `from_number` as `calling_phone` in `flow_manager.state`.
   - If the caller asks to be called back at the number they are calling from—or does not supply another phone number—confirm whether `calling_phone` is a good callback number.
3. **Send to the Nutshell Lead**:
   - Send the confirmed callback phone number as the Nutshell contact's primary phone (`phone`).
   - Include `calling_phone` in `call_summary` (`Twilio caller number: <calling_phone>.`), which is sent to Nutshell as the `"Notes:"` custom field and the `"--- CALL SUMMARY ---"` note alongside the call transcript.

## Fallbacks

- **Missing Twilio call info**: When `get_call_info` returns `None` (missing `TWILIO_ACCOUNT_SID`/`TWILIO_AUTH_TOKEN`, missing `CallSid`, or local eval mode) or `from_number` is empty, ask the caller directly for their callback phone number and omit `Twilio caller number` from `call_summary`.
