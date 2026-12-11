# CNB Assistant local

Chạy từ repository root trong PowerShell:

```powershell
pema-agent/infra/cnb-assistant/setup.ps1
docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml up -d --build
```

Mở http://localhost:8091. Lần đầu tạo tài khoản owner ở Web (mật khẩu tối thiểu 10 ký tự); không có tài khoản/mật khẩu demo mặc định. Model/API key cấu hình qua trang Model sau đăng nhập; key được mã hóa. Không cần model để tạo project hoặc giữ bằng chứng thủ công.

Stack có PostgreSQL riêng `cnb_assistant`, network/volumes prefix `cnb-assistant`, không publish database. Không dùng credential, volumes hoặc network Clinic. Port Web mặc định chỉ bind loopback. Remote deployment cần TLS/reverse proxy, chưa được nghiệm thu.

```powershell
# Logs / health
docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml logs --tail 100 assistant migrate
Invoke-RestMethod http://localhost:8091/health
# Stop, giữ dữ liệu
docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml stop
```

Chỉ mock/synthetic ingress được kiểm chứng. Standalone connector owner auth/JWKS và Channels/Identity Web đã có; profile connector live chưa chạy và QR/live UAT chưa hoàn tất. Connector có `STRICT_ADMISSION=true` cho deployment riêng. `respond=true` bị từ chối; durable receiver ghi allowed events trước ACK.

Trong CNB, tạo project có retention policy rồi chọn Channels. Map bằng đúng account ID và thread ID; kênh thực tế là `zalo-<account-id>`. Mapping mới luôn giữ listen tắt. Owner duyệt listen trên mapping, sau đó dùng “Đồng bộ listen đã duyệt” ở tài khoản để gửi allowlist do server tính sang connector. Pause chặn tiếp nhận CNB ngay; cần đồng bộ lại để dừng capture tại connector. Project archived hoặc thiếu retention sẽ không được capture/derive work.

People & Identity cho phép liên kết UID theo provider/account/person và thu hồi bằng revision. Owner identity yêu cầu checkbox xác nhận riêng; record không tạo tài khoản đăng nhập hoặc tự cấp outbound. Reports lưu riêng theo project/kỳ, tự vô hiệu hóa khi task/request/nguồn thay đổi và “Tạo lại” tăng revision. Background scheduler, publication và sending chưa triển khai.

Khi operator đã hoàn tất security review và có Zalo test account, connector profile dùng `--profile connector`. Tạo account và QR chỉ qua CNB Web owner; không mở port Zalo ra host. Việc bật profile là hành động vận hành riêng, chưa được chạy trong các test hiện tại. Bật profile cần `CNB_ZALO_SECRET` và sau khi account được tạo cần đặt `CNB_CONNECTOR_KEY` bằng key issued by the agent connector page; nếu để trống, connector sẽ không đăng ký kênh và không thu dữ liệu.

Test integration (database tạm tự tạo/xóa, chỉ trong instance CNB):

```powershell
docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml run --rm --no-deps -e PYTHONPATH=/workspace/pema-agent/backend/apps/agent/plugins:/workspace/pema-agent/backend/apps/agent -v "${PWD}:/workspace:ro" migrate python -m unittest discover -s /workspace/pema-agent/backend/apps/agent/plugins/cnb_assistant/tests -p 'test*.py' -v
```

Source/migration/checkpoint: `docs/CNB-ASSISTANT/`. Không commit `.env`, database, Zalo credentials, dữ liệu thật. Backup/restore và live UAT là release gates còn mở, không suy diễn từ healthcheck.

LAN: đặt CNB_BIND_HOST=0.0.0.0 trong .env rồi recreate assistant. Truy cập http://192.168.100.188:8091 từ máy cùng mạng; IP phụ thuộc máy host. Nếu Windows Firewall chặn, chỉ mở TCP 8091 cho LocalSubnet. PostgreSQL và connector không publish port.
