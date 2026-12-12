# Implementation plan — gated vertical releases

Lead must inspect real dependencies and revise path ownership via ADR. Do not promise a fixed overnight completion. Prioritize core usable flow over feature count. Every release requires actual build/migration, persisted APIs, UI integration for user-visible feature, relevant tests, checkpoint and commits. Do not proceed to live customer use until security and authorized UAT gates pass. R0.4 includes minimum case and reporting required by confirmed behavior; R0.5 consolidates depth, not an excuse to ship unsafe earlier releases.

| Release | Scope and exit gate |
|---|---|
| R0.1 Listen safely | Baseline audit, standalone compose/profile/login, migration, connector auth/QR management, scoped group/DM admission, durable event ingress/dedupe, conversations and health. Synthetic end-to-end + restart/replay + clinic regression. Live disabled until operator UAT. |
| R0.2 Remember | Project/area/customer, people and verified identity, document/text/transcript import, evidence links, typed fact/review, Memory Explorer, scoped retrieval. Test duplicate import, speaker ambiguity, identity correction, cross-project denial. |
| R0.3 Manage | Requests, assessment task, owner delegation, commitments, reported_done, Action Inbox, My Day, owner natural-language chat, task timeline and private reminder queue. End-to-end synthetic meeting + group event + owner confirmation. |
| R0.4 Act proactively | Minimal bounded AI Case using existing engine, group-derived event wake, scheduler, private morning/daily digest, customer mention reply with audience scope, approved version sending if connector supports. Test expiry, revocation, destination, restart and actual delivery states. Unsupported send files gated and documented. |
| R0.5 Consolidate | Incremental Dreaming, temporal fact conflict/supersession, correction/delete propagation, reports/artifact polish, diagnostic and operational hardening. Optional public research/PDF/Excel only after core, flag disabled absent tools/authorization. |

## Section ownership (parallel only after contract agreement)
| Section | Owner / outputs | Dependencies |
|---|---|---|
| A Audit & contracts | Lead: repo inventory, SHA, baseline, source map, ADR, permission and event interfaces, migration strategy, fixture contract | none |
| B Deployment | Dedicated profile/compose, DB roles and isolation, auth bridge, config, build/start/backup docs | A |
| C Zalo & identity | Connector scoped capture, durable receipt adapter, group/DM management, contact and identity service, tests. Own connector paths; lead reviews shared ingress changes | A, B auth contract |
| D Second Brain | Project/workspace model, document/evidence pipeline, typed facts, retrieval and consolidation, correction/retention. Own memory service | A, C event contract |
| E Work & cases | Request/task/commitment/inbox, lifecycle, bounded case adapter and event wake. Own work services | A, D/C contracts |
| F Dashboard | Existing UI shell, pages and API client; no independent schema edits; tests of visible flows | A, API contracts; integrate each release |
| G Automation/reporting | Jobs, dedupe, private digest, publication/outbound service and diagnostics | A, E/D, C destination contract |
| H Integration/test | Synthetic fixtures, adversarial, restart, migration and clinic regressions, live UAT checklist, release report | all, incremental |

Lead owns shared migrations, security interfaces, runtime edits and release integration. Each worker receives: base SHA, precise task, owned paths, frozen interface, acceptance tests, exclusions, output commit/patch and handoff. Worktrees only if supported; never let separate agents edit same working tree paths concurrently. Integrate reviewed changes in dependency order. Avoid unapproved external pushes and automatic merge. Document conflicts and resolve without discarding work.

## Checkpoint and recovery
At start and after each meaningful unit, update PROGRESS.md: timestamp/timezone, branch/SHA, active section, owner, completed evidence, pending items, files, exact commands/results, blockers, next atomic task. HANDOFF.md lists setup, current state and safe resume. Maintain TEST_REPORT.md with pass/fail/skip evidence, never mark skipped live tests as pass. Commit reviewed units with conventional descriptive messages. If context is compacted or session stops, read state, git log/status, validate current tests, resume first incomplete item rather than restart or duplicate migrations.

Optional Codex 30-minute supervisor (only actual supported scheduler and explicit operator authorization): read progress/checkpoint, detect stale work, check whether main coordinator active, acquire exclusive lease, resume with RESUME_PROMPT if truly stopped; no duplicate workers, no retry storm, stop on auth/destructive blockers or completed release. If no real scheduler, document manual resume. Production assistant jobs are a different mechanism; do not confuse them.

## Completion rule
If a release cannot fully pass due to environment or credentials, keep status partial/blocked, continue independent tasks, record exact operator action. No fake UI, unverified live results, claimed all-night execution, or invented test counts. Definition of done includes secure scope, correct state transitions, meaningful failure modes, source provenance, and usable Web workflows.
## Kế hoạch tiếp tục sau nghiên cứu Web — 12/12/2026

- [x] Nghiên cứu Web công khai có xác nhận, nguồn độc lập và thao tác xóa: đã triển khai schema0022, full338tests và browser fixture đã ghi TEST_REPORT.
- [x] Nhận diện đề xuất nghiên cứu từ lời owner: parser thuần và negative journeys đã kiểm; chưa nối runtime, không coi là chức năng Zalo đã dùng được.
- [ ] Nối owner DM → canonical research draft + ack trong một transaction; provenance từ tin gốc, kiểm quyền/retention, replay/crash, không Model/network trước xác nhận.
- [ ] Web mở đúng nháp trong dự án của DM, chỉnh câu tìm và consent từng lượt; confirm/search/read/save giữ origin gates. Kiểm real PostgreSQL và browser trước migration/rollout.
- [ ] Tiếp tục audit Con người/UID/nhóm, nhiệm vụ/lịch, thảo luận và hỏi người khác; bổ sung case hỏi đáp theo các ranh giới quyền đã thống nhất.
- [ ] Nghiệm thu backup/restore, retention toàn hệ thống và live private UAT khi chủ đã cấp quyền. Không tự cấp quyền thay chủ.

Ownership vẫn tuần tự: Lead sở hữu research_intents.py/tests; khi chuyển sang integration, Lead sở hữu migration kế tiếp, PublicResearch, OwnerDM, ResearchPage và tests trong cùng lease. Không worker/chat song song trên cùng file. Không bắt đầu migration hoặc thay runtime trước khi khóa hợp đồng origin/review ở ADR và có test cho hành trình.
