# CNB Assistant — kiểm thử hành trình sử dụng

Viewport mục tiêu: 1920×1080. Các test tự động/API dùng dữ liệu tổng hợp và DB disposable. Live được user cho phép chỉ đọc/gửi nhóm **AgentTest**, không nhóm khác. Không commit ID, nội dung hay screenshot thật. PASS cần UI/API + state thực; build không phải E2E.

| Case | Hành trình | Điều kiện đạt | Baseline / hiện trạng |
|---|---|---|---|
| UX01 | Mở workspace với một project, reload và đổi tab | Có scope rõ, nhớ lựa chọn hợp lệ, không ghi nhầm project | Synthetic PASS: scope auto chọn/nhớ sau reload |
| UX02 | Dự án → tạo/sửa retention/đổi project/archive | CRUD persisted, project archived không nhận tin; create không đặt ở My Day | Synthetic create PASS; edit/archive pending |
| UX03 | My Day → việc cần xử lý → mở đúng project/task | Counts thật, quá hạn/chờ xác nhận, không tạo project lạc chỗ | API counts PASS; browser navigation/empty state checked, task handoff pending |
| UX04 | Tài khoản Zalo → trạng thái phiên → danh sách nhóm | Không nhập ID thủ công; discovery chỉ metadata; giữ phiên qua restart | PASS slice trước |
| UX05 | Tìm AgentTest → project → listen/reply → lưu | Lưu & sync một lần, revoke fail closed, không nhóm khác | Synthetic PASS; live policy chưa chạy |
| UX06 | Danh bạ/người đã nhắn → chọn UID → liên kết person | Hiện tên + account namespace + UID, owner checkbox gate, không tự grant | Synthetic danh bạ/roster + UID consent/owner singleton PASS; live roster pending |
| UX07 | Hội thoại nhóm → tin mới → người gửi → định danh | Read scope đúng, attribution đổi sau link, không giả lịch sử cũ | FAIL baseline UI |
| UX08 | Nhập TXT/dán → preview → chọn dòng → đề xuất fact → xác nhận | Quote nguyên văn đúng nguồn/dòng; knowledge persisted | Synthetic source→select line→confirmed fact→duplicate PASS |
| UX09 | Tri thức → search/filter → lịch sử/sửa | Owner correction wins, source/history reachable | PARTIAL baseline |
| UX10 | Chat → hỏi kiến thức → theo dõi tool/source | Dùng fact confirmed đúng project, lỗi model rõ | PARTIAL baseline |
| UX11 | Chat → follow-up → reload → chat mới → chọn lịch sử | History persisted, không lẫn owner/project, không mất chat sau reload | API history/dedupe/redaction PASS; browser failed-turn/history/scope PASS, live model pending |
| UX12 | Person → task có người thực hiện → báo xong → owner xác nhận | Tên người hiện rõ, reported_done khác completed; timeline persisted | API PASS; UI cần E2E |
| UX13 | Source promise → commitment → review/history | Không tạo cam kết mới/outbound; bằng chứng và lý do | API PASS; UI pending |
| UX14 | Request → Action Inbox → quyết định | Không tự gửi giao việc/cam kết; revision/conflict | API PASS; UI pending |
| UX15 | Task/fact thay đổi → báo cáo invalidated → regenerate | Không đọc snapshot cũ; scope và version đúng | Synthetic PASS slice trước |
| UX16 | AgentTest live → gửi/nhận test → UI hội thoại | Provider ack riêng với delivered/read, ingress real không giả fixture | Chưa chạy |
| UX17 | Scope/security failures | Customer/unauth/cross-project/expired/revoked/duplicate denied | API suites PASS; bổ sung flows mới |
| UX18 | Toàn bộ navigation, lỗi/empty/loading tại 1920×1080 | Không dead end/overflow; nhãn Việt, bước tiếp theo rõ | Đang audit |

Ghi kết quả/chính xác lệnh/counts/giới hạn tại TEST_REPORT. Bảng này là checklist, không phải tất cả case đã pass.

## UX19 — Owner chung toàn workspace

PASS API + browser1920×1080: một hồ sơ chủ, profile persisted và giống nhau qua hai project; màn settings/people ẩn scope project; UID cần xác nhận, các nick owner khóa về cùng person, concurrent khác person trả409. Giữ hồ sơ sau revoke. Tài liệu mô tả giới hạn DM/persona nhóm rõ. Không tự xác minh UID từ tên.

## UX20 — Hai transcript dài không cần duyệt từng dòng

PASS API + browser1920×1080: private source ready ngay sau upload, Vietnamese lexical search→đoạn nguyên văn→đúng locator, chat tool/citation persisted và source handoff. Browser batch3/correction/history + import/reload pass. Main2 nguồn backfill5/64 chunks và Web/model thật đã trả lời từ cả hai; không tự tạo confirmed facts hoặc public grant. Bulk stale/cross-scope rollback trong integration tests. Markdown unsafe HTML/images/links excluded. Không gọi toàn bộ case engine/scheduler/owner DM complete.

## Owner group commands
API 89-test suite PASS; live AgentTest23:24–23:25 đã thấy thông báo synthetic và lưu lịch12/12/2026 09:00 với xác nhận chưa có nhắc tự động. Dedupe/restart/revoke/quoted-command guards kiểm tra bằng synthetic integration. Không gọi owner DM/scheduler complete.

## Owner private DM
API:103full/13focused/5strict PASS. Browser1920×1080: UID tải tự động→explicit consent→bật7ngày/lưu14ngày→reload vẫn đúng→tắt;5viewport no overflow. Synthetic signed callback→background worker→1task→1USER delivery qua connector route; duplicate callback giữ1task/1send. Revoke/expiry/source-delete/history/unknown/concurrent worker covered. Live DM còn chờ owner bật quyền và UAT; scheduler/DM-to-group chưa complete.

## UX21 — Nhắc hẹn riêng

Synthetic PASS: không chọn project→tạo Web reminder→reload/filter→My Day→đúng lịch→hủy; chọn Zalo account đã được cấp quyền + Tokyo timezone→tạo/hủy; real worker đến giờ Web→Đã xem→reload giữ dấu đã xem và My Day cất mục đó. Lỗi datetime-local mất ngày khi blur đã sửa bằng Ngày/Giờ riêng và retest. API covered grant/expiry/revoke, stale revisions, worker failure, unknown no retry, missed window, duplicate callbacks, two workers and no group/staff destination. Real timer qua restart tạo đúng1USER reminder và1ack trên fake provider; replay không tăng số gửi. Browser5viewports không overflow;390sidebar navigation vẫn là hạn chế shell. Đây chưa phải live Zalo reminder UAT.

## UX22 — AgentTest giới thiệu và phạm vi trả lời

Live12/12/2026 00:44: gửi lại đúng câu @trợ lý “bạn là ai” và quan sát câu giới thiệu tại phía người nhận. Mốc fallback22:25 là trước hotfix; đã thấy câu giới thiệu đúng cả22:38 và00:44. Không cấp thêm quyền, không gửi ngoài AgentTest. Nội dung fallback mới hướng dẫn AI Chat/chat riêng hoặc cập nhật nội dung chia sẻ cho nhóm; không tự mở private retrieval vào group. Full suite123/123PASS73.532s sau đổi copy. Không commit transcript/UID/screenshot thật.

## UX23 — Tình hình, so sánh và phạm vi lịch sử

API kiểm tra toàn bộ số việc vượt giới hạn đọc chi tiết, các trạng thái báo xong/quá hạn/thiếu hạn, cùng thời điểm ảnh chụp, chủ khác/customer/namespace/archived/duplicate IDs và HTTP auth. Web tool trống ID dùng đúng dự án server; explicit ID khác bị chặn. Owner DM chọn hai dự án→công cụ brief→prepared reply→worker mới→gửi một USER reply; replay không tạo lượt gửi mới. Archive lúc inference hoặc sau prepare chặn kết quả; lịch sử archived/legacy không đưa lại vào model. Nguồn task/cam kết được trích dẫn và xóa nguồn chặn prepared answer.

Browser fixture 1920×1080: Reports khi scope chung→chọn2 dự án→đúng tổng việc3/1 và tài liệu1/0; giới hạn4; mở đúng việc, nguồn và chat theo dự án. Báo cáo v1→task báo xong→inbox chờ duyệt, tổng chưa xong vẫn1→report invalidated→tạo lại v2. Bảng4project không document overflow qua5viewports; Menu390 mở được và chuyển sang Nhắc hẹn rồi đóng. Không suy diễn toàn bộ mobile đã nghiệm thu. Slow manifest4giây hiển thị loading thay vì thông báo plugin tắt; console errors empty.

Signed callback→real DB/worker→OpenAI-compatible SSE fake provider3calls→dedicated USER route→fake sender1message; Alpha3/Beta1 đúng dữ liệu. Sau đổi Beta thành báo xong, lượt mới phản ánh1reported_done; scope_checked=true và2project refs persisted. Replay giữ nguyên3calls/1send sau restart fixture. Đây là fake model/Zalo integration, không live comparison UAT. Giới hạn còn mở: ảnh chụp cũ hiển thị ID/trạng thái kỹ thuật, chưa lọc hoạt động theo tuần hoặc gửi report artifact qua DM.
# UX24 — Báo cáo theo kỳ, receipt và thời hạn lưu

PostgreSQL disposable: kỳ ngày/tuần ISO/tháng với timezone, leap year và DST; cắt [start,end), không nhận kỳ tương lai; nhãn legacy chỉ là snapshot. Đếm toàn bộ và giới hạn phần hiển thị100tasks/50commitments/50changes. Phân biệt báo xong và chủ xác nhận, hoạt động trong kỳ và backlog hiện tại. Cache5phút, refresh/version, HTTPauth và scope riêng, không nhận actor/origin từ body/model.

Chat rõ yêu cầu và flag bật mới có tool tạo báo cáo; ví dụ/trích dẫn/phủ định/giải thích không có. “Việc chưa hoàn thành/không có hạn” vẫn được báo cáo. Web dùng dự án đã chọn; explicitprojectkhác bị chặn. Artifact thật→receipt→lịch sử/reload→mở đúng phiên bản. Follow-up giữ dependencies; report invalidated không đưa vào model, stale receipt yêu cầu bản mới. Save lỗi không để turn running. DM prepare→worker mới→1USERreceipt, replay không tăng gửi; refresh/revoke/expiry chặn bản chưa gửi.

Báo cáo DM xóa cùng tin gốc; tạo/refresh Web giữ bản độc lập, DM sau đó không gắn lại retention. DM mới có thể retarget cache của bản vốn từ DM; xóa tin cũ không xóa bản mới. Xóa canonical input redacts câu trả lời dẫn xuất và giữ kết quả vận chuyển provider_sent/unknown.

Browser1920×1080: chat tạo weekly report→reload→receipt→reader; chọn tuần trước thấy0việc mới nhưng3việc hiện còn tồn; báo xong1task→receipt cũ bị chặn→tạo lại có1reported_done/0completed, backlog3. Mở reader đặtfocus/cuộn đúng nội dung. Nhãn kỳ invalidated vẫn đọc được. Nămviewport khôngdocumentoverflow trong lượt đo đầu; screenshot390reader xác nhận metrics xếp dọc, không cần cuộn ngang. ProtocolE2E: callback ký→DB/worker→fakeOpenAI SSE3calls→dedicated USERroute→fakeprovider1delivery; replay giữ nguyên. External model/Zalo được giả lập, không liveDMUAT. Cấu hình connector fixture ban đầu thiếu registry gây401/outbox, đã provision/sync đúng thay vì bỏ auth.

## UX25 — Từ chat riêng tới thông báo nhóm có chủ duyệt

API/DB disposable: chỉ UID chủ đang có DM grant mới tạo draft từ nguyên văn tin hiện tại. Callback lặp không thêm draft/ack. Preview cố định account/groupID/project/text, digest/revision/TTL; không có all-member consent hoặc heartbeat worker mới thì chưa xếp gửi. Edit/revoke/expiry/archived project/wrong DM destination/cross-owner/HTTPauth/extra fields bị chặn. Approve lặp không gửi lần hai. Intent sending commit trước provider; hai worker không trùng, timeout hoặc restart ở sending thành unknown và không tự retry. Retention xóa payload nhưng giữ provider_sent. Group replies và publication cùng guard15giây.

Browser fixture1920×1080: DMdraft xuất hiện đúng nhóm→Sửa & xem trước→đích/nội dung rõ; nút gửi disabled khi chưatick. Tick→sửa→reviewmới cần consentmới; reload giữ nội dung. Xác nhận→queued→provider_sent; Webdraft preview/hủy không gửi. Nămviewport1920×1080,1440×900,1280×720,1024×768,390×844 khôngdocumentoverflow; reader390 xếp đích dọc, consoleerrors[].

Actual signed callback→real PostgreSQL/background worker→dedicated scoped GROUProute→fakeprovider: mỗiDM tạo1USERack, sauWebapproval gửi1GROUPmessage đúngg1 và nội dung đãduyệt. Caseđầu chủsửa nội dung, casecuối giữnguyên; tổng2USER+2GROUP, replay không tăng. Finalfixture schema bổsung riêng triggerprojectpolicy cuối, không chạy lạiSQL/checksum; freshfullsuite kiểmtracảmigrationcuối từđầu. Đây là protocolUATgiảlập; không gửiZalothật hoặc cấpgrantthật trongheartbeat. Chưa có scheduledgroupsend, tựchọntàiliệuriêngđểpháthành, gửi file, DMstaff hoặc boundedinterviewcase.

## Bounded question cases — migration0017

| Case | Thao tác và kết quả bắt buộc | Bằng chứng tự động |
|---|---|---|
| Q01 | Global switch tắt → không tạo/duyệt/gửi câu hỏi; bật bằng Web rõ ràng mới hoạt động | group_question_global_switch… |
| Q02 | Chọn nhóm → tải UID cùng account → nháp → kiểm tra người/nhóm/text → tick → gửi1lần | review_send_reply_restart… + browser1920×1080 |
| Q03 | Đúng UID bắt đầu bằng mã → kết quả riêng có event/time; báo xong vẫn là claim | review_send_reply_restart… |
| Q04 | Sai UID/echo/mã ở giữa câu/mã không nội dung/timestamp cũ/sai nhóm → không nhận | sender_origin_marker_and_time… / late_or_other_group… |
| Q05 | Replay/concurrent create/restart → một business request, một publication, không generic Proactive | create_is_idempotent… / review_send_reply_restart… |
| Q06 | Hủy giữa validation và provider call → không gửi; hủy sau gửi chỉ dừng theo dõi | cancel_during_delivery_validation… / expiry_and_cancel… |
| Q07 | UID thu hồi/sai account/quyền nhóm đổi/xóa source/retention ngắn lại → chặn gửi hoặc ẩn kết quả | wrong_account_and_revoked_identity… / source_deletion… / policy_change_and_retention… |
| Q08 | Provider timeout → unknown, không retry/capture; engine stopped không tự mở lại | unknown_delivery… / stopped_engine… |
| Q09 | Restart sau hạn: nhận tin đã đến đúng hạn, loại tin đến muộn | restart_after_deadline… / late_or_other_group… |
| Q10 | CHAT-only/không auth/khác owner/extra owner field → không đọc hoặc sửa; câu hỏi không được sửa qua publication API | draft_is_immutable_and_http_is_owner_only |

Các tên rút gọn trỏ đến `tests/group_question_cases.py`, chạy qua Integration trong `test_integration.py`. PostgreSQL và CaseEngine là thật trên DB disposable; provider Zalo trong test là fake. Browserfixture đã thử bước bật→chọn UID→nháp→reload→duyệt→signed observed reply→đọc nguồn→hủy nháp khác; chưa coi đây là live Zalo UAT. Các gate ngoài bảng vẫn giữ nguyên trạng thái trước.

## Case báo kết quả riêng — migration0018

| Case | Kết quả bắt buộc | Tự động |
|---|---|---|
| N01 | Mặc định Web không tạo outbox/gửi DM; chọn Zalo cần verified owner, cùng account, đủ grant và retention | default_web… / opt_in_requires… / disabled_dm_feature… |
| N02 | Group approved send → reply → báo riêng1USER đúng UID; lưu nguồn/Web, không tự hoàn tất việc | durable_sending… / uses_scoped_user_endpoint… |
| N03 | Timeout chỉ báo cho câu hỏi provider đã nhận; nháp hết hạn không báo đã hỏi | timeout_reports_only… / unapproved_question_expiry… |
| N04 | Grant đổi trước duyệt → chặn; chủ tắt báo riêng rõ ràng mới tiếp tục Web | grant_change_before_group_approval… |
| N05 | Grant revoke/renew, group revoke, source delete/change giữa stage/send hoặc globaloff → chặn | revoked_grant… / renewed_grant… / group_revoked… / source_deleted… / source_change… / engine_off… |
| N06 | Tắt báo riêng giữ theo dõi Web; hủy question hủy private intent | cancel_private_report… / cancel_question… |
| N07 | Worker restart/timeout/2workers/replay không lặp tin; sending bền trước provider | interrupted_delivery… / timeout_from_provider… / concurrent_workers… / durable_sending… |
| N08 | Qua15phút không gửi bù; retention redacts route/source refs; owner khác/customer không đọc/hủy | late_delivery_window… / other_owner… |

Tên rút gọn nằm trong `tests/question_result_cases.py`. Connector/model bên ngoài vẫn được fake trong tự động; DB, CaseEngine và dịch vụ nghiệp vụ là thật. Live owner report cần chủ bật grant và UAT riêng, không tự cấp quyền từ testcase.

## D01–D10 — Báo cáo riêng định kỳ, migration0019

- D01: preview3lần/zone/day-week/DST, lưu tắt, bật/tắt/sửa và revision conflict.
- D02: bản thử chỉWeb dù lịchZalo; tối đa4preview/giờ, 3lịchactive, create/replay dedupe.
- D03: canonical report cho1–4dự án, kỳtrước/hiện tại, tách backlog/hoạt động; occurrence giữ bản riêng, không ghi đè thủ công.
- D04: realtimer sau restart gửi1USER đúngUID, khôngGROUP; restart/replay không tăng gửi.
- D05: haiworker guard, preparedsending durable, crash/timeout thànhunknown không retry.
- D06: outage nhiều kỳ ghi gap/missed và chỉ xét latestslot trong15phút; qua giờ/quiet chặn gửi.
- D07: revokegrant, đổi lịch/globaloff sau stage, xóa nguồn, sourceage, archiveproject chặn byte gửi.
- D08: readrun/sharedreportbyID/verifyrefs không bypass source/retention; expiry prune bỏ body/pointers và giữ delivery outcome.
- D09: unauth/CHATonly/ownerkhác/namespacekhác/extraactorfields bị chặn.
- D10: browser1920×1080 tạo/preview/lưu/bật/test/read/source/work/edit/reload/history, 4breakpoints phụ khôngoverflow.

Tự động: digest_calendar tests và20PostgreSQLcases trong digest_cases.py qua Integration. Ngoài Zalo/model dùng fake; kết quả browser/protocol và fullsuite thực tế ghi trong TEST_REPORT, không coi đây là nghiệm thu gửi Zalo thật.

## H01–H06 — Hội thoại khởi đầu trong nhóm

Trong nhóm đã bật trả lời, thử @trợlý: “Xin chào”, “bạn là ai vậy?”, “bạn tên là gì nhỉ?”, “bạn làm được gì?”, “bạn có thể giúp tôi như thế nào?”. Chào/giới thiệu/hướng dẫn chỉ dùng publicpersona và capabilityflags phía server; không cần thêm tri thức. Hướng dẫn chỉ rõ ghi lịch khác lời nhắc đúng giờ, chat riêng phải bật, gửi nhóm phải duyệt đúng đích/nội dung. Thông tin dự án và câu hỏi ghép vẫn đi đường trả lời được phép chia sẻ; không lấy privateprofile/history làm câu trả lời công khai.

Cases: H01dấu/mention/đuôilịch sự, H02greeting/help/identitytách nhau, H03businessquestionkhôngbịnuốt, H04privatefields vàprofileflaggiả khôngleak/authorize, H05queue→GROUProute/dedupe/no model/no task, H06revokesaupreparechặn provider. Tests:5pure trong test_public_help.py +3PostgresIntegrationcases, cùng regressions35group/cases. Browserprofilecopy/persistence1920×1080/390×844 và signedprotocolfakeprovider được ghi riêng trong TEST_REPORT; không gọi mock thành liveZalo.

## F01–F07 — Hỏi tiếp có duyệt, migration0020

| Case | Luồng và kết quả phải quan sát |
|---|---|
| F01 | Chủ hỏi A trong nhóm kiểm thử → A trả lời bằng mã câu hỏi → Web mở đúng UID, thời điểm và nguồn. Chọn Soạn câu hỏi tiếp; nhóm/UID bị khóa theo vòng đầu, kết quả mặc định Web. |
| F02 | Chủ viết “Còn thiếu tài liệu nào để hoàn tất?” → bản xem trước chỉ chứa câu hỏi mới → duyệt → một tin GROUP → A trả lời bằng mã mới → hiển thị hai vòng và hai nguồn riêng sau reload; không tự hoàn tất task. |
| F03 | Hai lần tạo cùng request key chỉ có một child; request key khác không tạo nhánh. Vòng hai không có nút hỏi tiếp; API từ chối vòng ba hoặc parent chưa answered. |
| F04 | Parent revision/source body đổi, xóa nguồn/parent, UID thu hồi hoặc group/project thay đổi trước gửi → không gọi provider; kết quả phụ thuộc không được đọc. |
| F05 | Hạn chờ vòng sau vượt 48 giờ từ root hoặc vượt retention parent → từ chối. Rút ngắn retention root cũng rút child/publication/private outbox; hết hạn không đọc lại dữ liệu. |
| F06 | Chọn Zalo riêng là thao tác mới, cần grant owner cùng account đủ hạn. Không có grant hoặc grant đổi → chặn; không thừa kế route/consent của vòng đầu. |
| F07 | Không auth, CHAT-only, owner khác, extra destination field → từ chối. Restart không mất liên kết hai vòng; chưa duyệt không gửi, replay không gửi lại. |

Tự động qua `tests/followup_cases.py` và Integration; browser 1920×1080/390×844 cùng signed fake connector kiểm tra hai vòng thật trên PostgreSQL/CaseEngine. Provider Zalo của luồng hỏi tiếp là giả lập; không gọi đây là live UAT.

Kiểm tra khởi đầu trên AgentTest thật ngày 12/12/2026: chuỗi `@Tên` dạng văn bản lúc 06:42 không nhận phản hồi; chọn tài khoản từ danh sách mention rồi hỏi “bạn là ai vậy?” lúc 06:44 nhận giới thiệu đúng, hiển thị phía người dùng. Không thay đổi quyền nhóm hoặc cấp DM grant khi kiểm tra.

## S01–S07 — Vì sao chat riêng chưa trả lời

| Case | Kết quả quan sát |
|---|---|
| S01 | Nick đã xác minh nhưng chưa cấp quyền: Web chỉ rõ Đang tắt, kết nối và UID sync tách riêng; không tự grant hoặc nhận lịch sử cũ. |
| S02 | Bật7ngày/lưu14ngày → checkbox bỏ tick nhưng quyền vẫn bật → reload giữ hạn. Đồng bộ quyền đã lưu giữ nguyên revision/hạn. |
| S03 | Một signed synthetic owner DM → worker thật → fake USER provider → Web hiện received_at và provider_sent; restart không mất trạng thái hoặc gửi trùng. |
| S04 | Pause tài khoản: quyền còn bật, kết nối hiện Tạm dừng và link khắc phục. Connector offline: kết nối/sync là Chưa kiểm tra được; không giả sẵn sàng hoặc logout Web. |
| S05 | Tắt quyền khi connector offline vẫn lưu tắt trên server, hiển thị chưa sync; không dùng lần cấp quyền cũ làm tin thử mới. |
| S06 | Metadata phân biệt pending/prepared/provider_sent/unknown/canceled/failed, không đưa body/câu trả lời/credential ra API. Hết retention hoặc body đã redacted không xuất hiện. |
| S07 | Unauthenticated/CHAT-only/customer bị từ chối; owner khác không có danh tính hoặc account discovery. Sai account/thiếu một trong hai allowlist/strict mode không báo đồng bộ đủ. |

Tự động: bảy PostgreSQL cases trong `owner_diagnostics_cases.py`. Browser sử dụng fixture riêng với bridge/provider giả, cùng API/DB/worker/connector thật; không phải nghiệm thu DM thật của chủ. Kiểm tra1920×1080 và bốn kích thước phụ, screenshot desktop/mobile, loading/error/persistence và không có lỗi console.

## U01–U09 — Nhờ hỏi người khác từ DM của chủ

| Case | Luồng và kết quả |
|---|---|
| U01 | “Hỏi [tên người] trong nhóm [tên nhóm]: [câu hỏi]” → một canonical question/publication nháp + ack DM cùng transaction. Chưa duyệt không GROUP, không private retrieval/model hoặc task từ câu hỏi nguyên văn. |
| U02 | Thêm “rồi báo tôi” trước dấu hai chấm → chọn chính UID chủ hiện tại, đủ grant/retention; Web preview tách người/nhóm hỏi và nơi báo riêng. Duyệt → GROUP → phản hồi đúng mã/UID → nguồn và một USER report. |
| U03 | Nhóm phải đúng account của DM và được duyệt; tên người trùng/nhiều UID hoặc UID chưa xác minh → hỏi lại. UID opaque khớp nguyên vẹn, sai hoa/thường không tự sửa; không fuzzy hoặc model chọn quyền. |
| U04 | Phủ định/ví dụ/trích dẫn/hẹn tương lai/thiếu nhóm hoặc dấu phân cách → không tạo nháp. “Tôi muốn hỏi về tài liệu” tiếp tục chat riêng bình thường. |
| U05 | Engine off vẫn giữ nháp từ DM, không bật cases; preview/approval/send bị chặn đến khi chủ bật trên Web. Feature off không tạo nháp. |
| U06 | Xóa DM gốc cascade publication/question/private report. Đổi/revoke grant hoặc tắt owner_dm server sau stage → không byte gửi; read/result phụ thuộc cũng bị chặn. |
| U07 | Grant hoặc retention quá ngắn → rollback cả question/publication, chỉ trả lời làm rõ, không âm thầm fallback Web. Retention mọi bản dẫn xuất không vượt tin DM. |
| U08 | Crash trước ack → rollback nháp; worker mới xử lý một lần. Callback replay cùng provider messageID không tăng question hoặc gửi. Hai tin mới là hai ý định riêng, vẫn chịu budget chung. |
| U09 | 1920×1080: DM → nháp khi cases off → bật rõ trên Web → review đúng UID/nhóm/private destination → duyệt → nguồn → reload. Mobile và bốn viewport không overflow; không có lỗi console. |

Tự động: bốn pure parser tests và chín PostgreSQL journeys trong `dm_question_cases.py`; snapshot cuối ghi trong TEST_REPORT. Protocol/browser dùng bridge/provider giả: đúng1GROUP +2USER (ack và báo nguồn),0modelcalls; restart/replay giữ nguyên. Không có live owner DM/grant/send trong đợt nghiệm thu này.

## V01–V08 — Nền nhận diện đề xuất lịch báo cáo từ hội thoại

Đây là parser thuần chưa nối vào worker, DB hoặc Web. Không dùng các kết quả này để chứng nhận lệnh Zalo đã tạo lịch.

| Case | Kết quả parser đã kiểm |
|---|---|
| V01 | “Mỗi ngày lúc08:00 báo tôi các việc chờ dự án [tên]”, “mỗi sáng8h”, “hằng ngày” → snapshot/giờ cụ thể/dự án chính xác, enabledfalse, không UID hoặc route. |
| V02 | “Mỗi tuần thứ Hai lúc9h30 gửi tôi báo cáo tuần trước dự án [A]; [B]” → cadence tuần, kỳ báo cáo trước, hai dự án; calendar canonical tính lần chạy UTC đúng. |
| V03 | Đủ7thứ, chữ hoặc số, gồm thứ5 viết liền và thứBảy không bị nhầm thành thứBa. |
| V04 | Kỳ báo cáo ngày/tuần/tháng hiện tại hoặc trước độc lập với cadence chạy; tình hình hiện tại dùngsnapshot. |
| V05 | Thiếu giờ/thứ/dự án, giờ24:00/08:60, buổi sáng18h, múi giờ sai, tên lạ/lặp hoặc tên không rõ → làm rõ, không proposal. |
| V06 | Phủ định/trích dẫn/ví dụ/hỏi cách dùng/đã yêu cầu/hẹn gửi nhóm hoặc nhắn người khác/bật ngay → không tạo proposal. |
| V07 | Giữ dấu tên dự án, chỉ casefold tên; trùng tên hoặc hơn4dự án bị từ chối. Không fuzzy hoặc dùng model chọnscope. |
| V08 | Báo cáo một lần, nhắc hẹn và hỏi dự án thông thường không bị nhận nhầm là lịch lặp; không sửa input, lệnh hơn2000ký tự làm rõ. |

Tám tests trong `test_digest_intents.py`, kết quả cuối8/8PASS0.009s. Cần PostgreSQL/worker/revocation/source/retention/restart/atomicack và browser1920×1080 trước khi wire và rollout. Chưa có migration0021 hoặc schedule/gửi mới trên main trong đơn vị này.

## C01–C05 — AI Chat và quyền tạo việc theo từng tin

- C01: Chọn dự án → AI Chat → nhập yêu cầu tạo việc → tick cho phép → nhấp Gửi hai lần. Khi chờ, composer/lịch sử/cuộc trò chuyện mới bị khóa, có trạng thái xử lý; kết quả chỉ một lượt chat và một công việc.
- C02: Sau C01, ô cho phép đã bỏ tick. Gửi tin thảo luận tiếp theo: model không nhận tool tạo task và không phát sinh việc mới.
- C03: Ép Model lỗi trong fixture: hiển thị lỗi, mở lại composer với nguyên nội dung đã nhập, quyền tạo việc vẫn tắt. Kiểm Công việc trước khi chủ quyết định gửi lại; không tự retry.
- C04: Tải lại Web → AI Chat → tự mở lịch sử vừa dùng của đúng dự án; các lượt thành công/lỗi vẫn có trạng thái thật. Đổi dự án không dùng lịch sử ngoài scope.
- C05: Kiểm layout ở1920×1080,1440×900,1280×720,1024×768,390×844, không tràn document. Loading hội thoại khóa gửi để không nhắn nhầm cuộc trò chuyện trước.

C01–C04 đã kiểm qua browser→HTTP→realbackend/Postgres với fakeModel riêng, khôngliveZalo:1task/2completed/1failed,4modelrequests,tasktoolflags[true,true,false,false]. C05 nămviewportkhôngoverflow. Scope/backendregressions theo suite310đãghi trongTEST_REPORT, khônggọilàrerunmớichosliceUI.

## I01–I08 — Cần duyệt có nội dung và nguồn

1. I01: Chọn dự án → Cần duyệt → Yêu cầu cần đánh giá. Đọc đúng tin, UID và thời điểm; nhập lý do, Bắt đầu đánh giá rồi Chấp nhận nội bộ. Không tự gửi tin hoặc tạo cam kết với khách.
2. I02: Tin “đã hoàn thành” không nêu đúng công việc → Phát biểu cần chủ kiểm tra. Không có nút tự xác nhận công việc; bỏ qua có lý do không đổi task.
3. I03: Tri thức cần xác nhận → Đọc đoạn trong tài liệu gốc mở đúng nguồn/dòng → quay lại và xác nhận với lý do. Fact và Inbox cùng cập nhật canonical; không cấp quyền chia sẻ nhóm.
4. I04: Công việc báo xong → đọc lịch sử và lý do báo → Chủ xác nhận công việc đã xong hoặc Yêu cầu làm tiếp. Revision cũ bị từ chối; reported_done vẫn khác completed.
5. I05: Lọc Chờ xử lý/Đã xử lý/Đã bỏ qua và loại mục. Mỗi trang50mục, page2 không lặp page1, đổi bộ lọc về trang1. Lịch sử đã xử lý chỉ đọc.
6. I06: Thiếu auth, CHAT-only, sai tenant/project/chủ, private DM tắt/hết quyền, nguồn hết retention: không đọc nội dung qua endpoint chi tiết. Orphan hiển thị nguồn không còn khả dụng và cho bỏ qua có lý do.
7. I07: Source preview có giới hạn4.000ký tự và nhãn cắt đoạn; tài liệu có nút mở bản gốc. Không biến quote hoặc tên người gửi thành quyền. Lý do rỗng bị chặn, kết quả chỉ hiện thành công khi server xác nhận.
8. I08: Keyboard Enter mở mục và chuyển focus tới tiêu đề nội dung. Kiểm1920×1080/1440×900/1280×720/1024×768/390×844, không tràn document; xử lý xong tải lại vẫn giữ trạng thái thật.

Bằng chứng:8focusedPostgreSQLtests và full318/318 đã ghi TEST_REPORT; browser fixture dùng realbackend/DB, không liveZalo hoặc Model thật. Main chỉ rollout sau build và teardown fixture. Muốn tra tài liệu dài trong chat riêng không cần tạo/duyệt mọi dòng tri thức.

## Hôm nay và mở đúng công việc — 12/12/2026

Fixture riêng cnb-day-ui-check có backend/PostgreSQL thật, không connector/Model thật. Hai dự án active Alpha52việc (1reported_done,1deferred) và Beta2việc; một dự án archived có1việc bị loại khỏi tổng. Không gửi tin hoặc cấp quyền thật.

| Case | Luồng và kết quả thực tế |
|---|---|
| MD01 | Tất cả→54việc/2dự án; Alpha→52việc/1inbox; Beta→2việc/0inbox. Không tính dự án archived; tính deferred chưa hoàn tất. PASS |
| MD02 | Bấm số Công việc/Cần duyệt khi scope Tất cả→danh sách dự án active→chọn Alpha→giữ đúng màn đích. PASS |
| MD03 | Alpha52việc→trang1 có50, trang2 có2→chọn task051→mở đúng1task; Xem tất cả công việc trả bộ lọc thường. PASS |
| MD04 | Chọn Beta→reload giữ Beta; chọn Tất cả→reload giữ Tất cả, kể cả lúc fixture chỉ còn1dự án active. PASS |
| MD05 | Đổi nhanh Alpha→Beta→chỉ còn2dòng Beta; về Hôm nay hoặc đổi scope trở lại trang1. PASS; không dùng giả lập trì hoãn mạng |
| MD06 | Fixture REVOKE SELECT cnb_task→tải Day503→ẩn số/dòng cũ, có lỗi + retry; GRANT khôi phục→retry trả đúng2việc Beta. PASS |
| MD07 | Fixture REVOKE SELECT cnb_project→reload workspace503→không hiện thông báo giả chưa có dự án; khôi phục rồi Làm mới workspace→đúng Beta2việc. PASS |
| MD08 | Keyboard Enter trên task051 trang2→đúng1task; năm viewport1920×1080/1440×900/1280×720/1024×768/390×844 ở Day/chooser không overflow; ảnh desktop/mobile đã xem. PASS |

API PostgreSQL3focused PASS3.765s: counts đúng scope/archived/deferred, canonical owner/auth, phân trang50+2 không trùng, invalidpage422, projectngoài scope404, exacttaskfilter không đọc chéo project. Full321/321PASS376.741s. Bộ kiểm console trước fault injection rỗng;503 là lỗi cố ý tạo để kiểm recovery, sau rebuild/reload không có consoleerrors. Chưa kiểm toàn bộ accessibility, forced out-of-order network hoặc live DM thật qua slice này.
## Nghiên cứu Web công khai — WR01–WR09

1. WR01: Chưa tick xác nhận, nút tra cứu disabled. Sửa query/mode hoặc gửi lượt mới bỏ tick; chỉ query hiện tại đi ra ngoài. Thiếu xác nhận/giả tenant/CHAT-only/sai chủ bị chặn trước network.
2. WR02: Tìm câu công khai → tối đa5kết quả, chọn đọc HTTPS → nguồn cuối, ngày truy cập, nhãn chưa kiểm chứng và cắt ở12.000ký tự; không thực thi chỉ dẫn từ trang.
3. WR03: Lưu một trang hai lần → cùng sourceID, pagebody bị xóa. Mở tài liệu đến đúng URL/ngày; tìm đoạn và ownerchat dùng canonicalsource/citation, không modelWebtool.
4. WR04: Thảo luận từ tài liệu đã lưu → nháp AIChat có tên tài liệu; chưa tự gọi Model hoặc gửiZalo. Backendchat ScriptedModel đã kiểm citations và redact sau source-delete.
5. WR05: Reload/recreateassistant → history/results/source giữ; cùngrequestkey không network lần2. Lượt đang chạy trước crash quá1phút thànhfailed, không retry; mộtnetworkrequest/chủ.
6. WR06: Xóa lịch sử có confirm → xóa pagepreview nhưng giữ sourceđã chủ động lưu. Tài liệu → Xóa tài liệu: cancel giữ nguyên; confirm dùngrevision thật, gỡ preview/searchhits và sourcekhông tự khôi phục. Cảnh báo nêu cả tri thức/công việc/cam kết dẫn trực tiếp. Xóa source làm privatechat citation bịredact.
7. WR07: Local/private/linkcócredential/redirectdowngrade/privateDNS bị chặn; TLS/DNSpin, khôngcookie/auth quaredirect. Boundsbytes/deadline/redirect và3pageattempt kểcảlỗi;20lượt/ngày khôngreset khi xóahistory.
8. WR08: Tắtfeature/đổi project/revoke giữa fetch chặnbody; TTL hoặc giảmretention xóabảnđọctạm, cleanup vẫn chạy khi featureoff. Chỉ chủ/cùngtenant-agent-project; khôngpublish nguồn ra nhóm.
9. WR09: Browser1920×1080/1440×900/1280×720/1024×768/390×844 khôngoverflow; loading/failure/historyreload/focusheading/xóa cófeedback. Khôngconnector hoặcAPIkey thật trongfixture; chỉ querycôngkhai raWeb.
## Owner DM tạo nháp nghiên cứu — DR01–DR10

1. DR01: UID chủ/đúng account/quyền DM còn hạn → lệnh nghiên cứu tạo1canonical draft +1ack riêng trong transaction, không Model/network/nhóm. Replay và assistant restart giữ1nháp/1ack.
2. DR02: Nháp chỉ được đọc trong đúng workspace/project và bởi chủ canonical. CHAT-only/thiếu auth/sai chủ/giả body bị chặn; confirm_public=false không network. Nguyên câu tìm được chủ chỉnh trên Web mới đi ra ngoài.
3. DR03: Tick rồi sửa query/mode → bỏ tick, nút confirm disabled. Nháp có nguồn và hạn lưu; không gắn query vào deep link. Xác nhận đồng thời/replay chỉ một network query; payload khác sau confirm trả409.
4. DR04: Draft tạo lâu trước đó không bị ghi interrupted khi vừa confirm: started_at tách created_at. Crash trước ack rollback toàn bộ; restart pending không tự chạy draft.
5. DR05: Revoke/featureoff/hash tin gốc đổi chặn list/detail/confirm/read/save và direct API. Revoke trong fetch làm bỏ results, không giữ nội dung đã thu hồi hoặc tự retry.
6. DR06: Giảm retention/TTL/xóa tin nguồn cascade nghiên cứu/page; partialorigin bị DBconstraint từ chối. Đọc nguồn và output không vượt thời hạn tin gốc.
7. DR07: Budget20lượt/24giờ được kiểm tại confirm; draft không phải consent hoặc started search. Draft backlog và pageattempt có giới hạn; nhắc/lịch/việc/gửi/hỏi nhóm không bị parser chiếm luồng.
8. DR08: Kết quả ngoài chưa kiểm chứng; đọc/lưu nguồn có URL/ngày, body không chép query/DM riêng. Explicit independent source vẫn còn sau revoke/xóa lịch sử; không tự công bố fact hoặc hoàn tất task.
9. DR09: Real Web query trả kết quả; trang empty có lỗi rõ và tiêu thụ1attempt, không retry; chọn nguồn khác đọc/lưu/mở đúng bằng chứng. Browser1920×1080 và4viewport nhỏ hơn không overflow, keyboard/focus và consent có phản hồi thật.
10. DR10: Signed callback→worker→fake USER ack→Web consent→public fetch→source→assistant recreate/replay→revoke. Phân biệt fakeconnector/0Model với live Zalo; không gửi thật khi chạy fixtures.

Bằng chứng slice: focused12tests PostgreSQL27.528s; full359/359431.075s (gồm9parser tests từ nền trước); browser/protocol fixture và mạng công khai thật đã ghi TEST_REPORT. Không đồng nghĩa đã nghiệm thu nick Zalo thật hoặc toàn sản phẩm hoàn chỉnh.

## Lịch sử chat và nguồn — CP01–CP11, migration0024

| Case | Thao tác và kết quả cần có | Bằng chứng |
|---|---|---|
| CP01 | Chat hỏi tài liệu → hỏi tiếp không gọi tool mới → cả2lượt giữ citation và revision project sau restart. Bấm nguồn mở đúng bản gốc/dòng. | PostgreSQL + browser fixture |
| CP02 | Đổi hash source → list ẩn tên câu hỏi, detail xóa payload/refs; retry request_id cũ trả409 trước Model. | PostgreSQL |
| CP03 | Source quá retention → search/read không trả text; lượt tool không đưa nội dung hết hạn vào Model. | PostgreSQL |
| CP04 | Lịch sử có source hết hạn → không tái dùng question/answer ở Model; hỏi mới được, không có citation cũ. | PostgreSQL + browser fixture |
| CP05 | Revision project đổi hoặc lượt chat quá retention → lượt cũ redacted, không giữ raw text/refs. | PostgreSQL |
| CP06 | Project archived hoặc thiếu retention → list/create/detail/ask bị chặn. | PostgreSQL |
| CP07 | Actor mang role owner nhưng khác canonical subject → bị403 trước list/create/model; không lấy tên để xác thực. | PostgreSQL |
| CP08 | Source hash đổi đúng lúc save follow-up → save thất bại, turn failed/answer rỗng; không lưu câu trả lời kế thừa. | PostgreSQL |
| CP09 | Legacy turn chưa có project_refs → vẫn gắn project gốc; citation hết hạn vẫn bịẩn. | PostgreSQL |
| CP10 | Workspace directory có10dự án → tối đa8kết quả; query tìm tên cụ thể; mọi tên trả cho Model có dependency revision. | PostgreSQL, owner registry |
| CP11 | Save giữ project lock; transaction khác xóa nguồn khác cùng project → contention thật qua pg_blocking_pids; cả2hoàn tất không deadlock, deletion cuối xóa raw text/citations/report_refs/project_refs và title. | PostgreSQL concurrency |

Browser dùng port8092, account/project/source giả, backend/PostgreSQL/worker thật và Model giả riêng; không connector hoặc APIkey thật. Đã kiểm reload và recreateassistant vẫn2lượt/2citation; source expiry làm2lượt ẩn, tiếp tục hỏi được1lượt sạch. Model requests có sourcecontent theo thứ tự false/true/true/false. Năm viewport1920×1080/1440×900/1280×720/1024×768/390×844 không overflow, consoleerrorrỗng; đã xem ảnh desktop/mobile. Chưa kiểm Web chat toàn workspace hoặc live owner DM bằng slice này.
