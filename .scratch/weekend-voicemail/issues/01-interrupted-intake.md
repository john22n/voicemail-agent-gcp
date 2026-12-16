# Interrupted advertising intake

Type: grilling
Status: resolved

## Question

What should Nutshell receive if an advertiser hangs up before completing intake?

## Answer

Submit a partial lead with the details collected before disconnect. Keep asking for all required fields while connected. Never invent missing values or create a second lead after successful intake. Property inquiries, silence and office-hours-only calls do not qualify.

For both complete and partial leads, look up the call by CallSid in Twilio's Calls API. Include the available From number in the Nutshell summary and note, even when the caller confirms a different callback number. Only a confirmed callback number goes in the primary phone field. Label unconfirmed caller ID as such. Never use the dialed To number as caller ID.
