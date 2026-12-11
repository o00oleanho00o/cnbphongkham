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

Chỉ mock/synthetic ingress được kiểm chứng. Zalo live/QR chưa gắn vào stack này vì standalone connector owner auth/JWKS và live UAT chưa hoàn tất. Connector code có chế độ `STRICT_ADMISSION=true` cho deployment riêng; không bật bằng cách lấy credential Clinic. Chưa bật outbound; không tạo connector key thật hoặc thu dữ liệu khách hàng trước security gates/UAT. `respond=true` bị từ chối. Generic runtime không xử lý inbound CNB; durable receiver ghi allowed events trước ACK.

Khi operator đã hoàn tất security review và có Zalo test account, connector profile dùng `--profile connector`. Tạo account và QR chỉ qua CNB Web owner; không mở port Zalo ra host. Việc bật profile là hành động vận hành riêng, chưa được chạy trong các test hiện tại. Bật profile cần `CNB_ZALO_SECRET` và sau khi account được tạo cần đặt `CNB_CONNECTOR_KEY` bằng key issued by the agent connector page; nếu để trống, connector sẽ không đăng ký kênh và không thu dữ liệu.

Test integration (database tạm tự tạo/xóa, chỉ trong instance CNB):

```powershell
docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml run --rm --no-deps -e PYTHONPATH=/workspace/pema-agent/backend/apps/agent/plugins:/workspace/pema-agent/backend/apps/agent -v "${PWD}:/workspace:ro" migrate python -m unittest discover -s /workspace/pema-agent/backend/apps/agent/plugins/cnb_assistant/tests -p 'test*.py' -v
```

Source/migration/checkpoint: `docs/CNB-ASSISTANT/`. Không commit `.env`, database, Zalo credentials, dữ liệu thật. Backup/restore và live UAT là release gates còn mở, không suy diễn từ healthcheck.
