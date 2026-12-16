# Closing a successful call

Type: grilling
Status: resolved

## Question

After announcing who will follow up and when, should the assistant thank the caller and end the call or invite another question?

## Answer

After Nutshell saves the lead, use the assigned salesperson's name in the closing. For example, if Nutshell assigns Sky:

> Thank you for calling Billboard Source. Sky will reach out to you during normal business hours. Have a great day!

If Nutshell saves the lead without returning a name:

> Thank you for calling Billboard Source. One of our sales representatives will reach out during normal business hours. Have a great day!

Wait for Twilio to finish playing the entire closing, then disconnect without asking another question. If the caller has already hung up, skip the closing.
