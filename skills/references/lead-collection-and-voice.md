# Lead Collection & Voice Rules

Rules for collecting billboard advertising leads and formatting spoken responses (`voicemail-agent/src/system_prompts/voicemail.py` and `voicemail-agent/src/flows/voicemail.py`).

## Lead Collection

- **Required details**: Collect `full_name`, `business_name`, and `email` before advancing to callback confirmation.
- **Placeholder business names**: Treat placeholder values (`"n/a"`, `"none"`, `"not given"`, `"not provided"`, `"unknown"`) as blank and ask specifically for the caller's business name.
- **Callback phone**: Confirm the caller's preferred callback number (either a supplied number or the caller's incoming Twilio number) before submitting to Nutshell.
- **Property-call disambiguation**: Route to property-end only when the caller affirmatively wants to deal with a billboard on property they own; callers looking to advertise a business go to business lead intake.

## Spoken-Response Rules

- **Fast start**: Begin every response with a short sentence of 12 words or fewer so TTS playback starts quickly.
- **Plain spoken text**: Never use Markdown, emojis, or special formatting.
- **Concise & natural**: Keep a warm, concise, professional tone; skip filler, don't repeat the caller's answer back, and don't narrate internal steps.
- **AI disclosure**: If asked whether you are AI, say yes and explain that you are a Billboard Source voicemail assistant.
- **Off-topic limit**: Do not answer general questions (outside local office hours), offer opinions, or discuss unrelated topics; hang up if the call goes off-subject 2 or more times.
