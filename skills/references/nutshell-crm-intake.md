# Nutshell CRM Intake

Procedure for submitting a billboard advertising caller's information to Nutshell CRM and responding with the assigned salesperson's name.

## Workflow

1. **Collect Caller Information**: Gather the caller's full name, business name, email address, and confirmed callback phone number (see [lead-collection-and-voice.md](./lead-collection-and-voice.md)).
2. **Submit Lead to Nutshell CRM**: Send the collected caller information—along with any Twilio call log details (see [twilio-call-log.md](./twilio-call-log.md))—to Nutshell CRM (`submit_nutshell_lead` in `voicemail-agent/src/flows/tools.py` and `create_nutshell_lead` in `voicemail-agent/src/data_source/nutshell.py`).
3. **Read Next Salesperson in Queue**: Retrieve the round-robin assigned owner from the created Nutshell lead (`assignee.name`).
4. **Respond to Caller**: Tell the caller the assigned salesperson's name and that they will reach out soon during normal business hours.
   - Example: `"Sky will reach out to you soon."`

## Fallbacks & Guardrails

- **Saved or simulated**: Thank the caller and name the assigned salesperson, or say “One of our sales representatives” if unavailable. Say they will reach out during normal business hours. Finish with “Have a great day!” and hang up after playback.
- **Failed submission**: Discard the draft without retrying. If still connected, say “I'm sorry, I couldn't save your information. Please call us back Monday through Friday, between 9 AM and 5 PM Central Time.” Then hang up.
- **Interrupted intake**: Submit only if a usable email, caller-supplied number or Twilio calling number is available. Keep unconfirmed numbers in notes only.
- **PII-free audit logs**: Keep `VOICEMAIL_AUDIT_LOG` lifecycle events strictly free of caller PII (log booleans/lead IDs/error types only).
- **Property inquiries**: Never submit a Nutshell lead when `inquiry_type == "property"`; route the caller to Google their local sign company and hang up.
