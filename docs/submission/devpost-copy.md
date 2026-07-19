# Devpost copy draft

## Description

LineageGuard helps data engineers review a risky database migration before it reaches production. Paste a supported `ALTER TABLE` change and it turns catalog identity, lineage, ownership, quality metadata, and prior assessment context into a clear risk assessment and a human-reviewed publication plan.

## Technologies

Next.js 16, React 19, TypeScript, Playwright, FastAPI, Python, DataHub, and DataHub MCP.

## Challenges

The hard part was making uncertainty honest: SQL alone cannot prove downstream safety, catalog records can be incomplete, and a successful user interface should never conceal a failed integration. We kept the browser separate from server-side credentials and made fixture simulation visibly distinct from live DataHub evidence.

## Accomplishments

We built a focused migration-safety workflow that shows a concrete blast radius, evidence links, confidence and factual gaps, editable safety actions, and an exact publication preview that requires human confirmation.

## Lessons learned

Metadata quality is product behavior. Showing what is unknown, rather than smoothing it over, makes an automated safety assessment more useful to the engineer who has to approve the change.

## Future work

Add richer SQL dialect coverage, organization-specific policy checks, approval routing, and retrieval views for previously published assessments.

## Prior-work disclosure

Complete this field honestly before submission: describe any pre-existing code, prior project work, starter repositories, or contributions that the event rules require to be disclosed.
