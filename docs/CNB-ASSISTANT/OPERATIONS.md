# Operations and deployment

## Dedicated instance
Use actual repo tooling to derive compose/profile for CNB Assistant. Separate Postgres DB and role, file volumes, connector account storage/keys, app signing keys, network and configuration. Include Redis/bridge only if runtime needs. Keep existing clinic services untouched. Document exact build/migrate/start/stop/log/test commands after audit. `.env.example` contains placeholders and required variable descriptions only. Secrets injected via approved mechanism, `.env` ignored, no production tokens in logs or Git. Localhost default; remote use authenticated TLS/reverse proxy, no public connector admin/DB/debug endpoints. Model provider and embedding optional config validated, no invented key. Test mode uses mock connector/model and prohibits live sends. Live enabling explicit owner action.

## Runtime schedules (proposed local defaults)
- Observation extraction every ~5 minutes or ~30 new events; bounded per-scope batches and priority for explicit owner/customer mention.
- Deadline/wait scan every 15 minutes, no LLM call if no changed state.
- Morning 08:00, daily 17:30, Friday 16:30; private briefing stored to Web and sent to verified owner when allowed.
- Consolidation 02:00, incremental by cursor and scope; budget and pause.
- Case checks per allowed event or configured interval, bounded expiry/run/token limit, no indefinite loops.
- Connector health and coverage, backup daily with retention approved by owner.
Timezone Asia/Ho_Chi_Minh; all configurable. Idempotent job occurrence, durable schedule state and leases, crash recovery, missed-run policy and expiry; avoid sending stale reports after long outage. Track actual send status. Quiet hours and notification severity rules. Owner can run now/disable; validate outbound before run. Distinguish queued from sent and delivered.

## Operational visibility
Readiness includes DB migrations, required plugin auth, connector state (offline is degraded not fake healthy), queue backlog, dead-letter count, last received/processed times, scheduled runs and errors. Expose authenticated diagnostics, retry only safe operations, show coverage gaps. Track actual model usage/cost if provider reports; unknown otherwise. Protect logs and metrics. Use redacted correlation IDs for debugging. No full payload logs. Alert owner on repeated failures, disabled schedules and significant coverage gaps.

## Backup and recovery
Backup database plus authorized original document storage/config manifests; encrypt and restrict, document restoration to isolated instance, retention/expiry and credential recovery separately. Restore defaults to outbound disabled to avoid replaying historical messages; operator revalidates grants and resumes queues. Provide safe migration strategy and rollback instructions (no destructive migration on live DB without authorization). Verify backup/restore via synthetic test.

## Onboarding and rollout
1. Start standalone in mock/test mode. Login, create projects, import synthetic transcript, map fictional contacts and run end-to-end tests.
2. Operator provisions dedicated Zalo account, accepts unofficial connector risks, authorizes test group, verifies owner identity and delivery. Complete live UAT capability matrix.
3. Owner configures privacy/retention for PEMA, informs participants and obtains authorization. Import meeting transcripts via authenticated Web. No patient records. Review extracted roles, mappings, important facts and audience grants.
4. Begin passive listening and private reports; enable customer mention reply after retrieval security gate. Enable approved file sends only when capability and publication policy proven. Pause on leakage or reliability concern. Owner can disable observation/response/automation independently.

## Codex recovery is separate
No production assistant job should launch Codex. The optional Codex supervisor is a development-session feature only if supported and explicitly authorized. Otherwise use checkpoint docs/manual resume.

## Implemented private reminders — 12/12/2026

One-shot reminders use `0013_private_reminders.sql` and the opt-in `reminders_enabled` plugin setting (false by default; true in the dedicated CNB profile). Use the supported plugin migration runner before starting the new image. Do not recreate a migration0012 assistant with a0013 image before migration. Full stack commands and UAT steps: `pema-agent/infra/cnb-assistant/README.md`. Earlier default briefing schedules above remain proposed, not enabled.

Authenticated Lịch & nhắc hẹn exposes runtime heartbeat/error, pending/readiness/provider_sent/unknown/blocked/expired/canceled and revisions. Worker polls every3seconds, sends at most one occurrence per tick, and expires occurrences more than15minutes late. New Zalo reminders require a verified owner UID and an explicit DM grant covering the due time. Any grant revision change blocks the previous intent. A new grant does not silently resurrect it. Cancel before send; acknowledge only records Web review and never claims delivery or triggers resend.

Recovery: inspect migration/image, worker heartbeat and existing occurrence before creating a replacement. Inspect the destination chat if result is unknown; do not blind retry. Start/stop keeps named CNB volumes and credentials. Recurring briefing, backup/restore acceptance and staff/case outbound are still open release gates. Fixture teardown must use the same compose project/override and `--profile connector down -v --remove-orphans`; never apply fixture teardown to the main project.

## Lịch báo cáo riêng — migration0019

Mở menu **Lịch báo cáo**, hoặc **Báo cáo → Đặt lịch báo cáo riêng và xem lịch sử**. Chọn1–4dự án đang hoạt động có retention, giờ/múi giờ, ngày hoặc tuần, loại kỳ và nơi nhận. Xem trước ba lần kế tiếp rồi **Lưu lịch tắt**. **Bật lịch** là thao tác riêng. Sửa lịch cũng lưu tắt; kiểm tra rồi bật lại. **Chạy thử · chỉ Web** tạo bản thật trong lịch sử, không gửi Zalo. Bản lịch không ghi đè bản thủ công; muốn dữ liệu hiện tại thì tạo bản thử mới. Mọi bản có thời hạn lưu và nguồn, trạng thái gửi thực tế.

Muốn nhận Zalo: trước tiên xác minh UID chủ và bật chat riêng tại Thiết lập trợ lý; sau đó chọn tài khoản/UID ở lịch. Quyền phải bao phủ lần chạy kế tiếp cộng15phút. Quiet hours theo múi giờ lịch, không chấp nhận giờ gửi nằm trong khung yên lặng. Không tự gửi nhóm hoặc người khác. Khi quyền/phạm vi đổi, xem lý do, sửa/xem trước/bật lại; không dùng grant mới để hồi tin cũ. Unknown cần kiểm tra chat, không bấm gửi lại mù.

Rollout theo runner compose chuẩn chỉ thêm0019_private_digests.sql, giữ namedvolumes/secrets/phiên; không chạy lại SQL cũ hoặc hạ schema. Featureflag digests_enabled mặc địnhfalse ở plugin; profileCNB bậtworker nhưng không có lịch enabled cho đến khi chủ tạo/bật. Heartbeat/error hiện trên màn lịch. Sau outage bỏ các kỳ cũ, xét một kỳ gần nhất trong15phút. Backup/restore/retention toàn bộ và research opt-in vẫn là gate riêng chưa hoàn tất.
