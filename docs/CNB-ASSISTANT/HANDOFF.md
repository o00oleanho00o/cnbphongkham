# Handoff CNB Assistant

Checkout `C:\codex\general\cnbphongkham`, branch `feat/cnb-assistant`, base `3d37741d1bf45bdeb8f53c937a4bc09af6bf5d8b`.

CNB chạy riêng tại http://localhost:8091; DB không publish port, network/volumes/secrets độc lập. Không thay đổi stack Clinic tại :3000/:8000. Owner chính chưa được tạo ở checkpoint trước; không tạo tài khoản mặc định. `.env` và `package-pormpt-no-commit/` không commit.

Start từ root: `docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml up -d --build`. First setup: `pema-agent/infra/cnb-assistant/setup.ps1` tạo secrets nếu chưa có, từ chối ghi đè. Dùng cùng compose + `stop` để dừng và giữ data. Hướng dẫn chi tiết: `pema-agent/infra/cnb-assistant/README.md`.

Đã có migration 0001–0004, scoped durable ingress/dedupe, strict Zalo admission opt-in, owner auth/JWKS/BFF, project/people/identity API, source preview/evidence/fact review/history/correction/delete, task transition/timeline, request intake + assessment/inbox, owner chat scoped tools, conversation mapping/pause, connector allowlist derivation và private report. UI thật gồm My Day, Context Studio, Memory Explorer, Work, People/Identity, Action Inbox, AI Chat, Reports và Channels. Chat UI hiện read-only; cần cấu hình Model trong Web.

Report private có per-project lock/period dedupe, invalidation khi dữ liệu thay đổi, xóa body dẫn xuất khi source bị xóa, regenerate tăng revision. Không publication/send/scheduler. Intake mới owner-run bounded batch, chưa background worker/dead-letter. Customer/group không được gọi owner chat hoặc legacy context/tools; respond luôn false.

Latest completed suite: **42/42 CNB tests PASS, 26.507s** trên DB disposable, bao gồm retention revoke regression. Docker full assistant image + UI build exit 0. Connector strict suite ở checkpoint trước **5/5 PASS, 0.008s**. Browser synthetic đã kiểm tra Channels mapping/toggle/offline state, People link/revoke/owner confirmation gate, Reports invalidation/regenerate v2; không console error. Reports/Channels/People không tràn document ở cả 5 viewport bắt buộc sau sửa min-width của shared Web shell. Screenshot thực đã xem trong tool output, chưa có file repo. Stack synthetic :8092 đã teardown cả volumes/network; hai env fixture còn ở `.local` (ignored, DB đã xóa) vì auto-review chặn thao tác cleanup. :8091 đã cập nhật image mới, health OK, `needs_setup=true`. Live QR/Zalo/LLM/delivery NOT RUN. R0.1–R0.3 vẫn PARTIAL; case/commitments/scheduler/publication/retention/backup/restore còn thiếu.

Next atomic task: bounded background processing/dead-letter và case engine. Không bật connector live hoặc scan QR thay operator. Sau đó schedules/private digest, retention/backup, security/restart regression.

Recovery: đọc RESUME_PROMPT/PROGRESS/TEST_REPORT, git status/log và `.local/cnb-assistant/coordinator-lease.json`. Không reset dirty files hoặc tạo coordinator thứ hai. Helper `pema-agent/infra/cnb-assistant/coordinator-lease.ps1 -Action Acquire|Renew|Release -Owner <unique-session-id> -NextTask '<atomic task>'` dùng OS lock và atomic lease. Lượt phục hồi này dùng owner `heartbeat-recovery-1153` sau khi lease cũ hết hạn; xem file lease để biết owner/expiry hiện hành. Heartbeat Codex 30 phút đã ACTIVE, ID `44f0987f-4df6-4ba4-8c33-90be1a96bed9`; không tạo automation trùng. Manual recovery vẫn cần khi app tắt.

Không push/merge, không tác động production hoặc dùng dữ liệu khách thật. Baseline cũ discovery 0 tests không phải regression pass. Xem TEST_REPORT cho lệnh chính xác và lịch sử lỗi.
