# Desktop-first Web management experience

## Direction
Professional, compact, readable Vietnamese-friendly executive workspace. Reuse existing web shell/auth/design primitives, not rebuild a generic chatbot frontend. Light neutral surfaces, navy/blue accent, clear typography, data tables and real empty/loading/error states. Desktop target 1280–1920 px; usable on narrow screens, Zalo is mobile access. Keyboard and accessible labels. Avoid oversize cards, ornamental charts, fake metrics, endless sidebar items. Use real persisted backend data. No dummy buttons. Vietnamese display labels or bilingual consistent; time local and timezone visible.

## Navigation and scope
Top-level My Workspace: My Day, Action Inbox, AI Chat, All Tasks, AI Cases. Projects: expandable customer/project tree, project creation, scope selector. Second Brain: Memory Explorer, People, Documents/Context Studio, Meetings, Conversations. System: Reports, Automation, Channels, Activity/Settings. On project page show Overview, Requests, Tasks, Decisions, Commitments, People, Knowledge, Timeline (tabs or consolidated views). Avoid duplicating task/knowledge data per page. Global search only owner-authorized; customer has no web access MVP.

## Page behavior and acceptance
| Page | Required functional UI |
|---|---|
| My Day | Real counts from scoped records, prioritized work, overdue, waiting-for, delegated, commitments, cases, upcoming jobs; click through to source; today vs all; manual quick note/task; private briefing history |
| Action Inbox | Open/resolved/dismissed, type/severity/project filters; evidence side panel; confirm/reject/correct/merge/reclassify actions; reason; stale revision conflict handling; bulk only for safe independent items |
| Projects | Customer/project/area create/edit/archive, status and retention, mapped channels, people and active work, project context summary with evidence; unclassified intake |
| People | Search names/aliases/roles, profile, project memberships, observed UID list; suggest link, manual confirm/unlink/merge; distinguish unknown, unverified and verified; impact review on correction; no automatic grant |
| Channels | Dedicated account QR setup/status/reconnect, approved group list, pending discovery metadata, project/customer scope, listen/respond/mention settings, audience and retention, allowed DMs, owner verification; capability flags/history coverage and diagnostics; default off |
| Conversations | Authorized original text, sender attribution/status, source/receipt time, group filter, event processing state, missing coverage warning, attachments capability; evidence links |
| Context Studio | Project/sensitivity select, text/paste/upload, preview, original version/hash, extraction job and errors, people/fact/work candidates, review and import; no publish by default; supported types explicit |
| Meetings | Title/date/participants, transcript with source locators/speaker labels, summary, action items, linked people and records; unknown speakers visible |
| Memory Explorer | PARA scope/filter, typed facts, current/history, confirmed vs inferred, search, source/revision/validity, edit/archive/delete, conflicts, affected objects, new knowledge since last digest |
| Work | Task table and simple Kanban optional; request/commitment links, owner/assignee, due dates, waiting/reported_done; owner confirms complete, reopen/cancel; no automatic external assignment message |
| AI Chat | Owner private Web chat with visible active scope, switch project, ask across allowed scopes, natural-language actions, citations and actual action status; no claims for unsupported tools; ambiguous items link inbox |
| AI Cases | Objective, linked tasks, allowed sources, stop/budget/expiry, activity, next check, pause/resume/cancel, evidence/verification, errors |
| Reports | Private daily/weekly stored reports, version history, preview, publication grant by audience and version, outbound status; authorized download only; basic Markdown or sanitized HTML |
| Automation | Schedule editing/timezone, next run, pause, run now with safe guard, execution log/retries; independent of Codex scheduling |
| Activity | Ingress last seen, processing backlog, failed jobs, connector health, coverage gaps, delivery states, usage if available; real values or unknown, no invented model costs |
| Settings | Owner security, model credentials via protected flow, default privacy/retention, notification policy, feature flags; no broad shared-user settings |

## Core UX flow
On first boot, owner sets login and timezone -> creates project -> connects dedicated account -> verifies own identity -> authorizes group -> imports meeting -> reviews facts and people -> maps observed identities -> reviews task/inbox -> checks private report. Provide onboarding progress without blocking non-Zalo use. Live actions disabled in synthetic test/demo; prominently mark mock fixtures and unsupported capabilities. Every screen should handle no data, errors, retries and deletion gracefully. Use optimistic locking for edits; never show success before server acknowledges.

## UI implementation requirements
Inspect actual plugin UI build and routing. Define stable API types before parallel frontend implementation; use generated or shared types where repo supports. Integrate one coherent shell, not iframes or separate login per page. Use server pagination/search, no loading full raw transcript collection into browser. Test key user flows using browser automation if supported; include screenshots of actual built UI in TEST_REPORT (no real customer data). Ensure auth expiry returns login and draft form recovery where practical.
