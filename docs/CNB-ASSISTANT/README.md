# CNB Assistant — gói triển khai Codex

**Ngày lập:** 11/12/2026 · **Phiên bản:** 1.0 · **Mục tiêu:** trợ lý điều hành cá nhân của Lê Anh, PEMA là dự án thử nghiệm đầu tiên.

## Cách sử dụng
1. Clone repo `https://github.com/o00oleanho00o/cnbphongkham`, fetch nhánh `chore/db-baseline`. Không chạy trực tiếp trên nhánh sản xuất. Nếu repo cần quyền truy cập, đăng nhập GitHub bằng cơ chế sẵn có của máy.
2. Giải nén package vào thư mục `docs/CNB-ASSISTANT/` trong working copy (hoặc một thư mục bên cạnh và cung cấp đường dẫn cho Codex). Không đưa tài liệu khách hàng thật hoặc secrets vào thư mục này.
3. Mở Codex tại root của repo, chọn mức reasoning cao nhất mà môi trường hỗ trợ, rồi copy toàn bộ `MASTER_PROMPT.md` vào phiên chính. Chỉ cần prompt này nếu các file đi kèm nằm trong đường dẫn đã nêu.
4. Codex phải ghi nhận SHA gốc, tạo/tiếp tục nhánh `feat/cnb-assistant`, đọc toàn bộ spec, kiểm tra thực tế repo rồi triển khai từng lát cắt. Không cần chạy từng prompt riêng bằng tay nếu phiên chính có khả năng điều phối.
5. Khi phiên gián đoạn: mở lại Codex tại repo và dùng `RESUME_PROMPT.md`. Nếu chưa có quyền thiết lập scheduler hoặc subagent, chạy tuần tự và dùng checkpoint; không giả lập khả năng đã chạy nền.
6. Sau khi Codex báo release candidate, đọc `TEST_REPORT.md`, `HANDOFF.md` và thực hiện UAT tài khoản Zalo thử nghiệm trước khi đưa vào nhóm PEMA thật. Các tài liệu họp PEMA chỉ nhập qua Web sau khi cấp quyền, không commit vào Git.

## Danh mục
| File | Nội dung |
|---|---|
| MASTER_PROMPT.md | Chỉ thị tổng điều phối, đủ để bắt đầu |
| PRODUCT_SPEC.md | Nghiệp vụ, hành vi đã thống nhất, giới hạn |
| ARCHITECTURE.md | Tái sử dụng repo, ranh giới và luồng xử lý |
| DATA_MODEL.md | Entity, khóa, trạng thái, giao dịch và API |
| SECOND_BRAIN.md | Nạp tri thức, bộ nhớ, Dreaming, sửa sai |
| SECURITY_SPEC.md | Quyền, cô lập, Zalo, threat model |
| UI_UX_SPEC.md | Dashboard desktop, luồng thao tác |
| IMPLEMENTATION_PLAN.md | Release, section, phụ thuộc, checkpoint |
| TEST_PLAN.md | Nghiệm thu tự động và live UAT |
| OPERATIONS.md | Triển khai, vận hành, backup, scheduler |
| PROGRESS.md / HANDOFF.md | Mẫu trạng thái ban đầu; Codex phải cập nhật |
| RESUME_PROMPT.md | Khôi phục phiên |

## Các quyết định quan trọng
- Thư ký cá nhân, một owner; không cấp quyền điều hành cho nhân viên CNB hoặc PEMA. Khách được hỏi tri thức đã duyệt tại nhóm phù hợp.
- Một tài khoản Zalo AI riêng; nhiều workspace/project/group; không thu hội thoại không được phép.
- Giữ Harness của Thăng, Second Brain là lớp chức năng, không tích hợp DeepSeek Harness hoặc graph database mới.
- Ưu tiên độ tin cậy, nguồn gốc, xác thực danh tính, phân quyền truy xuất và gửi. Giao diện phải có dữ liệu thật.
- Chủ động tạo task đánh giá từ yêu cầu khách; không tự cam kết. Nhân viên báo xong thì chờ owner xác nhận. Chỉ gửi tài liệu đúng bản đã duyệt.

## Giới hạn của package
Package dựa trên những quyết định đã thống nhất và đối chiếu source nhánh trước đó, chưa build/test repo. Các đường dẫn, thư mục mới, lịch mặc định là đề xuất cần audit và điều chỉnh có ghi ADR. Khả năng Zalo lấy lịch sử, danh sách thành viên, file, giao nhận và reconnect chưa được xác nhận live; connector cá nhân dùng thư viện không chính thức, có rủi ro tài khoản và điều khoản dịch vụ. Không tự động mời AI vào nhóm hoặc chạy trên dữ liệu thật. Nghiên cứu bên ngoài và sinh artifact nâng cao là tùy chọn, mặc định tắt khi thiếu công cụ/quyền; không chặn MVP. Không có scheduler Codex nào được cài đặt bởi package này.
