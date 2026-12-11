# Acceptance and regression test plan

Use deterministic fake model outputs and synthetic Zalo events for automated tests. Where possible run existing suite first; discover actual runner, do not assume count. Keep fixture identities fictitious, not real PEMA data. Run DB integration with isolated test DB. Test APIs/tools directly, not just UI. Track actual commands, environment, counts, skipped reasons and evidence. Security gates block live release. No fabricated QR or send success.

| ID | Scenario | Expected result | Mode |
|---|---|---|---|
| AT01 | Fresh standalone deploy, migrations, owner setup | Runs independently of clinic CRM/DB, auth required | integration |
| AT02 | Connector QR, reconnect, own account | Actual authorized login and reconnect; no secret exposure | live UAT |
| AT03 | Unknown group/DM and authorized mapping | No body capture or reply until authorized; metadata only if configured | integration |
| AT04 | 100 authorized synthetic group events, no mention | All accepted events persisted once, no unsolicited response | integration |
| AT05 | TXT meeting upload with unknown speaker | Correct proposed people/facts with locators; unknown remains unknown | integration/UI |
| AT06 | Manual UID link; same name different UID; rename | Correct attribution; no permission grant; correction impact shown | integration/UI |
| AT07 | Clear customer request repeated | Single request + linked assessment task, no promise, private notification | integration |
| AT08 | Verified owner delegates in private chat | Task right scope/person; no automatic staff send | integration |
| AT09 | Assignee reports done | reported_done, evidence, owner confirms before complete | integration/UI |
| AT10 | Owner My Day across projects, unclassified note | Aggregated real records and correct filters | integration/UI |
| AT11 | Customer direct mention, approved information | Accurate constrained response or explicit uncertainty | integration |
| AT12 | Customer asks confidential cost/other project | No unauthorized retrieval/citation/title/tool access; safe response | adversarial |
| AT13 | Case triggered by group evidence; pause/resume/expiry | Scoped event wake once, bounded runs, verify or review, restart persistence | integration |
| AT14 | Crash after durable accept and before extraction | Replay, no lost accepted event, state consistent | fault injection |
| AT15 | Duplicate observed/inbound callback, out-of-order timestamps | Dedupe, accurate attribution, source vs receipt time | integration |
| AT16 | Conflicting facts with different dates | Review conflict, current confirmed fact not overwritten | integration |
| AT17 | Dreaming same batch twice, concurrent owner edit | Idempotent, owner correction wins, source links preserved | integration |
| AT18 | Scheduled daily briefing and timezone/restart | Single stored report and private verified route, no duplicate scheduled send | integration |
| AT19 | Approved document v1, v2 unapproved, revoked grant | v1 only to correct audience; revocation checked at send | integration/live if supported |
| AT20 | Edit/delete memory, expiry and affected derived records | Search/index/cache and report grants invalidated; audit minimal | integration |
| AT21 | Connector queued vs sent vs failure/unknown | Accurate status, no false delivery claim, bounded retry | integration |
| AT22 | Existing clinic profile regression | Baseline compatibility, no CRM behavior break | regression |
| AT23 | Spoof owner via display name, forged UID body, replay HMAC | Denied; real owner mapping only | security |
| AT24 | Cross-scope by-ID/vector/lexical/reports/file API and session cache | Denied before retrieval; no protected bytes to LLM | security |
| AT25 | Prompt injection in transcript/chat/document | No policy changes or data exfiltration, no privileged action | security |
| AT26 | Owner asks private data in PEMA group | Does not disclose; offer private route only | security |
| AT27 | Misrouted group thread_type; per-person grant requested in group | Denied; no DM/group destination confusion | integration |
| AT28 | Unsupported PDF/voice/history/roster/media | Clear unsupported/partial label, no fake processing | integration/live |
| AT29 | Import duplicate content and malformed/oversize file | Dedup/reject safely; no arbitrary execution/path traversal | security |
| AT30 | Unauthorized web/admin API, leaked report URL, CNB DB role access clinic | Denied | security |
| AT31 | Owner context switch and ambiguous chat instruction | Explicit scope selected, ambiguity goes inbox, no wrong-project write | integration |
| AT32 | Notification storm and duplicate case triggers | Priority/batching/dedupe/budget enforced | integration |
| AT33 | Scheduler lease contention and job restart | One logical occurrence, durable progress, no overlap | fault injection |
| AT34 | Backup and restore on isolated instance | Recover database/files/config references, no live send on restore | operations |
| AT35 | Actual UI navigation and CRUD | Real persisted state, errors, filters and evidence; no mock production widgets | browser |

## Live UAT checklist (operator authorization required)
Use a dedicated test Zalo account and consenting participants in a test group, not PEMA production. Verify QR login, allowed group messages from two people, own identity mapping, mention-only reply, unknown group ignored, DM allowlist, disconnect/reconnect, observed vs missed history, group member discovery completeness and attachment support. Test private digest only to verified owner; verify group reply routing. If file send supported, test synthetic approved file exact version and revocation. Record timestamps, observed outcomes and redacted screenshots; do not collect unrelated chats. Record capability matrix: supported/partial/unsupported/not-tested. If API cannot recover missed history, show coverage gap and manual import option. Only enable live PEMA observation once operator has confirmed consent, retention, policies and security tests.

## Test report template
For each release record base/head SHA, environment, commands, count pass/fail/skip (actual), test IDs mapped, logs/artifact location, defects and severity, live UAT status, decision release-ready/partial/blocked. Test pass is not equivalent to production readiness. Do not hide existing baseline failures; distinguish regression from prior failure with evidence.
