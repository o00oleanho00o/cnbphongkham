# Handoff CNB Assistant

Checkout `C:\codex\general\cnbphongkham`, branch `feat/cnb-assistant`, base `3d37741d1bf45bdeb8f53c937a4bc09af6bf5d8b`.

CNB chạy riêng tại http://localhost:8091; DB không publish port, network/volumes/secrets độc lập. Không thay đổi stack Clinic tại :3000/:8000. Owner chính chưa được tạo ở checkpoint trước; không tạo tài khoản mặc định. `.env` và `package-pormpt-no-commit/` không commit.

Start từ root: `docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml up -d --build`. First setup: `pema-agent/infra/cnb-assistant/setup.ps1` tạo secrets nếu chưa có, từ chối ghi đè. Dùng cùng compose + `stop` để dừng và giữ data. Hướng dẫn chi tiết: `pema-agent/infra/cnb-assistant/README.md`.

Đã có migration 0001–0005, scoped durable ingress/dedupe, strict Zalo admission opt-in, owner auth/JWKS/BFF, project/people/identity API, source preview/evidence/fact review/history/correction/delete, task transition/timeline, request intake + assessment/inbox, owner chat scoped tools, conversation mapping/pause, connector allowlist derivation, private report và bounded ingress worker/dead-letter. UI thật gồm My Day, Context Studio, Memory Explorer, Work, People/Identity, Action Inbox, Activity, AI Chat, Reports và Channels. Chat UI hiện read-only; cần cấu hình Model trong Web.

Report private có per-project lock/period dedupe, invalidation khi dữ liệu thay đổi, xóa body dẫn xuất khi source bị xóa, regenerate tăng revision. Không publication/send/scheduler. Intake marker không gọi model; background worker là opt-in profile, savepoint + retry/dead-letter + Activity owner review; không outbound. Customer/group không được gọi owner chat hoặc legacy context/tools; respond luôn false.

Latest completed suite: **51/51 CNB tests PASS, 28.607s** trên DB disposable, bao gồm bounded retry/dead-letter and Activity tests. Full Docker/UI build exit 0; migration 0005 applied exactly once to :8091, health OK, `needs_setup=true`, runtime heartbeat real. Connector strict suite **5/5 PASS** at prior checkpoint. Synthetic Activity UAT checked owner-only evidence, retry to pending v3, durable pause through assistant restart, resume, and no console errors; fixture stack/volumes/network were torn down. Live QR/Zalo/LLM/delivery NOT RUN. R0.1–R0.3 remain PARTIAL; commitments/cases/scheduler/publication/retention/backup/restore remain.

Next atomic task: commitments/cases and scheduler/private digest. Do not enable live connector or scan QR in place of operator UAT. Then retention/backup and security/restart regression.

Recovery: đọc RESUME_PROMPT/PROGRESS/TEST_REPORT, git status/log và `.local/cnb-assistant/coordinator-lease.json`. Không reset dirty files hoặc tạo coordinator thứ hai. Helper `pema-agent/infra/cnb-assistant/coordinator-lease.ps1 -Action Acquire|Renew|Release -Owner <unique-session-id> -NextTask '<atomic task>'` dùng OS lock và atomic lease. Lượt phục hồi này dùng owner `heartbeat-recovery-1153` sau khi lease cũ hết hạn; xem file lease để biết owner/expiry hiện hành. Heartbeat Codex 30 phút đã ACTIVE, ID `44f0987f-4df6-4ba4-8c33-90be1a96bed9`; không tạo automation trùng. Manual recovery vẫn cần khi app tắt.

Không push/merge, không tác động production hoặc dùng dữ liệu khách thật. Baseline cũ discovery 0 tests không phải regression pass. Xem TEST_REPORT cho lệnh chính xác và lịch sử lỗi.

## Checkpoint 11/12/2026 — commitments và LAN
Commitments/work review: full PostgreSQL integration suite 53/53 PASS (31.283s); Docker image, TypeScript và Vite build exit 0. Migration runner chỉ apply 0006_commitment_review.sql. Main assistant recreated; LAN health http://192.168.100.188:8091/health trả 200/status ok. Browser UAT commitments còn pending. LAN binding cấu hình qua CNB_BIND_HOST; local .env đặt 0.0.0.0, không commit secret. Tạo Windows Firewall rule LocalSubnet TCP 8091 bị Access denied; cần Administrator nếu máy khác bị chặn. Không live Zalo/outbound/production. User đã cho phép push feat/cnb-assistant; không merge.

## Latest handoff — 11/12/2026 21:00 (Asia/Ho_Chi_Minh)

Zalo login slice đã được triển khai vào main local :8091, LAN URL `/ui/web/#/p/cnb_assistant/zalo`. Left menu Tài khoản Zalo không cần project. Service `cnb-assistant-zalo-1` healthy, no published port, registry provisioned qua `enable-zalo.ps1` (giữ key/secrets). Web thực tế đang có một tài khoản running/has_credentials, 0 group/DM allowlist; không thay đổi tài khoản này hoặc chạy QR/revoke/delete tự động. Không đọc dữ liệu khách thật, không outbound. User vẫn tự chọn mappings trước listen; không tự grant từ login.

Latest full suite **57/57 PASS, 34.987s**, strict connector **5/5 PASS**, Ruff F/I, TypeScript/Vite/full build pass. Disposable browser test dùng connector API/verifier thật và synthetic bridge, xác minh tạo nick/QR states/auto success/pause/resume/reload + 5 viewport overflow checks; fixture :8092 đã teardown cả volumes/network. Main bundled bridge đã smoke running=true/error=None trước tài khoản live xuất hiện. Không ghi danh tính/QR thật vào docs. Live reconnect/real groups/history/roster/send chưa nghiệm thu.

Atomic task này không có migration. Next: commitments browser UAT còn pending, rồi case engine integration và scheduler/private digest theo kế hoạch gốc. Không dùng trạng thái account connected làm bằng chứng live message ingest/delivery. Lease owner `zalo-integration-2010`; xem JSON hiện hành trước nhận lock. Các checkpoint trên là lịch sử, phần này là trạng thái mới nhất. Tài liệu vận hành: `pema-agent/infra/cnb-assistant/README.md`.


## Đang triển khai 11/12/2026 21:10 — Duyệt nhóm và trả lời
User đã kết nối nick và phản hồi group policy khó dùng. Commit 5f1608d8 đã hoàn tất onboarding. Đang bổ sung discovery tên nhóm có phân trang, form project + off/listen/reply một lần Lưu & áp dụng, migration 0007/public note + reply queue. Reply chỉ khi @, model chỉ chọn dòng owner duyệt cho cả nhóm; không dùng private KB/tools/history. Worker recheck revoke/expiry trước send, connector immediate one-part dedupe/unknown không retry. Main chưa apply 0007 và chưa tự bật quyền nhóm nào. Mốc test giữa chừng 62/62 PASS; bổ sung connector dedupe/routing test, full rerun/build/UAT pending. Không được claim live trả lời đã pass.

## Latest handoff — 11/12/2026 21:23

Hoàn tất nhóm UI và bounded reply tại `http://192.168.100.188:8091/ui/web/#/p/cnb_assistant/zalo-groups`. Main có 0007 applied một lần, assistant/postgres/zalo healthy; account giữ phiên qua recreate. Đọc metadata live thành công 7 nhóm; không owner policy write hoặc outbound nhóm thật bằng agent. Chỉ bật khi owner tự chọn mode + note công bố + consent + expiry. Đây là trả lời từ public note được duyệt, chưa phải tự do private Second Brain/DM/file. Không mở generic dispatcher.

**64/64 PASS, 42.924s**, strict **5/5 PASS**, bridge tsc, Ruff F/I, full Docker/UI build pass. Synthetic browser kiểm chứng configure/sync, signed ingress → persisted queue → real job → connector direct route với fake provider → UI provider_sent, tắt group và API readback revision 2. Năm viewport pass, console errors empty, fixture stack+volumes/network removed. Live response/model/delivery/outage recovery còn NOT RUN. Chi tiết/giới hạn tại README và TEST_REPORT/ADR-006.

Commit onboarding `5f1608d8` đã có local; group slice sẽ commit riêng sau checkpoint này. Giữ secrets/real account/names/IDs ngoài Git, không reset package-pormpt-no-commit. Migration 0007 không được chạy lại. Không tự bật nhóm, gửi tin hay retry unknown khi resume. Next atomic: commitments browser UAT rồi case integration/private digest; tổng release vẫn partial.

