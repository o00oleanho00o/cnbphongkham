# Architecture and source audit targets

## Boundaries
```mermaid
flowchart TD
 Z[Dedicated Zalo connector] --> I[Authorized durable ingress]
 W[Owner web and chat] --> I
 D[Context Studio imports] --> I
 I --> P[Scope and identity resolution]
 P --> E[Evidence and event store]
 E --> X[Bounded extraction and review]
 X --> M[Second Brain]
 X --> T[Requests Tasks Commitments]
 M --> R[Scoped context retrieval]
 T --> R
 R --> H[Existing agent runtime and tool registry]
 H --> C[Case engine and jobs]
 C --> R
 H --> O[Authorized outbound outbox]
 O --> Z
 H --> W
```
Reuse current runtime as application host. Business state and memory persist independently of model/session. One cohesive plugin, explicit internal services and contracts, not separate microservices. Keep clinic profile unchanged except backward-compatible fixes and tests. Existing knowledge and conversations may serve as canonical stores when their scope and reliability are proven; do not introduce a second canonical copy merely to simplify implementation. Use references/adapters for existing documents/messages. A typed fact or event is a derived record, not a replacement for original evidence.

## Source audit targets (observed on branch during design; re-verify actual SHA)
Paths relative to `pema-agent/`:
- `connectors/zalo/src/zalo_connector/access.py`: `keeps_chat` currently accepts every one-to-one chat and selected groups; `should_respond` has separate group allowlist/mention checks. Introduce explicit allowed DMs and fail-closed scope admission for CNB profile. Do not accidentally capture unrelated DMs. Keep existing clinic semantics unless opt-in configuration. Discovery metadata distinct from body capture.
- `connectors/zalo/src/zalo_connector/personal/channel.py`: `_heard`, `_tell`, `should_respond`, `receive`; observe independent of whether agent responds. Own messages and callbacks require dedupe; `answered` is a decision to take up, not proof a reply was delivered. Sends use `thread_type` metadata to choose USER/GROUP.
- `connectors/zalo/src/zalo_connector/inbound.py`: `to_observed` preserves text, sender, message ID, origin, group; does not explicitly pass original source timestamp in reviewed code. Track timestamp availability, receipt, source sequence if available. Image-only placeholder is not file content. Voice/sticker ignored; document unsupported media and capability gates.
- `connectors/zalo/src/zalo_connector/contacts.py`, `personal/parser.py`, `personal/client.py`, `routes.py`, `bridge/src/routes-directory.ts`: contacts indexed by account/user, parser reads uidFrom/dName, group info and user info bridge APIs exist. Actual complete member roster/history and file support unverified. Build adapter with observed participants first, roster sync only if proven and authorized.
- `backend/apps/agent/plugins/connectors/routes.py`: HMAC verified `/observed` dispatches `plugin.observe` then returns success; `/inbound` has durable ingress. `agent_app/plugins/host.py` observe handler timeout/errors can be swallowed. For CNB, commit durable evidence before ACK; retry failed writes with non-2xx; reconcile observation and inbound copies. Keep fast callback, do not require LLM to ACK. Consider extending host contract or a required durable receiver before optional observer fanout.
- `backend/apps/agent/plugins/conversations/plugin.py`: stores enabled channels, roles based on staff list, retention; check DB schema and dedupe. Channel staff role does not grant owner privilege. Enforce per-scope policy, inspect retention and legacy access. Prevent bypass by disabling incompatible tools/profile defaults.
- `backend/apps/agent/plugins/knowledge/plugin.py`: search/read methods reviewed without explicit project/audience argument. Inspect store/search/metadata paths. Require scope at query time (including vector candidate filter, doc-code lookup, summaries and citation previews); avoid post-filter-only retrieval or exposing unauthorized titles. Reuse ingestion preview/confirm/approve/reindex, version and events routes; verify format support, physical file persistence and authorization before reuse. Knowledge approval for quality is not publication authorization.
- `backend/apps/agent/agent_app/cases/engine.py`: `on_inbound` skips groups; use durable business event hooks to wake cases via supported plugin interface. Do not remove group protection globally. Verify event payload and authorization, idempotency, case ownership, timing and persisted transitions.
- `backend/apps/agent/agent_app/proactive.py`: `send_to` metadata only PROACTIVE marker in reviewed source; check downstream restoration of group type, destination and policy. Use verified owner DM for scheduled personal report; explicit audience route and thread type for group replies. Distinguish core dispatch acceptance from actual connector send outcome. Document if platform lacks delivery/read receipt.
- `backend/apps/agent/plugins/web/plugin.toml`: one-admin sign-in and UI build location; extend existing authenticated UI. Verify API auth for all routes, JWT lifetime, CSRF if cookie auth, identity setup. Zalo admin requires compatible JWT/JWKS currently associated with clinic CRM; use standalone owner auth adapter or narrow token issuer, not bypass. Keep connector HMAC and transport authentication. Verify DB tenant/agent scope, Redis if required, plugin migration conventions and actual tests.
- `infra/docker-compose.yml`: clinic profile/DB services; derive dedicated compose using necessary services only. Never mount production volumes or use clinic credentials. Verify actual profile and service startup names; do not assume layout.

## Processing contracts
`IngressEvent` contains provider, connector account, channel/conversation, provider message ID, direction/origin, actor identity (untrusted until resolved), source timestamp optional, received timestamp, payload type, text or attachment reference, schema version, policy scope, processing state. Immutable source attribution; later identity corrections via links/revisions. If a provider event lacks reliable ID, use explicit connector-specific stable fingerprint with documented collision policy; do not silently merge unrelated events.
`ActorContext`: verified principal, role/capabilities, workspace, project, audience, source identity, correlation ID, origin (interactive/system), policy version. Derived server-side; not model-supplied. Every service entrypoint accepts this context or an explicitly scoped internal job context. No global fallback for ambiguous scope.
`ExtractionProposal`: source evidence refs, candidate person/fact/work updates, structured type, confidence band and reason, proposed state, importance, provenance. Validate schema, dedupe, and authorize before atomic writes. Model output cannot authorize action.
`OutboundIntent`: correlation/idempotency, destination account/thread/type, audience, purpose, source refs or approved document version, authorization snapshot and recheck, payload, expiry, status. Keep outbound separate from case state; send on authorized route, record provider response. No unrestricted generic send tool to customer turns.

## Runtime modes
1. Interactive owner turn: authenticated scope, explicit or active project, relevant facts/events/work, read and authorized write tools; natural language.
2. Customer mention: approved group + allowed audience; separate context/session and tools; customer read-only plus intake capability, no private owner state. Unknown members get minimal approved help or refusal based on group policy; do not disclose restricted data.
3. Passive observer: scoped raw event persist, async incremental extraction; cannot send external messages directly. Can enqueue private notifications and wake cases.
4. Jobs/cases: scoped synthetic principal with narrow capability, incremental windows, idempotent and bounded. Separate generated reports/drafts from delivery authorization.

## Proposed layout (adapt after audit)
`backend/apps/agent/agents/cnb-assistant/` profile; `backend/apps/agent/plugins/cnb_assistant/` with domain (workspace, people, projects, memory, work), services (ingress, identity, retrieval, extraction, consolidation, reports), permissions, tools, jobs, cases, migrations, routes, UI as supported by host; `infra/cnb-assistant/` dedicated compose, config, operator docs. Shared changes localized and feature-flagged. Expose typed services rather than new standalone API server if plugin host supports it. Record actual path layout in ADR.
