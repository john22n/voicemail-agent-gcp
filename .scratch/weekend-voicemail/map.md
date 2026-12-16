# Weekend voicemail agent

Label: wayfinder:map

## Destination

Define how the agents-cli voice agent answers every weekend call routed by Twilio and hands advertising inquiries to Nutshell.

## Notes

Use the [voicemail skill](../../skills/SKILL.md) and its references for call behavior. Explicit caller-intake decisions below supersede conflicting defaults. Keep local testing on mock dispatch.

## Decisions so far

- [Interrupted advertising intake](issues/01-interrupted-intake.md): Send partial advertising leads and attach Twilio caller ID separately from the confirmed callback number.
- [Advertising calls without contact details](issues/02-no-contact.md): Skip Nutshell when sales has no usable phone number or email.
- [Failed Nutshell handoff](issues/03-failed-handoff.md): Log the failure without caller details and discard the draft without retries or alerts.
- [Caller message after a failed handoff](issues/04-failure-message.md): Ask callers to call back during office hours if submission fails.
- [Closing a successful call](issues/05-successful-close.md): Thank the caller, explain who will follow up, and disconnect after playback finishes.
- [Disconnect during submission](issues/06-disconnect-during-submission.md): Allow one submission attempt per CallSid, including during hangup.

## Not yet specified

None.

## Out of scope

Changing weekday routing or quoting prices and inventory.
