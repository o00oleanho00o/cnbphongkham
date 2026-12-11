# Handoff CNB Assistant

Checkout `C:\codex\general\cnbphongkham`, branch `feat/cnb-assistant`, base `3d37741d1bf45bdeb8f53c937a4bc09af6bf5d8b`.

Audit/ADR/spec đã đọc; Section B bắt đầu tiếp theo. Chưa có implementation release nào hoàn tất. Stack Clinic localhost:3000/8000 vẫn chạy, giữ nguyên. CNB phải dùng port/network/volumes riêng.

Manual recovery: đọc RESUME_PROMPT và PROGRESS, kiểm tra git status/log, `.local/cnb-assistant/coordinator-lease.json`, tiến trình Docker/tool sessions. Không tạo coordinator thứ hai khi lease hiệu lực. Khi hết lease và không có lượt chính đang chạy, nhận lock độc quyền, ghi lease mới rồi tiếp tục next atomic task. Không reset dirty files; không lặp migration đã chạy; không spawn worker không có API.

Actual baseline: compile exit 0 khi pycache đặt /tmp; unittest discovery 0 tests. Live UAT chưa chạy. Cần bổ sung test security/replay/API và smoke deployment độc lập.

Tài liệu gốc nằm `docs/CNB-ASSISTANT/`; `package-pormpt-no-commit/` là file operator, không stage/commit. Không credential thực được thêm. Xem TEST_REPORT để biết giới hạn.
