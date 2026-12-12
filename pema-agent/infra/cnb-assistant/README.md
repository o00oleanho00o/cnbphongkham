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

Con người cho phép liên kết UID theo provider/account/person và thu hồi bằng revision. Chỉ một hồ sơ chủ toàn workspace; xác minh nick không tự bật chat riêng. Báo cáo lưu riêng theo dự án/kỳ, tự vô hiệu hóa khi dữ liệu thay đổi và “Tạo lại” tăng phiên bản. Nhắc hẹn riêng và chat riêng cần quyền tương ứng; thông báo nhóm cần chủ duyệt từng bản trên Web. Gửi riêng cho nhân viên và báo cáo định kỳ tự động còn chưa có.

Để bật dịch vụ Zalo sau khi assistant chạy:

```powershell
pema-agent/infra/cnb-assistant/enable-zalo.ps1
```

Helper cấu hình connector registry bằng runtime role và khóa mã hóa CNB hiện có, giữ nguyên key khi chạy lại, rồi build/start profile `connector`. Không tạo Web user, không in key và không tự đăng nhập. Nếu connector đã bị thu hồi/tắt hoặc key khác với registry, helper dừng để operator xử lý ở Connectors; không reset. Giữ backup `.env` và volume `cnb-home`/`cnb-zalo`: mất `CNB_ZALO_SECRET` sẽ không giải mã được phiên đã lưu. Không publish port Zalo hay DB.

Trên Web, bấm **Tài khoản Zalo** ở menu trái → điền tên → xác nhận thông báo tài khoản cá nhân → **Thêm tài khoản Zalo** → **Đăng nhập bằng QR**. Mở Zalo điện thoại để quét và xác nhận. Web tự theo dõi tối đa 3 phút, hiện lỗi/hết hạn và cho tạo lại QR. Khi Zalo đã xác nhận, Web kiểm tra phiên đã lưu và tài khoản thực sự chạy trước khi báo kết nối thành công. **Tạm dừng** giữ phiên, **Kết nối lại** bật lại tài khoản; nếu phiên bị Zalo hủy, dùng **Đăng nhập lại bằng QR**.

Sau đăng nhập, mở menu **Nhóm Zalo & trả lời** → chọn tài khoản → **Tải danh sách nhóm**. Việc này chỉ đọc tên/ID nhóm, không lấy lịch sử hay danh sách thành viên. Bấm vào tên nhóm, chọn project rồi chọn **Tắt**, **Chỉ tiếp nhận** hoặc **Tiếp nhận + trả lời khi được @**. Bấm **Lưu & áp dụng** để lưu và đồng bộ trong một bước. Chỉ khi đồng bộ lỗi mới cần **Đồng bộ lại**. Project phải active và có thời hạn lưu. Không tự bật nhóm hoặc DM khác.

Để bật trả lời, owner nhập nội dung được phép chia sẻ với mọi thành viên nhóm, mỗi dòng một ý (tối đa 40 ý, 800 ký tự/ý), thời hạn 1–90 ngày và xác nhận quyền chia sẻ. Model chỉ chọn ý liên quan từ nội dung này; hệ thống gửi đúng dòng đã duyệt, không dùng lời văn tự sinh, memory riêng, lịch sử Web, công cụ hay dữ liệu project khác. Thiếu thông tin/model không sẵn sàng thì trả lời chưa có thông tin phù hợp. Đây là trả lời có giới hạn từ thông tin công khai cho nhóm, chưa phải truy vấn tự do toàn bộ Second Brain. Model cấu hình ở menu Model.

Chỉ câu hỏi @ trợ lý trong nhóm đã duyệt mới vào reply queue; tin quan sát thông thường chỉ được tiếp nhận. Worker kiểm tra lại project/retention, revision, quyền chia sẻ/hết hạn và destination trước gửi. Tối đa một phản hồi mỗi 15 giây/nhóm, một phần tối đa 1000 ký tự, câu hỏi chờ quá 3 phút bị hủy. Connector ghi dedupe trước gọi provider. Kết quả không rõ không tự retry; **Kiểm tra kết quả** hiển thị pending/provider_sent/unknown/canceled; provider_sent chưa có nghĩa delivered/read. Tài khoản tạm dừng hoặc nhóm off ngăn gửi. Hỏi “bạn là ai” dùng tên/vai trò công khai của trợ lý, không cần duyệt tri thức. Chat riêng có luồng xác minh/cấp quyền riêng ở hướng dẫn bên dưới. Không tự gửi giao việc, cam kết thương mại, nội dung KB riêng hoặc file.

Test integration (database tạm tự tạo/xóa, chỉ trong instance CNB):

```powershell
docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml run --rm --no-deps -e PYTHONPATH=/workspace/pema-agent/backend/apps/agent/plugins:/workspace/pema-agent/backend/apps/agent -v "${PWD}:/workspace:ro" migrate python -m unittest discover -s /workspace/pema-agent/backend/apps/agent/plugins/cnb_assistant/tests -p 'test*.py' -v
```

Source/migration/checkpoint: `docs/CNB-ASSISTANT/`. Không commit `.env`, database, Zalo credentials, dữ liệu thật. Backup/restore và live UAT là release gates còn mở, không suy diễn từ healthcheck.

LAN: đặt CNB_BIND_HOST=0.0.0.0 trong .env rồi recreate assistant. Truy cập http://192.168.100.188:8091 từ máy cùng mạng; IP phụ thuộc máy host. Nếu Windows Firewall chặn, chỉ mở TCP 8091 cho LocalSubnet. PostgreSQL và connector không publish port.


### Chủ workspace và hồ sơ trợ lý

Mở **Thiết lập trợ lý** từ menu trái: nhập tên/vai trò/cách xưng hô/bối cảnh riêng và tên/vai trò/giọng điệu trợ lý, rồi **Lưu thiết lập chung**. Đây là một hồ sơ toàn workspace, không cần chọn project. Hồ sơ được dùng cho chat riêng trên Web; trả lời nhóm hiện vẫn lấy nguyên văn nội dung được duyệt, chưa áp dụng persona riêng cho nhóm.

Mở **Con người** → chọn tài khoản trợ lý → **Lấy danh bạ Zalo**, hoặc tải nhóm rồi **Tải thành viên nhóm** → chọn đúng nick của bạn → tạo/chọn hồ sơ → tick **Đây là tài khoản của tôi** và xác nhận đã kiểm tra UID → **Xác nhận liên kết danh tính**. Tất cả nick owner phải cùng một hồ sơ chủ; không tạo chủ theo từng project. Thu hồi nick gỡ quyền nick đó, không xóa person chủ. Chưa có quy trình chuyển chủ sang người khác. Việc link UID chưa tự bật trả lời DM; cần bật tại **Thiết lập trợ lý → Chat riêng Zalo với bạn**.

Tri thức về dự án: chọn dự án → **Tài liệu** → nhập TXT/Markdown hoặc dán → lưu. Chat riêng tra cứu được ngay, không cần duyệt từng dòng. Chỉ chọn đoạn và xác nhận khi muốn lưu ý chính thành tri thức đã chốt. Thông tin riêng không tự được chia sẻ ra nhóm. AI Chat lưu lịch sử riêng theo chủ và dự án; menu Model cần cấu hình provider thật.


### Tài liệu dài và xác nhận tri thức

Tải TXT/Markdown hoặc dán nội dung vào **Tài liệu → Thêm tài liệu mới → Lưu tài liệu**. Nguồn được chia đoạn để trợ lý tìm và đọc trong chat riêng ngay; **không cần duyệt từng dòng**. Mở **AI Chat**, hỏi theo chủ đề, rồi bấm nút nguồn để xem đúng đoạn. Bản ghi cuộc họp giữ nhãn nguồn tham khảo chưa kiểm chứng; không tự coi đề xuất là quyết định hay thông tin hiện tại.

Nếu muốn ghi nhớ chính thức một ý quan trọng: mở bản gốc, chọn dòng đầu và cuối hoặc một kết quả tìm kiếm, viết ngắn gọn ý chính, chọn loại và lưu chờ xác nhận hoặc xác nhận khi đã kiểm tra. Trong **Tri thức**, lọc các ý chờ, tick các ý đã đọc và bấm **Xác nhận N ý đã chọn**. Batch chỉ áp dụng trang đang chọn, tối đa50; nếu có ý đã đổi revision, chưa ý nào được duyệt. Các ý đã được chủ sửa cần sửa riêng, xem lịch sử và lý do. Việc xác nhận không cấp quyền trả lời ra nhóm.

### Lệnh của chủ đã xác minh trong nhóm

Sau khi nhóm đã bật Trả lời và nick chủ đã liên kết UID ở Con người, @ đúng tài khoản trợ lý:
- `nhắc mọi người mai 9h họp`: gửi thông báo ngay trong nhóm hiện tại với nội dung này.
- `lên lịch ngày mai đi họp lúc 9h cho tôi`: lưu Công việc nội bộ đúng project của nhóm, trả ngày/giờ cụ thể. Chưa có nhắc tự động theo giờ.
- Lệnh sang nhóm khác, giao cho người chưa chọn, ngày/giờ thiếu hoặc đã qua cần làm rõ; không tự gửi/giao việc.

Chỉ nội dung chủ vừa ghi công khai được dùng để thông báo; tài liệu riêng tải lên không tự có quyền chia sẻ trong nhóm. Test live11/12 lúc23:24–23:25 đã quan sát thông báo và xác nhận lịch synthetic trong AgentTest; không gửi nhóm khác.

### Bật chat Zalo riêng với chủ workspace

Mở `#/p/cnb_assistant/profile` → Chat riêng Zalo với bạn. UID đã xác minh được tải tự động; không phải nhập lại theo dự án. Kiểm tra đúng account/UID, chọn số ngày cấp quyền và lưu tin, tích đồng ý rồi Bật chat riêng & đồng bộ. Trạng thái quyền đã lưu hiển thị riêng; ô đồng ý cho lần lưu kế tiếp có thể bỏ tick mà không tắt quyền đã lưu. Nút Tắt chat riêng dừng yêu cầu mới/pending; hết hạn quyền tự tắt. Nếu saved nhưng chưa synced, kiểm tra nick đã kết nối rồi lưu & đồng bộ lại.

Sau bật, nhắn trực tiếp `Xin chào`, `Dự án <tên> thế nào?`, hoặc hỏi chủ đề trong tài liệu. Trợ lý có hồ sơ chủ và công cụ đọc các dự án active, lịch sử8lượt riêng; nội dung tải lên vẫn là reference chưa xác nhận. Query chung đọc tối đa8dự án/lượt, có thể chọn project cụ thể. Đây không phải quyền chia sẻ ra nhóm. Không có công cụ gửi nhóm/nhân viên từ DM. `lên lịch ngày mai kiểm thử lúc9h cho tôi` lưu1task ở Cá nhân · chủ workspace; chưa có nhắc tự động. Dùng đúng nhóm và @ trợ lý để thông báo ngay cho nhóm.

Retention mặc định30ngày (1–365): raw DM, câu trả lời và việc tạo trực tiếp từ tin hết hạn bị xóa; việc Web độc lập không theo policy này. Tin đã gửi trên Zalo không tự thu hồi. Feature flag server `owner_dm_enabled` bật trong dedicated profile; mọi UID vẫn default off đến khi có Web consent. Không cần API key mới ngoài Model đã cấu hình.

UAT11/12:103integration/unit,13focused DM sau sửa default,5strict connector tests PASS; browser7ngày/14ngày→reload/tắt +5viewports PASS. Signed ingress→worker→real DB→dedicated route→fake provider tạo1task/1USER send, replay không trùng. Live DM/LLM Zalo chưa nghiệm thu; owner tự bật quyền thật trước. Main0012 applied một lần, không rerun SQL tay.

### Nhắc hẹn riêng một lần (migration0013)

Cập nhật này thay các mô tả scheduler cũ phía trên cho riêng nhắc hẹn một lần. Recurring briefing/digest và gửi từ DM sang nhóm vẫn chưa có.

Mở **Lịch & nhắc hẹn** → nhập nội dung → Ngày nhắc/Giờ nhắc/Múi giờ → chọn **Web** hoặc **Chat Zalo riêng của bạn + lưu Web** → **Đặt nhắc riêng**. Cá nhân không cần chọn dự án. Chọn Zalo cần nick owner đã xác minh và quyền chat riêng tại Thiết lập trợ lý còn hiệu lực qua giờ nhắc. Có thể nhắn riêng `nhắc tôi sau10phút uống nước` hoặc `nhắc tôi ngày mai8h kiểm tra báo cáo`. Lệnh `lên lịch...` chỉ ghi công việc; không tự đặt reminder.

Web đến giờ hiện trong Hôm nay, không có browser push. **Đã xem** cất khỏi Hôm nay, vẫn giữ lịch sử; không biến unknown thành gửi thành công. **Hủy nhắc** chỉ áp dụng nhắc chưa gửi, không thu hồi tin Zalo. Zalo kiểm tra lại quyền trước gửi, grant revision thay đổi sẽ chặn nhắc cũ; không tự sống lại khi bật quyền mới. Quá giờ15phút chuyển Quá giờ nhắc. Unknown cần kiểm tra chat trước khi tạo thay thế, không tự retry. Nhắc tạo từ DM bị xóa theo retention của tin gốc; Web reminder độc lập giữ theo project.

Profile CNB bật `reminders_enabled`, plugin default false. Dùng migration runner hỗ trợ trước khi recreate assistant image mới; không chạy SQL cũ thủ công. Từ repo root:

```powershell
docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml build migrate
docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml run --rm --no-deps migrate
docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml up -d --no-deps assistant
Invoke-RestMethod http://localhost:8091/health
```

Giữ volumes/home/keys; không chạy down -v trên main. Web hiển thị nhịp worker và lỗi; nếu chưa có nhịp gần đây, chưa tạo nhắc mới trên màn đó. Backup/restore và live Zalo reminder UAT còn mở. Không cần API key mới.

### Xem tình hình và so sánh dự án (migration0014)

Mở CNB Assistant → **Báo cáo**. Phần **Tình hình & so sánh dự án** hoạt động ngay cả khi thanh scope đang ở Tất cả dự án. Tick từ1 đến4 dự án rồi bấm **Xem tình hình** hoặc **So sánh dự án**. Bảng đọc toàn bộ số việc/yêu cầu/cam kết đã lưu theo cùng tiêu chí, có thời điểm cập nhật và phân biệt việc báo xong đang chờ bạn xác nhận. Nút **Xem công việc**, **Mở tài liệu**, **Thảo luận riêng** chuyển tới đúng dự án của dòng đó.

AI Chat trên Web có thể hỏi “Tình hình dự án đang mở thế nào?”; server tự chọn đúng phạm vi, không phải nhập mã dự án. Để so sánh nhiều dự án bằng hội thoại, dùng chat Zalo riêng sau khi đã xác minh UID và bật quyền ở Thiết lập trợ lý, ví dụ “So sánh Pema và dự án B, việc nào đang chờ tôi xác nhận?”. Trợ lý lấy danh sách dự án rồi dùng số liệu thực; thiếu dữ liệu hoặc trùng tên cần làm rõ. Không có công cụ này trong luồng trả lời nhóm. Không cần API key mới ngoài Model đã cấu hình.

Lịch sử AI Chat riêng được lưu theo dự án. Lượt hỏi tiếp giữ nguồn của các lượt đã dùng để trả lời; bấm nguồn mở đúng tài liệu/dòng. Khi nguồn bị xóa, đổi nội dung, hết thời hạn lưu hoặc phạm vi không còn hợp lệ, lượt phụ thuộc và tên cuộc trò chuyện được ẩn. Bạn có thể gửi câu hỏi mới trong cuộc trò chuyện đó hoặc tạo cuộc trò chuyện mới để dùng dữ liệu hiện tại; gửi lại request cũ không khôi phục nội dung hết hiệu lực. Dự án phải đang hoạt động và có thời hạn lưu. Migration0024 phải áp dụng trước khi recreate image mới; dùng runner chuẩn, không chạy lại SQL cũ.

Bảng là ảnh chụp hiện tại, không tính phần trăm tiến độ hoặc hoạt động phát sinh trong tuần. Bản chụp báo cáo cũ vẫn dùng tên kỳ làm nhãn; lọc hoạt động tuần/tháng và gửi report artifact/digest qua DM chưa triển khai. Dữ liệu đổi thì tạo lại bản chụp. Nếu project đổi scope/archive trong lúc trả lời, pending bị chặn; history cũ chưa đủ provenance không được đưa lại vào model. Tin đã gửi trên Zalo không thu hồi.

Dùng các lệnh build→migration runner→recreate assistant ở mục trên để nâng cấp. Runner chỉ apply0014 một lần sau0013; không chạy SQL cũ thủ công, giữ phiên Zalo/volumes. Trạng thái plugin đang tải hiển thị riêng với lỗi tải hoặc trang không tồn tại. Màn nhỏ có nút Menu để mở điều hướng. Xem TEST_REPORT/E2E_CASES cho bằng chứng synthetic và giới hạn live.

### Báo cáo riêng theo kỳ (migration0015)

Chọn dự án → **Báo cáo** → chọn hiện trạng/ngày/tuần/tháng và ngày nằm trong kỳ → **Tạo báo cáo**. Tuần từ thứ Hai đến hết Chủ nhật theo múi giờ dự án. Hoạt động trong kỳ lấy nhật ký tạo việc/yêu cầu và đổi trạng thái; việc còn tồn là tình hình tại lúc tạo, có thể có từ trước kỳ. Báo xong vẫn chờ chủ xác nhận, không suy ra phần trăm tiến độ hoặc lịch sử Zalo đầy đủ. Bản văn bản có thể chọn và sao chép trên HTTP LAN.

Trong AI Chat, nói `Tạo báo cáo tuần này cho dự án đang mở`. Khi được cấu hình Model, trợ lý tạo bản riêng và hiện **Mở bản lưu**; nút mở đúng dự án/phiên bản, kể cả sau tải lại. Trong chat Zalo riêng đã cấp quyền, nói `Tổng hợp báo cáo tuần này cho dự án …`; tên dự án chưa rõ cần làm rõ. Phản hồi có số liệu và chỉ dẫn mở **CNB Assistant → chọn dự án → Báo cáo**. Không gửi sang nhóm/nhân viên. Hỏi giải thích, ví dụ, trích dẫn hoặc phủ định không cấp công cụ tạo báo cáo.

Báo cáo tạo từ tin riêng Zalo xóa theo thời hạn lưu tin gốc. Đọc trên Web không đổi thời hạn; **Tạo lại với dữ liệu hiện tại** trên Web giữ bản độc lập. Bản Web độc lập không trở thành phụ thuộc tin DM khi hỏi lại. Xóa nguồn gốc/công việc vẫn vô hiệu hóa bản báo cáo và ẩn câu trả lời dẫn xuất; không khôi phục nội dung đã xóa. Bản cũ hết hiệu lực hoặc khác phiên bản sẽ yêu cầu tạo/mở bản mới. Có cache5phút; nút Tạo lại luôn tính lại.

Sau build, chạy migration runner rồi recreate assistant, giữ volumes/phiên. Runner chỉ thêm0015 sau0014. `report_generation_enabled` mặc định tắt ở plugin tổng quát, bật ở dedicated CNB profile; giới hạn tạo bản riêng từ yêu cầu rõ, không cho tool gửi ra ngoài.

### Nhờ trợ lý gửi lên nhóm từ chat riêng (migration0016)

Trong chat Zalo riêng đã bật quyền, nói `Nhắc lên nhóm AgentTest: Ngày mai 9h họp, mọi người nhớ chuẩn bị.` Trợ lý chỉ lưu bản nháp nguyên văn, trả lời **chưa gửi lên nhóm**. Sau đó mở **Gửi lên nhóm** ở menu Web (không cần chọn dự án) → **Sửa & xem trước**. Nếu tên nhóm trùng hoặc chưa rõ, bạn chọn lại nhóm trong danh sách. Danh sách chỉ có nhóm đã bật tiếp nhận + trả lời, project active và còn quyền chia sẻ; cần cấu hình trước ở Nhóm Zalo & trả lời.

Kiểm tra tài khoản trợ lý, tên/mã nhóm, dự án và nội dung chính xác; sửa nếu cần. Tick đồng ý chia sẻ cho mọi thành viên nhóm rồi **Xác nhận & xếp gửi một lần**. Sửa nội dung hoặc đích sẽ bỏ xác nhận cũ và cần xem/duyệt lại. Có thể soạn bản Web trực tiếp bằng **Lưu nháp & xem bản gửi**. Lưu nháp hoặc xác nhận tri thức không tự gửi tin.

Theo dõi trạng thái trong cùng màn: bản nháp, chờ gửi, đang gửi, Zalo đã nhận, chưa rõ, hủy hoặc hết hạn. Chờ gửi có thể hủy; tin đã gửi không thu hồi bằng nút Hủy. Kết quả chưa rõ cần kiểm tra trên Zalo trước khi tạo bản mới; hệ thống không tự gửi lại. Trạng thái Zalo đã nhận không xác nhận mọi thành viên đã nhận/đọc. Bộ gửi lỗi/chưa có heartbeat mới thì chưa xếp gửi; bản nháp vẫn giữ để kiểm tra.

Bản xem trước có hiệu lực15phút, nháp cần duyệt trong24giờ, bản đã duyệt chỉ chờ tối đa2phút và cùng nhóm cách nhau ít nhất15giây. Chưa đặt lịch gửi nhóm tương lai. Thu hồi/đổi nhóm, quyền DM, dự án hoặc hết hạn sẽ chặn pending. Bản từ DM theo thời hạn lưu tin gốc và dự án; bản Web theo dự án. Đây là thông báo nguyên văn một lần; chưa có tự chọn tài liệu riêng để công bố, gửi file, nhắn riêng nhân viên hoặc hỏi người khác rồi báo chủ.

Nâng cấp bằng build → migration runner chỉ thêm0016 → recreate assistant, giữ phiên/volumes. `publications_enabled` mặc địnhfalse ở plugin tổng quát, true ở dedicated profile. Không cần thay connector image: dùng scoped GROUP route hiện có cùng auth, allowlist và durable dedupe.
### Hỏi một người trong nhóm và xem kết quả riêng (migration0017)

Mở **Hỏi & theo dõi** ở menu CNB. Nếu công tắc chung đang tắt, bấm **Bật bộ theo dõi**; chờ trạng thái hoạt động cập nhật. Chọn nhóm đã bật tiếp nhận + trả lời còn thời hạn; chọn người từ danh sách UID đã xác minh cùng tài khoản Zalo trong **Con người**. Dấu “đã gặp trong nhóm” chỉ là lần nhận tin trước đó, không xác nhận thành viên hiện tại. Màn lấy tối đa200danh tính phù hợp.

Nhập câu hỏi và thời gian chờ15phút/1giờ/4giờ/1ngày, tính từ khi tạo. Bấm **Tạo nháp & kiểm tra câu hỏi**. Xem kỹ tài khoản, mã nhóm, dự án, người/UID, hạn và nội dung. Cả nhóm sẽ đọc được câu hỏi. Tick xác nhận rồi bấm **Duyệt & gửi câu hỏi một lần**. Bản nháp không tự gửi và không sửa được người/mã/đích; hủy rồi tạo mới nếu cần đổi.

Người được hỏi trả lời bằng mã đầu tin, ví dụ `[Q:AB12CD34] Phần kiểm thử đã xong, còn chờ xác nhận.`. Chỉ đúng UID trong đúng nhóm và trong hạn mới được chọn. Mở **Đọc phản hồi có nguồn** để xem nguyên văn, UID và thời gian. Kết quả là phát biểu chưa kiểm chứng; không tự hoàn tất việc hoặc xác nhận tri thức. Kết quả hiện lưu trên Web, chưa tự báo Zalo riêng. Chức năng chưa hỏi tiếp, nhắc lại hoặc DM nhân viên.

**Dừng theo dõi** hủy câu hỏi còn chờ và ngừng chọn phản hồi; không thu hồi tin đã lên Zalo. Unknown cần kiểm tra nhóm, không tự gửi lại. Tối đa20trao đổi đang mở và2câu hỏi/người/24giờ. Nguồn/quyền/dự án thay đổi hoặc hết retention có thể làm kết quả không còn khả dụng. Cập nhật bằng migration runner trước khi recreate assistant; giữ volumes và phiên Zalo. Profile bật group_questions_enabled nhưng global cases_enabled vẫn do chủ thao tác trên Web, không tự bật khi nâng cấp.
### Nhận kết quả hỏi nhóm qua chat Zalo riêng (migration0018)

Khi tạo câu hỏi ở **Hỏi & theo dõi**, chọn **Nhận kết quả riêng qua → Chat Zalo riêng của bạn + lưu Web**. UID chủ được tải từ quyền chat riêng đã bật tại Thiết lập trợ lý, cùng tài khoản trợ lý với nhóm. Nếu chưa có UID phù hợp, mở Thiết lập trợ lý bật quyền rồi quay lại chọn nhóm hoặc bấm **Tải lại UID & quyền**. Chọn thời gian chờ ngắn hơn thời hạn quyền/lưu ít nhất15phút. Không cần API key mới.

Bản duyệt hiển thị rõ người được hỏi, nhóm nhận câu hỏi và nick chủ nhận kết quả riêng. Câu hỏi gửi sau khi duyệt; kết quả riêng gửi một lần sau phản hồi hợp lệ hoặc hết hạn câu hỏi đã được provider nhận. Báo trả lời trích tối đa600ký tự, có thời điểm và chỉ dẫn mở nguồn trên Web, vẫn là claim chưa xác minh. Trạng thái Zalo đã nhận lệnh gửi không chứng minh bạn đã đọc.

Nút **Tắt báo riêng Zalo · giữ theo dõi Web** chỉ tắt báo đang chờ của trao đổi đó. Quyền chat riêng đổi/thu hồi sẽ chặn các intent cũ; bật lại không hồi sinh intent. Hủy question cũng hủy báo đang chờ. Unknown không tự retry; qua15phút sau khi kết quả sẵn sàng không gửi bù. Việc tắt hoặc hủy trên Web không thu hồi tin đã đến Zalo. Mặc định vẫn chỉ Web, không tự bật grant hay gửi nhóm/nhân viên. Dùng migration runner rồi recreate assistant, giữ volumes/phiên như hướng dẫn cập nhật ở trên.

## Lịch báo cáo riêng — migration0019

Mở menu **Lịch báo cáo**, hoặc **Báo cáo → Đặt lịch báo cáo riêng và xem lịch sử**. Chọn1–4dự án đang hoạt động có retention, giờ/múi giờ, ngày hoặc tuần, loại kỳ và nơi nhận. Xem trước ba lần kế tiếp rồi **Lưu lịch tắt**. **Bật lịch** là thao tác riêng. Sửa lịch cũng lưu tắt; kiểm tra rồi bật lại. **Chạy thử · chỉ Web** tạo bản thật trong lịch sử, không gửi Zalo. Bản lịch không ghi đè bản thủ công; muốn dữ liệu hiện tại thì tạo bản thử mới. Mọi bản có thời hạn lưu và nguồn, trạng thái gửi thực tế.

Muốn nhận Zalo: trước tiên xác minh UID chủ và bật chat riêng tại Thiết lập trợ lý; sau đó chọn tài khoản/UID ở lịch. Quyền phải bao phủ lần chạy kế tiếp cộng15phút. Quiet hours theo múi giờ lịch, không chấp nhận giờ gửi nằm trong khung yên lặng. Không tự gửi nhóm hoặc người khác. Khi quyền/phạm vi đổi, xem lý do, sửa/xem trước/bật lại; không dùng grant mới để hồi tin cũ. Unknown cần kiểm tra chat, không bấm gửi lại mù.

Rollout theo runner compose chuẩn chỉ thêm0019_private_digests.sql, giữ namedvolumes/secrets/phiên; không chạy lại SQL cũ hoặc hạ schema. Featureflag digests_enabled mặc địnhfalse ở plugin; profileCNB bậtworker nhưng không có lịch enabled cho đến khi chủ tạo/bật. Heartbeat/error hiện trên màn lịch. Sau outage bỏ các kỳ cũ, xét một kỳ gần nhất trong15phút. Backup/restore/retention toàn bộ và research opt-in vẫn là gate riêng chưa hoàn tất.

## Hỏi tiếp từ phản hồi có nguồn — migration0020

Trong **Hỏi & theo dõi**, mở **Đọc phản hồi có nguồn** của câu hỏi đầu đã nhận phản hồi. Chọn **Soạn câu hỏi tiếp cho người này**. Nhóm, tài khoản và UID được giữ theo trao đổi trước; nhập câu hỏi mới rồi **Tạo nháp & kiểm tra câu hỏi**. Kiểm tra bản xem trước, tích xác nhận và **Duyệt & gửi câu hỏi một lần**. Người nhận trả lời bằng mã mới ở đầu tin. Danh sách giữ cả hai vòng và nguồn của từng phản hồi sau khi tải lại.

Mỗi trao đổi có tối đa hai vòng, chỉ một câu hỏi tiếp, kể cả khi đã hủy nháp. Mỗi vòng phải do chủ duyệt; trợ lý không tự ghép phản hồi trước hoặc tài liệu riêng vào câu hỏi công khai. Vòng sau giữ cùng người/nhóm, hạn chờ trong 48 giờ từ câu hỏi đầu và không vượt thời hạn lưu. Giới hạn chung vẫn là 20 trao đổi đang mở và hai câu hỏi/người trong 24 giờ. Nguồn, UID, quyền nhóm hoặc phiên bản trao đổi trước thay đổi sẽ chặn gửi và đọc kết quả liên quan.

Kết quả vòng sau mặc định chỉ lưu Web. Muốn nhận Zalo riêng phải chọn lại UID chủ có quyền phù hợp và đủ thời hạn; quyền nhận của vòng trước không tự áp dụng. Không có vòng ba, nhắn riêng nhân viên hoặc tự xác nhận hoàn tất việc. Nâng cấp bằng build → migration runner chỉ thêm `0020_reviewed_question_followup.sql` → recreate assistant, giữ volumes và phiên Zalo.

Khi thử trong Zalo, gõ `@` rồi **chọn đúng tài khoản trợ lý trong danh sách** trước khi nhập câu hỏi. Dán chuỗi chữ `@Tên trợ lý` không tạo mention thật; ở chế độ chỉ trả lời khi được nhắc, agent sẽ không phản hồi tin đó.

## Khi chat riêng chưa thấy phản hồi

Mở **Thiết lập trợ lý → Chat riêng Zalo với bạn → Kiểm tra chat riêng**. Bốn bước hiển thị dữ liệu thực: quyền đã bật và thời hạn, tài khoản trợ lý kết nối/tạm dừng/chưa đăng nhập, UID đã đồng bộ trong cả phạm vi nhận lẫn trả lời, và tin mới nhất được tiếp nhận/kết quả gửi trong lần cấp quyền hiện tại. Mỗi lần kiểm tra có thời điểm; màn không tự gửi tin hoặc bật quyền.

Chưa có nick thì mở Con người để chọn/xác minh từ danh bạ hoặc nhóm. Quyền đang tắt thì tích đồng ý và **Bật chat riêng & đồng bộ**. Kết nối lỗi thì mở Tài khoản Zalo để đăng nhập/kết nối lại. Quyền đã bật nhưng UID chưa đồng bộ thì bấm **Đồng bộ quyền đã lưu**; thao tác này giữ nguyên hạn và phiên bản quyền, tránh chặn các nhắc/báo riêng đang chờ chỉ vì gia hạn để thử lại. Khi đủ điều kiện, nhắn trực tiếp “Xin chào” từ đúng nick chủ tới nick trợ lý, không cần @ hay chọn dự án, rồi kiểm tra lại.

Ô đồng ý bỏ tick sau khi lưu vẫn giữ nguyên quyền đã lưu ở bước1. **Tắt chat riêng** là thao tác dừng quyền; ngay cả khi connector offline, server vẫn lưu tắt và chặn yêu cầu mới, phần chưa đồng bộ được hiển thị riêng. Kết quả Zalo đã nhận yêu cầu trả lời không xác nhận đã giao hoặc đọc; unknown cần kiểm tra hội thoại trước khi gửi lại. Chẩn đoán chỉ có metadata, không hiển thị nội dung tin, API key hoặc phiên đăng nhập; tin hết retention/đã xóa và lần cấp quyền cũ không xuất hiện thành tin thử mới.

## Nhờ hỏi một người từ chat Zalo riêng

Sau khi xác minh nick chủ và bật quyền chat riêng, bạn có thể nhắn:

`Hỏi [tên hồ sơ người] trong nhóm [tên nhóm]: [câu hỏi nguyên văn]`

Mặc định kết quả lưu Web. Muốn báo vào chính chat riêng đang dùng, nhắn:

`Hỏi [tên hồ sơ người] trong nhóm [tên nhóm] rồi báo tôi: [câu hỏi nguyên văn]`

Trợ lý chỉ soạn nháp, không gửi ngay. Mở **Hỏi & theo dõi**, bật bộ theo dõi nếu đang tắt, kiểm tra đúng UID/tài khoản/nhóm/nội dung và nơi nhận kết quả, rồi tích xác nhận và duyệt gửi. Nháp từ DM có nhãn nguồn chat riêng, hạn chờ mặc định1giờ từ lúc tạo; nháp giữ theo thời hạn lưu tin gốc. Người được hỏi phản hồi bằng mã ở đầu tin như hướng dẫn đã có. Kết quả vẫn là claim có nguồn, không tự hoàn tất việc.

Tên người lấy từ hồ sơ Con người đã liên kết UID, nhóm phải thuộc cùng tài khoản Zalo với chat riêng và đã cho phép tiếp nhận+trả lời. Trùng tên hoặc nhiều UID thì trợ lý hỏi lại; bạn chọn đúng người trên Web hoặc dùng `UID [mã đã xác minh]` thay tên. UID phải khớp nguyên vẹn, không tự đổi hoa/thường. Không tự đoán từ tên hiển thị. Thiếu nhóm/câu hỏi, phủ định, ví dụ, câu hỏi cách dùng hoặc hẹn gửi tương lai không tạo nháp. Đây là lệnh rõ từ tin hiện tại; chưa xử lý đối thoại nhiều lượt để tự bổ sung người/nhóm còn thiếu.

Chọn “rồi báo tôi” cần quyền chat riêng bao phủ hạn chờ cộng15phút và retention đủ hạn. Nếu chưa đủ, không tạo một phần hoặc tự đổi sang Web; mở Web chọn cách nhận phù hợp. Đổi/thu hồi quyền, tắt server DM, xóa tin gốc hoặc hết hạn sẽ chặn gửi/đọc nội dung phụ thuộc. Không tự bật grant/cases hoặc gửi DM nhân viên. Dùng build migrate rồi recreate assistant, không cần migration mới sau0020; giữ volumes và phiên Zalo.
## Đọc bằng chứng và xử lý trong Cần duyệt

Mở CNB Assistant → chọn dự án → **Cần duyệt**. Chọn loại mục và trạng thái, rồi mở một mục ở danh sách. Panel bên phải hiển thị đúng yêu cầu/tri thức/công việc hoặc lời báo, kèm nguồn và thời điểm. Với tài liệu, **Đọc đoạn trong tài liệu gốc** mở đúng dòng. Preview bằng chứng tối đa4.000ký tự; đây không phải xác nhận đã đọc toàn bộ tài liệu.

Nhập **Lý do cho mục đang xem** trước khi quyết định. Yêu cầu đi qua đánh giá rồi chấp nhận nội bộ hoặc từ chối/tạm hoãn. Tri thức có thể xác nhận/từ chối; xác nhận không cấp quyền chia sẻ nhóm. Công việc báo xong chỉ thành hoàn thành sau khi chủ xác nhận; xem lịch sử để kiểm lời báo. Tin báo xong chưa gắn với công việc không có nút tự hoàn thành task; chủ kiểm ở Công việc hoặc bỏ qua mục với lý do.

Dùng **Đã xử lý** và **Đã bỏ qua** để xem lại kết quả, nguồn còn hiệu lực và lý do. Mỗi trang50mục; bộ lọc loại giúp tránh phải xem mọi mục cùng lúc. Nguồn mất quyền/hết thời hạn/xóa/sai dự án không hiện nội dung. Các thao tác này không gửi Zalo hoặc tạo cam kết thương mại. Tài liệu tải lên vẫn tra được trong chat riêng ngay, không cần duyệt từng dòng.

## Hôm nay: từ lời giao việc đến đọc và duyệt đúng việc

Khi việc đã được lưu từ Web hoặc lệnh Zalo hợp lệ, mở Hôm nay. Thanh scope giữ dự án đã chọn hoặc Tất cả sau reload; số liệu chỉ dùng dự án active trong phạm vi này và việc chưa hoàn tất, kể cả tạm hoãn. Dòng Báo xong được ưu tiên nhưng vẫn chờ chủ xác nhận.

Bấm một dòng việc để mở đúng task trên màn Công việc, kể cả task ở trang sau; có nút Xem tất cả công việc để quay lại danh sách/tạo việc. Bấm thẻ tổng Công việc/Cần duyệt khi ở Tất cả sẽ mở danh sách chọn dự án ngay trong luồng và giữ màn đích. Hôm nay không tạo dự án hoặc gửi lời giao việc tự động. Mỗi trang50việc, xem tiếp bằng Trang việc sau; hạn hiển thị cả giờ và múi giờ dự án.

Nếu tải lỗi, số/dòng Day cũ bị ẩn và có Thử tải lại Hôm nay. Nếu chưa tải được danh sách dự án, dùng Làm mới workspace; lỗi không được diễn giải thành chưa có dự án. Nhắc cá nhân tiếp tục ở Lịch & nhắc hẹn, không bắt tạo dự án. MD01–MD08 trong E2E_CASES đã kiểm bằng fixture riêng, không phải nghiệm thu live Zalo owner DM.
### Nghiên cứu Web công khai (migration0022)

Mở Nghiên cứu Web → chọn dự án → nhập câu công khai hoặc URLHTTPS → kiểm và tick xác nhận → tìm/đọc → chọn trang → Lưu làm tài liệu riêng độc lập. Nguồn có URL/ngày truy cập và nhãn chưa kiểm chứng; dùng ngay trong AIChat mà không duyệt từng dòng. Nút Thảo luận chỉ soạn nháp, không tự gọi Model. Không cần thêmAPIkey cho DuckDuckGo. Owner DM có thể tạo nháp; chủ kiểm tra và xác nhận câu tìm trên Web trước khi truy cập mạng (migration0023).

Mỗi lượt5kết quả/3lần đọc,20lượt/24giờ. NguồnPDF/login/JavaScript có thể không đọc được; lỗi không tựretry. Query gửi nguyên văn sau consent, không ghép hồ sơ/dữliệu riêng; chỉHTTPS công khai, chặninternalIP/credential/unsafeRedirect. Pluginflag mặcđịnhfalse, profileCNB bật tính năng nhưng mỗi lượt vẫn cần chủ xác nhận.

Xóa lịch sử nghiên cứu giữ các tài liệu độc lập đã chủ động lưu. Muốn xóa nguồn: Tài liệu → Xóa tài liệu, đọc tên/ảnh hưởng rồi xác nhận. Source-delete dùng revision, xóa tri thức/công việc/cam kết dẫn trực tiếp và vô hiệu nội dung chat/báo cáo phụ thuộc; không khôi phục từ bản nghiên cứu hoặc tựfetchlại. Không thể thu hồi nội dung đã gửi trước đó. Migration dùng runner chuẩn, không chạy lạiSQLcũ; khôngrestart connector để rollout UI/backend này.

## Nghiên cứu từ chat riêng Zalo của chủ

Điều kiện: nick chủ đã được xác minh UID và chủ đã bật Chat riêng Zalo với bạn trong Thiết lập trợ lý. Nhắn “Tìm hiểu: so sánh Kanban và Scrum”, “Nghiên cứu về [chủ đề]”, “Tìm trên web: [câu tìm]” hoặc “Đọc liên kết: [URL HTTPS công khai]”. Agent lưu một nháp riêng, trả đúng tên dự án cần chọn trên Web; chưa truy cập Web hoặc gửi câu tìm ra ngoài. Không nhận lệnh từ nhóm/staff/DM chưa cấp quyền.

Mở Nghiên cứu Web → chọn dự án được nêu trong lời xác nhận (thường là Cá nhân · chủ workspace) → mở dòng Nháp từ chat Zalo riêng. Kiểm tra và chỉnh Nội dung công khai của nháp, chọn cách tra cứu, rồi tick xác nhận và bấm Xác nhận nội dung công khai & tra cứu. Sửa câu tìm hoặc đổi cách tra cứu làm bỏ tick. Chỉ nguyên câu/URL chủ xác nhận được gửi; không thêm hồ sơ, lịch sử hoặc tên dự án. Lệnh có bước gửi tin/hẹn tương lai sẽ hỏi rõ thay vì tự thực hiện.

Lượt nghiên cứu này còn phụ thuộc tin DM gốc, quyền và thời hạn lưu; thu hồi/đổi quyền hoặc xóa nguồn làm lượt không còn khả dụng. Một trang Web chủ đã chủ động lưu thành tài liệu độc lập vẫn được giữ theo chính sách Tài liệu, không chứa câu tìm/tin DM gốc. Không tự gửi kết quả lên nhóm hoặc cho người khác. Trang cần JavaScript/login/PDF có thể không đọc được; lỗi tiêu thụ lượt đọc và không tự thử lại.
