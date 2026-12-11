# Handoff CNB Assistant

Checkout `C:\codex\general\cnbphongkham`, branch `feat/cnb-assistant`, base `3d37741d1bf45bdeb8f53c937a4bc09af6bf5d8b`.

Audit/ADR/spec đã đọc. Foundation CNB hiện chạy tại localhost:8091 trên compose riêng, PostgreSQL không publish port, network/volumes riêng. Owner chưa tạo (setup qua Web). Chưa có release R0.1 nào hoàn tất: strict capture và standalone Zalo QR/JWKS chưa xong. Stack Clinic localhost:3000/8000 vẫn giữ nguyên.

Start: `docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml up -d --build`. Lần đầu tạo secrets với `pema-agent/infra/cnb-assistant/setup.ps1`, script từ chối ghi đè. Không dùng .env.example như secret thật. Stop giữ data: cùng compose command + `stop`.

Foundation tests isolated DB: 14/14 PASS sau sửa query CAST nullable parameter. New 0002 work/memory/identity tests are running against a fresh disposable DB; update TEST_REPORT with final count. Dashboard/API chỉ owner, respond luôn false; generic customer chat không được dispatch. Next: commit R0.2/R0.3 backend, then Context Studio and work review panels.

Manual recovery: đọc RESUME_PROMPT và PROGRESS, kiểm tra git status/log, `.local/cnb-assistant/coordinator-lease.json`, tiến trình Docker/tool sessions. Không tạo coordinator thứ hai khi lease hiệu lực. Khi hết lease và không có lượt chính đang chạy, nhận lock độc quyền, ghi lease mới rồi tiếp tục next atomic task. Không reset dirty files; không lặp migration đã chạy; không spawn worker không có API.

Actual baseline: compile exit 0 khi pycache đặt /tmp; unittest discovery 0 tests. Live UAT chưa chạy. Cần bổ sung test security/replay/API và smoke deployment độc lập.

Tài liệu gốc nằm `docs/CNB-ASSISTANT/`; `package-pormpt-no-commit/` là file operator, không stage/commit. Không credential thực được thêm. Xem TEST_REPORT để biết giới hạn.
