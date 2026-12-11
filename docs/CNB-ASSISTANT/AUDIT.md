# Audit CNB Assistant

Ngày 11/12/2026, Asia/Ho_Chi_Minh. Base: `3d37741d1bf45bdeb8f53c937a4bc09af6bf5d8b`; nhánh `feat/cnb-assistant`.

## Repository và baseline

- Đã đọc toàn bộ 14 tài liệu đặc tả từ ZIP do operator cung cấp; giải nén vào thư mục này. Giữ nguyên thư mục `package-pormpt-no-commit/` ngoài commit.
- Đã đọc AGENTS.md, AGENT.md và bộ Scope → Spec → ModuleMap → Architecture PB01.
- Python 3.12, uv workspace, FastAPI, SQLAlchemy async/psycopg; agent-core độc lập Clinic. Agent runtime dùng schema `agent_rt` và role `agent_rt_app`.
- Plugin được discovery từ `apps/agent/plugins`, profile từ `agents/`; manifest API 1. `register(ctx)` đăng ký admin routes, signed hooks, job, case, service, tool và UI.
- Migration plugin là SQL tuần tự `0001_*.sql`, table prefix được kiểm tra; checksum bất biến, runtime không DDL. Core dùng Alembic.
- `web` plugin cung cấp setup một owner, scrypt, JWT bearer, password/token revocation, rate limit login. API keys chỉ có chat scope. Plugin admin routes được gateway kiểm tra admin trước khi dispatch.
- UI React/Vite dùng `window.__PEMA_AGENT__`; plugin script IIFE dùng React của shell. Image build hiện liệt kê từng UI, cần bổ sung CNB UI.
- Máy có Docker, Node; không có uv/bun trên PATH. Chạy Python/build qua image/container và mount checkout.
- Baseline image đã build trong bước khởi chạy trước. `PYTHONPYCACHEPREFIX=/tmp/pycache python -m compileall ...` exit 0. Lần compile đầu thiếu quyền ghi __pycache__ là lỗi cách gọi; không phải syntax failure.
- `python -m unittest discover -v` trên image: **0 tests**, `NO TESTS RAN`; repo không chứa suite pytest hiện hữu được discover. Không coi đây là test pass.
- Stack Clinic local hiện healthy (API, frontend, agent, Postgres, Redis, Zalo). Không thay đổi/restart stack này cho CNB.

## Rủi ro và quyết định tích hợp

| Vị trí | Thực tế | Xử lý CNB |
|---|---|---|
| connector observed → host.observe | listener lỗi/timeout bị nuốt, vẫn ACK | service ingress bắt buộc ghi DB trước ACK; opt-in, Clinic giữ semantics |
| Zalo access | DM mặc định cho tất cả; group allowlist riêng | CNB deployment strict admission; live off đến gate an toàn |
| conversations / knowledge | canonical store hiện tại không có project/audience constraint đủ cho CNB | không bật trong profile CNB; CNB scoped source/event store là canonical duy nhất cho CNB |
| web auth | một owner, không cần Clinic | tái dùng; cấu hình first setup localhost |
| connector admin JWT | JWKS asymmetric của Clinic | cần standalone adapter; chưa bật QR/live trước khi hoàn tất |
| case engine | có plugin CaseSpec, open/wake, store bền; bỏ group inbound mặc định | wake qua business event đã kiểm quyền, không bỏ bảo vệ group toàn cục |
| proactive | acceptance không chứng minh provider delivery | private outbox tách biệt, không tuyên bố delivered |

## Ownership

Không có spawn_agent/followup_task trong toolset hiện tại. Không có worker phụ đã được tạo. Lead thực hiện tuần tự:

- Lead: `plugins/cnb_assistant/**`, profile CNB, migration ordering, security/service/API contracts.
- Lead deployment: `infra/cnb-assistant/**`; chỉ sửa image shared khi có regression verification.
- Lead connector: opt-in changes ở connectors plugin/Zalo; không sửa Clinic business domain.
- Lead UI: `plugins/cnb_assistant/ui/**`, dùng SDK shell.
- Lead integration: tests trong plugin, docs checkpoint/report, git commits.

Không có hai tác nhân cùng sửa đường dẫn. Live QR/Zalo, delivery, roster/history chưa kiểm thử và không được giả lập thành kết quả thật.
