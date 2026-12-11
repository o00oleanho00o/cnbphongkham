# Architecture decisions

## ADR-001 — Plugin CNB độc lập (11/12/2026)

Dùng `plugins/cnb_assistant/`, profile `agents/cnb-assistant/`, prefix `cnb_` trong schema `agent_rt`. Dedicated PostgreSQL instance/database `cnb_assistant`, runtime role của agent chỉ trong instance CNB, network và volumes riêng. Không mount Clinic volumes, không credential Clinic. Web plugin là auth/shell. Không bật sso/crm/follow_up/knowledge/conversations/skills legacy trong profile CNB. Memory session legacy tắt; chỉ scoped service được đọc business state.

Knowledge/conversations legacy không đủ project/audience isolation. CNB lưu source/event canonical riêng, không đồng bộ một bản sao thứ hai vào legacy stores. Sau này chỉ tái dùng parser/ranking qua adapter có scope.

## ADR-002 — Contract và release gates

OwnerContext được tạo từ authenticated request principal và plugin tenant/agent; body không được chọn tenant/owner. API prefix `/v1/plugins/cnb_assistant`. IDs opaque; tất cả đọc/ghi yêu cầu tenant+agent và scope hợp lệ. Revision mismatch 409, invisible 404. Customer scope không dùng generic gateway chat hay legacy memory/tools. Chưa có customer path đủ kiểm chứng thì live response disabled.

Ingress opt-in service `durable-ingress`, bắt buộc await trước ACK. Unknown group/DM không lưu body. Dedupe theo account/channel/conversation/message; observed/inbound cùng source id. Original timestamp nullable, receipt timestamp riêng. Không LLM trong callback. Lỗi DB không ACK.

R0.1 được đánh dấu partial cho tới standalone connector auth/QR, strict capture, durable replay và regression được kiểm thử. R0.2–R0.5 phát triển incremental, không gọi completed nếu thiếu UI/API/migration/security gate.

## ADR-003 — Phát triển và recovery

Thực hiện tuần tự vì toolset không có subagent API. Không giả lập workers. Operator đã cho phép checkpoint 30 phút; dùng heartbeat gắn chat nếu tool chấp nhận, không cron/workaround. Lease/lock local nằm `.local/cnb-assistant/` (Git ignore). Checkpoint mọi unit/commit. Không scheduler sản phẩm nào được phép launch Codex.

## ADR-004 — Connector admin độc lập

CNB plugin giữ Ed25519 private key được mã hóa trong plugin storage, công khai JWKS ở `/v1/hooks/cnb_assistant/jwks`. Owner bearer session được kiểm tra trước khi BFF gọi các route Zalo admin cố định bằng JWT 60 giây (iss cnb-assistant, aud cnb-zalo-admin). Không trả JWT/service key ra trình duyệt, không dùng Clinic issuer. Connector ở network CNB, không publish port và chỉ chạy khi operator bật compose profile `connector`; STRICT_ADMISSION buộc allowlist nội dung trước mọi contact/outbox side effect. Live response vẫn khóa. QR routes chuyển tới API `/login` và `/login/status` hiện hữu, không dựng mã QR giả.

## ADR-005 — Hoàn tất onboarding Zalo độc lập project

Menu `Tài khoản Zalo` mở trực tiếp `#/p/cnb_assistant/zalo`, không yêu cầu tạo project. Tái sử dụng account store, QR bridge, callback credential sealing và JWKS verifier hiện có. UI đặt tên tài khoản và sinh ID bằng `crypto.getRandomValues` để dùng được cả HTTP LAN; không dựa vào `crypto.randomUUID` vốn cần secure context. Poll QR tối đa 3 phút; trạng thái QR success chỉ là trung gian, phải có `has_credentials && running` mới báo tài khoản kết nối. Pause/resume giữ phiên. BFF chỉ cho đổi enabled, không nhận allowlist/host/key từ browser; upstream 401/403 trả 503 đã redacted để không làm mất Web session.

Helper `enable-zalo.ps1` là thao tác local operator: provision registry mã hóa của plugin connectors bằng CNB runtime role và CNB home, giữ key hiện có và không impersonate Web user. Không đổi key khi connector revoked/disabled/mismatch, không tạo tài khoản Zalo hoặc QR tự động. AccountStore chỉ ở chế độ strict khởi tạo response allowlists rỗng, group response/typing tắt; legacy defaults giữ nguyên. Profile connector được operator yêu cầu hoàn thiện và đã bật trên local; listen vẫn cần mapping/retention và đồng bộ owner duyệt.
