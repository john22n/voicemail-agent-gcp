# Failed Nutshell handoff

Type: grilling
Status: resolved

## Question

If Nutshell is temporarily unavailable, should the agent retain eligible leads for automatic retry after the call ends? How should sales hear about a lead that still fails?

## Answer

Attempt submission once per call. On failure, log only the failure category without caller details or raw API responses, then discard the local draft. Do not retry on disconnect, queue the lead, or email the team. Sales may lose the inquiry if Nutshell never received it.

A successful submission without an assigned salesperson is still a success. Leave any records already created in Nutshell intact.
