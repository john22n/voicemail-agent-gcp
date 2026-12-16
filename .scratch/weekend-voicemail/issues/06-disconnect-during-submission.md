# Disconnect during submission

Type: grilling
Status: resolved

## Question

How should the agent enforce one submission attempt per Twilio call when normal intake and the disconnect handler both try to send the lead at the same time?

## Answer

Claim the CallSid before starting the first CRM request. Disconnect must let that attempt finish without sending another lead, even if the attempt fails. Keep the guard in memory without adding a database. This requires a single serving process and cannot protect across restarts.
