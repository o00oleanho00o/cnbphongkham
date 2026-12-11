# Handoff CNB Assistant

Checkout `C:\codex\general\cnbphongkham`, branch `feat/cnb-assistant`, base `3d37741d1bf45bdeb8f53c937a4bc09af6bf5d8b`.

CNB chạy riêng tại http://localhost:8091; DB không publish port, network/volumes/secrets độc lập. Không thay đổi stack Clinic tại :3000/:8000. Owner chính chưa được tạo ở checkpoint trước; không tạo tài khoản mặc định. `.env` và `package-pormpt-no-commit/` không commit.

Start từ root: `docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml up -d --build`. First setup: `pema-agent/infra/cnb-assistant/setup.ps1` tạo secrets nếu chưa có, từ chối ghi đè. Dùng cùng compose + `stop` để dừng và giữ data. Hướng dẫn chi tiết: `pema-agent/infra/cnb-assistant/README.md`.

Đã có migration 0001–0004, scoped durable ingress/dedupe, strict Zalo admission opt-in, owner auth/JWKS/BFF, project/people/identity API, source preview/evidence/fact review/history/correction/delete, task transition/timeline, request intake + assessment/inbox và owner chat scoped tools. UI thật gồm My Day, Context Studio, Memory Explorer, Work, People, Action Inbox, AI Chat và Reports. Chat UI hiện read-only; cần cấu hình Model trong Web.

Report private có per-project lock/period dedupe, invalidation khi dữ liệu thay đổi, xóa body dẫn xuất khi source bị xóa, regenerate tăng revision. Không publication/send/scheduler. Intake mới owner-run bounded batch, chưa background worker/dead-letter. Customer/group không được gọi owner chat hoặc legacy context/tools; respond luôn false.

Latest: **36/36 CNB tests PASS, 17.638s** trên DB disposable; Docker shared UI build/migration/start exit 0; CNB health OK. Connector strict suite ở checkpoint trước **5/5 PASS, 0.008s**. Browser trước đây đã kiểm tra import→memory→task→reported_done→owner confirm trên stack synthetic riêng rồi xóa; tab Inbox/Chat/Reports và responsive matrix chưa browser-run. Live QR/Zalo/LLM/delivery NOT RUN. R0.1–R0.3 vẫn PARTIAL; case/commitments/scheduler/publication/retention/backup/restore còn thiếu.

Next atomic task: Channels UI dùng existing fixed-route BFF + project conversation mapping/pause; People identity verify/revoke UI. Xác minh auth/error/revocation và browser synthetic. Không bật connector live hoặc scan QR thay operator. Sau đó bounded background processing/dead-letter, case engine, schedules/private digest, retention/backup, security/restart regression.

Recovery: đọc RESUME_PROMPT/PROGRESS/TEST_REPORT, git status/log và `.local/cnb-assistant/coordinator-lease.json`. Không reset dirty files hoặc tạo coordinator thứ hai. Helper `pema-agent/infra/cnb-assistant/coordinator-lease.ps1 -Action Acquire|Renew|Release -Owner <unique-session-id> -NextTask '<atomic task>'` dùng OS lock và atomic lease. Coordinator hiện tại `main-chat`; chỉ recovery owner mới sau expiry và xác minh chat chính dừng. Heartbeat Codex 30 phút đã được tool xác nhận ACTIVE ở checkpoint trước; không tạo automation trùng. Manual recovery vẫn cần khi app tắt.

Không push/merge, không tác động production hoặc dùng dữ liệu khách thật. Baseline cũ discovery 0 tests không phải regression pass. Xem TEST_REPORT cho lệnh chính xác và lịch sử lỗi.
