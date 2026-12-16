# Caller message after a failed handoff

Type: grilling
Status: resolved
Blocked by: 03

## Question

When Nutshell fails and the draft is discarded, should the agent ask the caller to call back during office hours instead of promising follow-up?

## Answer

If submission fails and the caller is still connected, play the following message in full before ending the call:

> I'm sorry, I couldn't save your information. Please call us back Monday through Friday, between 9 AM and 5 PM Central Time.

This replaces the [generic follow-up message](../../../skills/references/nutshell-crm-intake.md) only for failed submissions. If Nutshell saved the lead without naming an assignee, keep the generic follow-up message.
