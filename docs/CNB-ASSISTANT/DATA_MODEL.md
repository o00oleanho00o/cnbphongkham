# Logical data model and contracts

This is a logical schema, not a command to create redundant tables. Audit existing canonical tables and map/reuse them. Follow repository migration conventions, PostgreSQL constraints, transactional writes and tenant/agent isolation. Use UTC timestamp storage and render local time. IDs opaque, stable; API clients cannot select tenant/owner by arbitrary request field. All scoped entities carry explicit workspace/project/customer routing as applicable and visibility; derive from validated relationships. Composite FKs or equivalent validated constraints prevent cross-scope links.

| Entity | Essential fields / invariant |
|---|---|
| Workspace | id, owner principal, kind personal/company, status, policy |
| Organization/customer | id, workspace, names, relationship to company |
| Project | id, workspace, customer nullable, title, state, timezone, retention policy |
| Area/resource | workspace, optional project/customer, category; PARA is a view/tag, not a rigid physical hierarchy |
| Person | id, workspace, name, aliases, profile evidence; not a login |
| Membership | person, org/project, role/responsibility, effective_from/to, source; role != capability |
| Identity | provider, connector account scope, external user ID, display-name history, person nullable, confirmed_at/by, state; unique provider/account/external ID |
| IdentityCandidate | identity, possible person, evidence, review status; never grants access |
| Principal/Grant | owner web account, verified identity association, allowed actions/scopes, revoked_at; future team compatibility; MVP one owner |
| ChannelAccount | provider, connector identifier, lifecycle, secret reference, capabilities |
| Conversation | channel/account, thread ID/type, primary route, listen/respond flags, audience, approval, retention; unique account/thread/type |
| ConversationParticipant | observed identity, first/last seen, roster source, membership state (unknown allowed) |
| IngressEvent | source ID, scope, actor, original time nullable, received time, text/ref, origin, idempotency key, status, attempts, last error |
| Document/SourceVersion | source id, immutable version, content hash, origin, uploader, MIME, original storage ref, extracted content, state, visibility, approval; keep canonical existing knowledge source when safe |
| Episode/Meeting | event time/range, participants, transcript segments with speaker labels, summary, evidence refs, scope |
| Fact/Memory | subject, predicate/type, value/object, status, importance, visibility, effective_from/to, recorded_at, source refs, supersedes, revision |
| Relation | typed subject/object edges with validity and provenance, only authorized links |
| EvidenceLink | target type/id, source/version/event/segment, quoted span or locator, extraction run; validated scope |
| Request | title, description, requester, project, state, source, related task(s) |
| Task | title, project nullable, type assessment/human/owner, assignee nullable, due_at nullable, state, priority, related request, evidence, revision |
| Commitment | exact promise, promisor, beneficiary/audience, due nullable, status, evidence, related request/task; owner authorization for external new promise |
| Decision | topic, proposal/confirmed/superseded, decider, time, evidence; not inferred as approved |
| Issue/Risk | description, severity, status, scope, source; optional view over typed work records |
| AI Case | reference existing case store where safe; objective, scope, allowed triggers, stop condition, next check, expiry, run/token budget, status, progress, related tasks |
| ScheduledJob/Run | kind, scope, schedule TZ, next_due, occurrence key, lease, attempt, state, result ref, last_error |
| InboxItem | reason, priority, entity ref, proposed action, evidence, state open/resolved/dismissed, owner, resolution |
| Report/Artifact | scope, author, immutable version, evidence, status, visibility, publication grants |
| PublicationGrant | exact version, allowed recipient/audience/group, permitted purpose, approved_by/time, revoked/expiry |
| OutboundIntent/Delivery | idempotency key, correlation, destination, payload version, expiry, status, attempts, provider receipt/ref, errors |
| Audit/Revision | actor, event time, action, target, change metadata, policy/version, correlation; restrict content and redact secrets |

## State transitions
- Request: new → assessing → accepted / rejected / deferred → fulfilled / closed. Accepted means internal decision only; does not create external commitment automatically.
- Task: open → in_progress / waiting / deferred → reported_done → completed (owner confirmation); canceled from active; reopen with reason. Assessment task can be created from clear customer request, linked and marked pending assessment. Do not auto-notify assignee. Owner explicit command may complete own task; other person reports cannot complete it.
- Commitment: recorded → active → fulfilled / missed / renegotiated / canceled, with evidence and actor. Overdue is computed from due/time/status, not a second state truth. Unknown due date is null; relative dates interpreted using source timestamp and configured TZ or reviewed if ambiguous.
- Fact: proposed/unverified → confirmed / rejected → superseded / archived; historical record remains queryable where allowed. Owner-approved corrections require explicit review before re-extraction can override. Low-risk automatic facts remain distinguishable from verified ones.
- Case: planned → active ↔ waiting/paused → succeeded / expired / canceled / failed. Completion requires configured evidence; if ambiguous, owner inbox. Budget exhaustion stops processing and reports blocker. No infinite loop.
- Outbound: pending → queued/accepted → sending → provider_sent (only actual connector acknowledgement if available), failed / expired / unknown. `delivered` only when verified provider delivery receipt exists. Retrying ambiguous sends may duplicate; record uncertainty and avoid unsafe blind retries.

## Idempotency and transactions
Unique ingress key for provider/account/thread/message/direction as applicable; reconcile inbound/observed/own copies as the same source event when identity matches. Unique processing run (event/version/extractor). Unique business proposal key or explicit evidence fingerprint, with semantically uncertain matches queued for review rather than merging. Store evidence + state transition + notification/outbox intent in one transaction, with optimistic version checks for edits. Retry transient faults with backoff; dead-letter after bounded attempts. Do not ACK until durable event persisted. Job occurrences keyed by schedule+scope+period, with lease/fencing and restart recovery. Preserve retry visibility. Reconcile owner correction vs concurrent extraction. Deletion cascades or invalidates derived indexes, caches, summaries, reports and evidence links according to policy; retain only lawful minimal audit tombstones.

## API surface (logical, adapt route conventions)
Owner-authenticated endpoints for workspace/project/people/identity candidates, channel/DM/group policies, event and conversation inspection, import/preview/confirm/jobs, memory search/revisions/review, requests/tasks/commitments/decisions, inbox actions, cases pause/cancel/status, schedules, reports/artifact publication, outbound status, diagnostics. All list endpoints paginated, filterable and scoped. No direct unauthenticated file URLs. Enforce validation/error semantics (403 unauthorized, 404 non-visible where appropriate, 409 conflict for stale revision). File download authorization checked at request time. Return source references and status. Use existing connector signed endpoints for external ingress. Tests must exercise API and tool authorization independently, not only hidden UI controls.
