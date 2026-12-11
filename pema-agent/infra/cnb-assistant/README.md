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

Connector riêng có `STRICT_ADMISSION=true`. Web có menu **Tài khoản Zalo** độc lập với project; không dùng trang Connectors để đăng nhập nick. Luồng API tạo tài khoản, QR, tạm dừng/kết nối lại được kiểm thử synthetic; QR/quét điện thoại thật vẫn cần operator UAT. `respond=true` bị từ chối; durable receiver ghi allowed events trước ACK.

Trong CNB, tạo project có retention policy rồi chọn Channels. Map bằng đúng account ID và thread ID; kênh thực tế là `zalo-<account-id>`. Mapping mới luôn giữ listen tắt. Owner duyệt listen trên mapping, sau đó dùng “Đồng bộ listen đã duyệt” ở tài khoản để gửi allowlist do server tính sang connector. Pause chặn tiếp nhận CNB ngay; cần đồng bộ lại để dừng capture tại connector. Project archived hoặc thiếu retention sẽ không được capture/derive work.

People & Identity cho phép liên kết UID theo provider/account/person và thu hồi bằng revision. Owner identity yêu cầu checkbox xác nhận riêng; record không tạo tài khoản đăng nhập hoặc tự cấp outbound. Reports lưu riêng theo project/kỳ, tự vô hiệu hóa khi task/request/nguồn thay đổi và “Tạo lại” tăng revision. Background scheduler, publication và sending chưa triển khai.

Để bật dịch vụ Zalo sau khi assistant chạy:

```powershell
pema-agent/infra/cnb-assistant/enable-zalo.ps1
```

Helper cấu hình connector registry bằng runtime role và khóa mã hóa CNB hiện có, giữ nguyên key khi chạy lại, rồi build/start profile `connector`. Không tạo Web user, không in key và không tự đăng nhập. Nếu connector đã bị thu hồi/tắt hoặc key khác với registry, helper dừng để operator xử lý ở Connectors; không reset. Giữ backup `.env` và volume `cnb-home`/`cnb-zalo`: mất `CNB_ZALO_SECRET` sẽ không giải mã được phiên đã lưu. Không publish port Zalo hay DB.

Trên Web, bấm **Tài khoản Zalo** ở menu trái → điền tên → xác nhận thông báo tài khoản cá nhân → **Thêm tài khoản Zalo** → **Đăng nhập bằng QR**. Mở Zalo điện thoại để quét và xác nhận. Web tự theo dõi tối đa 3 phút, hiện lỗi/hết hạn và cho tạo lại QR. Khi Zalo đã xác nhận, Web kiểm tra phiên đã lưu và tài khoản thực sự chạy trước khi báo kết nối thành công. **Tạm dừng** giữ phiên, **Kết nối lại** bật lại tài khoản; nếu phiên bị Zalo hủy, dùng **Đăng nhập lại bằng QR**.

Đăng nhập không bật listen. Trong CNB Assistant → chọn project → Channels, tạo mapping bằng mã kết nối `zalo-<account-id>` hiển thị dưới tài khoản, chỉ nhập phần `<account-id>` vào ô Account ID. Duyệt nhóm/DM rồi **Đồng bộ hội thoại đã duyệt**. DM/nhóm khác bị chặn trước lưu nội dung; auto reply/reaction/friend acceptance mặc định tắt cho tài khoản CNB. Không khôi phục lịch sử cũ; không tự mời vào nhóm. Mỗi lần đổi mapping cần đồng bộ lại.

Test integration (database tạm tự tạo/xóa, chỉ trong instance CNB):

```powershell
docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml run --rm --no-deps -e PYTHONPATH=/workspace/pema-agent/backend/apps/agent/plugins:/workspace/pema-agent/backend/apps/agent -v "${PWD}:/workspace:ro" migrate python -m unittest discover -s /workspace/pema-agent/backend/apps/agent/plugins/cnb_assistant/tests -p 'test*.py' -v
```

Source/migration/checkpoint: `docs/CNB-ASSISTANT/`. Không commit `.env`, database, Zalo credentials, dữ liệu thật. Backup/restore và live UAT là release gates còn mở, không suy diễn từ healthcheck.

LAN: đặt CNB_BIND_HOST=0.0.0.0 trong .env rồi recreate assistant. Truy cập http://192.168.100.188:8091 từ máy cùng mạng; IP phụ thuộc máy host. Nếu Windows Firewall chặn, chỉ mở TCP 8091 cho LocalSubnet. PostgreSQL và connector không publish port.
