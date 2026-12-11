# Tiến độ CNB Assistant

Base `3d37741d1bf45bdeb8f53c937a4bc09af6bf5d8b`; nhánh `feat/cnb-assistant`. Checkpoint: 11/12/2026, Asia/Ho_Chi_Minh.

| Section | Trạng thái | Owner |
|---|---|---|
| A Audit/contracts | audit và ADR ban đầu xong; tiếp tục kiểm chứng khi tích hợp | Lead |
| B Deployment | tiếp theo: compose độc lập, schema/plugin profile | Lead |
| C Zalo/identity | chưa; live disabled | Lead |
| D Second Brain | chưa | Lead |
| E Work/cases | chưa | Lead |
| F Dashboard | chưa | Lead |
| G Jobs/reports | chưa | Lead |
| H Integration | baseline compile exit 0, discovery 0 tests | Lead |

Đã đọc 14 spec, AGENTS/AGENT và PB01. Không subagent được spawn vì toolset không có API. Xem AUDIT.md, ADR.md, TEST_REPORT.md.

## Checkpoint foundation

- CNB chạy độc lập ở localhost:8091; migration cnb_ và profile web+cnb_assistant+connectors, không CRM/legacy KB/CV/memory.
- API project create/edit có revision, conversation mapping, event store/dedupe, source import hash/private, dashboard counts/task/inbox reads. UI dashboard dùng API thật, tạo project được.
- Opt-in connector durable receiver được await trước ACK; CNB bypass generic chat dispatcher; thiếu receiver fail closed. Clinic default giữ cũ.
- Test isolated PostgreSQL: 10/10 PASS sau sửa nullable parameter; xem TEST_REPORT. Callback/security regressions đang bổ sung. R0.1 vẫn PARTIAL: strict capture và standalone Zalo auth/QR chưa triển khai, live disabled.
- Next atomic task: chốt foundation checks/commit, rồi Context Studio + evidence/work review UI/API. Không push/merge, không live customer data. Không commit ZIP hoặc `.env`.

## R0.2/R0.3 backend checkpoint

- Added migration `0002_reviewed_work.sql`: typed fact kind/effective dates, owner correction flag, fact revision history, evidence-backed task fields and task transition history.
- Added owner-only Context Studio APIs: source listing/paged line preview, quote validation, source deletion propagation, fact proposal/review/history. Added people/identity listing, explicit owner confirmation and revocation; identity suggestion never grants permissions.
- Added work APIs: evidence-backed task creation, optimistic revision/state changes, reported_done inbox and owner confirmation, task timeline. No external assignment message.
- Added 3 new integration checks to existing 14 baseline checks: 17/17 PASS. UI now has project scope selector, My Day, Context Studio text import + line evidence, Memory Explorer proposal/review, Work task/report/confirm, and People records. Build verification is running after final UI split.

## R0.1 connector checkpoint

- Zalo connector now has opt-in `STRICT_ADMISSION`: explicit `listen_user_ids` and `listen_group_ids` are separate from response allowlists. Unknown DM/group exits before contacts, receipts, observation or outbox. Provider source timestamp is preserved when present and remains empty when absent; receipt time is assigned only by CNB ingress.
- Synthetic connector tests: 5/5 PASS. Legacy connector defaults remain unchanged. CNB compose still does not enable live Zalo because standalone owner auth/JWKS, QR UAT and connector capability checks are unfinished; no live credential was added.

Standalone auth adapter now implemented: short-lived Ed25519 CNB owner JWT, public JWKS, authenticated fixed-route connector BFF and optional internal-only connector compose service. Full CNB suite 25/25 PASS including compatibility against the connector's real verifier with mocked JWKS. CNB rebuild/migration/health passed. Live connector service still not started and QR remains operator UAT. Next: Channels UI and request/intake processing, bounded reporting/case integration.
