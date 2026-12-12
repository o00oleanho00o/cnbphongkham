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

## ADR-006 — Duyệt nhóm và trả lời có giới hạn

Owner phản hồi luồng nhập mã nhóm + sync khó hiểu. Thêm menu Nhóm Zalo & trả lời: discovery metadata chủ động, 50 nhóm/trang, bridge chỉ trả ID/tên, không xuất roster/history; chọn project/mode và Save+sync trong một bước. Backend ghi quyền trước sync, sync failure báo rõ saved/unsynced; backend tiếp tục fail closed. Mapping không được tự chuyển project.

Không mở generic dispatcher cho customer. Migration 0007 cho phép group respond chỉ cùng listen + owner-published note + expiry. Note là bản nội dung owner chủ động duyệt cho cả nhóm hiện tại và thành viên tương lai, độc lập với private sources; không suy diễn quyền từ fact confirmed. Để chưa phát sinh free-form claim/commitment, model chỉ chọn index dòng, phần gửi là đúng các dòng đã duyệt hoặc câu chưa có thông tin. Không private retrieval, tool, session history, DM response hoặc file sharing ở slice này.

Inbound @ đã qua connector policy được lưu trước ACK rồi enqueue idempotent theo event; observed-only không tạo reply. Worker host opt-in rechecks revision/project/retention/expiry sau inference. Conversation/project lock serializes revoke với immediate send; mỗi nhóm tối đa 1 lần/15 giây, reply quá 3 phút bị hủy. Route connector scoped-reply nằm sau CNB admin JWT, không có generic Web BFF send route. Connector kiểm tra allowlist một lần nữa, seal/dedupe outcome trước provider call, một phần tối đa 1000 ký tự, không background send queue/retry; crash/timeout là unknown, không tự gửi lại. Trạng thái provider_sent dựa trên channel send trả thành công, không suy diễn delivered/read. Generic connector send/HMAC và legacy flow không đổi. Reply audit chỉ giữ ID/trạng thái, không log raw message hoặc note.


## ADR-007 — Một chủ duy nhất cho toàn workspace (11/12/2026)

User xác nhận owner chỉ cấu hình một lần, không theo từng project. `cnb_workspace_owner` có khóa `(tenant_id, agent)` và liên kết một person; các identity owner theo provider/account/UID cùng trỏ tới person đó. Xác minh dùng khóa transaction theo workspace, nên hai yêu cầu đồng thời không tạo hai chủ. Thu hồi UID không xóa hồ sơ chủ. Migration từ dữ liệu cũ dừng rõ ràng nếu có các person owner mâu thuẫn; không tự chọn một người. Chuyển chủ sang người khác cần quy trình riêng, hiện chưa có UI chuyển chủ.

Hồ sơ riêng và persona chung lưu một bản trong `cnb_assistant_profile`, không nhận project_id từ body. Web owner khác không đọc/ghi được hồ sơ đã thuộc một principal. Public projection không chứa thông tin chủ hay hướng dẫn riêng. Thiết lập trợ lý và Con người là màn workspace, ẩn bộ chọn project; project chỉ định phạm vi tài liệu/công việc, nhóm chỉ định phạm vi tiếp nhận/chia sẻ. Xác minh nick cần thao tác xác nhận UID trực tiếp; tên hiển thị hoặc model không cấp quyền.


## ADR-008 — Bản gốc riêng tư không cần biến từng dòng thành fact

Owner tải tài liệu vào project là cho phép trợ lý riêng đọc nguồn đó trong project. Raw reference được index bằng các đoạn có dòng/hash, giữ nhãn chưa kiểm chứng; đây không phải xác nhận facts hoặc publication grant. Chỉ owner-private registry có search/read nguồn, group reply tiếp tục không được đọc private index. Typed memory là lớp chắt lọc tùy chọn: owner xác nhận/sửa ý quan trọng; batch chỉ xử lý các proposed IDs+revision đã chọn, tối đa50, atomic. Không đánh dấu toàn bộ transcript là factual hay suy ra quyền từ người nói. Mô hình chỉ thấy đoạn phù hợp, phải phân biệt đề xuất/claim/decision và không nói đã đọc hết nếu chỉ tra cứu một phần. Xóa nguồn invalidates citations/history trước khi trả câu trả lời. Index là bản dẫn xuất có thể rebuild, source body vẫn canonical.

## ADR-010 — Lệnh công khai của chủ trong nhóm

Verified owner command lấy provider/account/UID và canonical workspace owner; không dựa vào display name. Hai pha: ghi task và prepared reply cùng transaction, commit trước provider call; kiểm tra lại policy/owner trước gửi. Thông báo chỉ trong conversation nhận lệnh, từ đúng nội dung công khai của owner. Không đọc private memory/profile/history. Lên lịch lưu task với ngày/giờ/timezone rõ, không hứa gửi nhắc tự động khi scheduler chưa có. Cooldown defer giữ intent, unknown send không retry mù. Câu mô tả/ví dụ/phủ định không thực thi; mơ hồ hỏi lại. Đây là bổ sung cho public-note selection, không mở generic dispatcher.

## ADR-011 — Chat Zalo riêng của chủ toàn workspace

UID được xác minh không tự cấp quyền thu/đáp DM. Owner Web phải consent riêng, chọn thời hạn quyền/lưu tin; policy gắn đúng namespace và principal canonical. Không dùng group projection cho private chat hoặc public-note approval để cấp private access. OwnerChat có tùy chọn workspace chỉ worker riêng gọi, registry read/search/list-project đóng; không generic legacy tools hay arbitrary outbound. Một worker guard toàn workspace; task+prepared answer durable trước provider; connector route riêng USER-only có digest/idempotency. Recheck quyền và source hash khi gửi, unknown không blind retry. History kế thừa citations để xóa nguồn cũng chặn follow-up đã chuẩn bị. Expiry tắt capture/re-sync, backend vẫn deny nếu connector offline. Retention xóa canonical DM events và derived replies/tasks gắn event, thông báo rõ trên UI. Đây là giới hạn hiện hành cần cân nhắc ở phase retention/backup, không áp cho task Web độc lập. Không mở gửi từ DM sang nhóm khi chưa có audience-approved publication workflow.

## ADR-012 — Nhắc hẹn riêng, một lần, lưu bền

Tái sử dụng async jobs và PostgreSQL hiện có; không thêm broker hoặc framework. Mỗi nhắc có request hash, occurrence/delivery ID cố định, prepared payload được commit trước gửi và row lock chống worker trùng. Chỉ tạo theo yêu cầu rõ của chủ trên Web hoặc UID đã xác minh. Web cá nhân không bắt chọn project; Zalo chỉ gửi đúng USER route có consent còn hiệu lực qua thời điểm nhắc. Kiểm tra lại owner/grant revision/project lúc gửi; unknown không tự retry. Grace15phút rồi expired, tránh gửi hàng loạt nhắc cũ sau downtime. Runtime heartbeat/error được hiển thị và lỗi worker chặn nhận lời nhắc mới.

Ghi lịch task không tự đặt nhắc. Web readiness, provider acceptance và owner đánh dấu đã xem là ba trạng thái khác nhau; acknowledge không đổi unknown thành sent. Hủy dùng revision và chỉ áp dụng nhắc chưa gửi. DM retention xóa nhắc gắn event; không tạo lịch ngoài thời hạn lưu. Không có recurring digest, hẹn gửi nhóm/nhân viên hoặc browser push ở slice này. Codex heartbeat tiếp tục là cơ chế phát triển riêng.

## ADR-013 — Tình hình và so sánh dự án riêng tư

Một truy vấn PostgreSQL tạo ảnh chụp cùng thời điểm cho 1–4 dự án được chủ chọn. Đếm toàn bộ trạng thái đã lưu, không dùng giới hạn 20 việc của công cụ đọc chi tiết làm tổng số. Báo xong vẫn chưa xác nhận hoàn thành; thiếu hạn và thiếu dữ liệu được thể hiện riêng. Không suy ra phần trăm tiến độ, deadline toàn dự án, hoạt động tuần hoặc độ phủ lịch sử từ số việc/tin cuối. API và công cụ model chỉ đọc, không gửi báo cáo ra nhóm hoặc tạo tác vụ.

Web chat để server chọn dự án đang mở khi không truyền ID; không bắt chủ tìm mã dự án. Chat Zalo riêng chọn ID qua danh sách dự án được phép rồi đối chiếu; group registry không được cấp công cụ này. Báo cáo Web có thể mở phần so sánh dù scope chung chưa chọn dự án, rồi chuyển đúng project khi mở việc, nguồn hoặc chat. Nhãn kỳ báo cáo cũ chỉ đặt tên bản chụp; chưa phải bộ lọc hoạt động tuần/tháng.

Migration0014 ghi metadata project/revision và scope_checked cho DM. Kiểm tra lại trước chuẩn bị/gửi và khi tái dùng lịch sử; archive, đổi revision hoặc revision mâu thuẫn chặn kết quả cũ. Legacy prepared/history thiếu provenance được giữ nhưng không tái gửi/tái đưa vào model. Nguồn của task/cam kết cũng vào citations, để xóa nguồn chặn hoặc redacts câu trả lời dựa trên công việc. Không thêm framework hay quyền outbound. Profile, nguồn và UID thật giữ ngoài Git.
# Calendar reports and private receipts — 12/12/2026

Báo cáo là bản lưu riêng của dữ liệu canonical, không phải một nhãn kỳ gắn lên backlog. Dùng ZoneInfo và khoảng [start,end), tuần ISO thứ Hai–Chủ nhật, cắt quan sát tại lúc tạo; hoạt động trong kỳ tách khỏi việc còn mở hiện tại. Không suy ra tiến độ phần trăm, hoàn tất hoặc lịch sử Zalo đầy đủ. Hiển thị giới hạn nhưng số đếm tính toàn bộ dữ liệu trong scope.

Tool tạo báo cáo chỉ được cấp khi featureflag bật và tin hiện tại yêu cầu rõ; giải thích/ví dụ/trích dẫn/phủ định không cấp. Tool nhận dự án/kỳ, không nhận actor/origin hoặc đích gửi; origin_event_id do private worker truyền và xác minh bằng grant/UID thật phía server. Web dùng dự án server đã chọn; workspace DM phải tìm/chọn dự án rõ. Kết quả phải có receipt/revision; thiếu receipt không được xác nhận đã tạo. Web/DM lưu và thừa hưởng report_refs, kiểm tra phiên bản/phạm vi trước dùng history và trước lưu/gửi.

Bản tạo từ DM đi theo FK/retention tin gốc; Web tạo/refresh có thể giữ độc lập. Cache không được làm bản Web phụ thuộc DM. Xóa đầu vào canonical xóa nội dung artifact và redacts câu trả lời dẫn xuất, kể cả follow-up; giữ nguyên provider_sent/unknown trong lịch sử vận chuyển, chỉ hủy pending. Quyền nhóm hiện hữu không được mở rộng bởi báo cáo riêng. Không thêm framework, không bật DM thật thay chủ.
## Owner-reviewed one-off group publication — 12/12/2026

Một tin riêng của chủ chỉ tạo nháp từ nội dung nguyên văn của yêu cầu hiện tại; không dùng private retrieval, persona, lịch sử hoặc model để viết lời công bố. Đích được gợi ý theo tên duy nhất trong nhóm đã cấu hình của cùng tài khoản; tên trùng/không rõ cần chọn trên Web. Không suy ra UID hoặc đích từ lời model.

Web lưu nháp, xem trước đúng tài khoản/nhóm/mã nhóm/dự án/nội dung và xác nhận chia sẻ cho mọi thành viên hiện tại/tương lai. Duyệt một lần qua digest + revision + TTL15phút, queue chỉ có hiệu lực2phút; không sửa note hoặc cấp thêm quyền trả lời. Chỉ nhóm đang listen/respond, có share expiry, active project và retention mới đủ điều kiện. Model không có tool gửi, tự duyệt hoặc tự đổi quyền. Web cũng có thể soạn nháp không cần dự án đang chọn.

Ghi intent trạng thái sending trước gọi connector; worker có advisory lock, kiểm tra lại grant/private origin/project/group/revision/retention trước mỗi bước gửi. Sau gián đoạn, sending thành unknown; không tự retry hoặc giả thành canceled/sent. Tái dùng scoped GROUP endpoint có durable delivery digest; không thêm sender tổng quát hay framework. Cùng group reply áp dụng cooldown15giây. Bản từ DM theo retention tin gốc và project; Web copy theo project. Xóa/thu hồi không thu hồi tin đã đến Zalo; hết retention xóa nội dung, giữ delivery outcome. Dùng nguyên tắc transactional outbox từ [AWS Prescriptive Guidance](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html), đã đọc HTTP200 trong lượt này; dữ liệu riêng không đưa vào query.

## ADR-014 — Báo cáo riêng định kỳ, chủ tự bật

Tái dùng jobs và PostgreSQL hiện có. Mỗi lịch chọn 1–4 dự án, ngày/tuần và múi giờ IANA; tối đa3lịch active/20lịch đã lưu. Mặc định tắt và chỉWeb; lưu chỉnh sửa về trạng thái tắt, chủ bật riêng sau preview ba lần kế tiếp. Báo cáo dùng kỳ hiện tại/trước theo múi giờ từng dự án, backlog tách hoạt động. DST gap bỏ lần không tồn tại, fold chỉ lần đầu. Không mặc định tạo lịch mẫu hoặc bật quyền DM.

Mỗi occurrence có khóa schedule revision+UTCslot, namespace scheduled riêng để không ghi đè báo cáo thủ công hay ngày khác. Preview thật chỉWeb/tối đa4lần mỗi giờ. Generation tối đa3attempt; worker guard toàn workspace. Sau outage chỉ latestslot trong15phút, lưu missed/gap thay vì gửi bù hàng loạt. Tắt/sửa hủy pending, không hồi occurrence cũ. Sending commit trước network; restart/timeout thànhunknown và không retry. Chỉ verified UID chủ với DM grant đúng revision, không group/staff route. Recheck lịch, dự án, grant, nguồn/hash, retention và quiet hours trước send. Report đọc qua URL riêng hay API dùng lại references đều kiểm source age; không bypass retention qua màn Báo cáo.

Lưu report artifact canonical và pointer trong outbox, không sao chép body. Xóa nguồn invalidates report; giảm retention rút ngắn artifact/run retention; provider_sent/unknown là trạng thái vận chuyển, không biến thành đã đọc hoặc đã xác nhận công việc. Codex heartbeat phát triển vẫn tách khỏi lịch sản phẩm.

## Public onboarding trong nhóm —12/12/2026

Chào hỏi/giới thiệu/hỏi cách dùng được nhận dạng có giới hạn trước chọn dòng tri thức, rồi dựng câu trả lời xác định từ publicpersona và capabilityflagsserver. Không dùng model/privateprofile/history, không đọc ngoài scope hoặc tạo task từ câu hướng dẫn. Lời chào thuần không nuốt câu nghiệp vụ; đuôi lịch sự/diacritics/@mention được chuẩn hóa để tránh trải nghiệm “phải có tri thức được duyệt” cho câu hỏi trợlýlàai. Đây là hướng dẫn chức năng đã có, không tự bật quyền hoặc hứa thành công.

Mọi nhánh vẫn đi durableingress/groupallowlist/revision/expiry/flood/dedupe và scopedGROUPsender hiện hữu. Các đoạn hướng dẫn tách ghi lịch với nhắc đúng giờ, chat riêng cần bật, thông báo/câu hỏi ra nhóm cần xem vàduyệt. Theo [OWASP LLM Prompt Injection Prevention Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html), đãfetchHTTP200 từURLcôngkhai, ranhgiới thực thi/ủyquyền giữ trênserver; không trao quyền qua văn bản hay model. Không gửi dữ liệu riêng trong truyvấn nghiêncứu và không thêmframework.

## Lệnh soạn câu hỏi từ owner DM — 12/12/2026

Câu lệnh có người, nhóm và nội dung rõ chỉ lưu canonical GroupQuestions/Publications trong transaction của reply DM, dùng savepoint để lỗi grant/retention không để lại một phần. Không thêm intent store, scheduler hoặc tool LLM gửi ngoài. Publication giữ FK tới DM gốc và access revision; retention question/publication/report bị chặn bởi nguồn. Đổi grant hoặc tắt feature DM cũng chặn origin-derived outbound/read; source deletion cascade. Nháp được lưu khi case engine off, nhưng không tự bật và mọi preview/duyệt/gửi vẫn cần runtime.

Tên nhóm chỉ resolve trong account của private conversation, người từ hồ sơ/UID do chủ xác minh; trùng hoặc thiếu quay về chọn trên Web. UID opaque giữ nguyên case. Chỉ nguyên câu hỏi hiện tại sau dấu phân cách được công bố khi chủ duyệt; không lấy profile/history/tài liệu riêng để viết câu hỏi. Mặc định chờ1giờ, Web; “rồi báo tôi” trước dấu phân cách chọn chính UID chủ có grant đủ hạn, nơi nhận hiện trong preview. Chưa có đối thoại nhiều lượt tự điền scope, scheduled group question hoặc DM nhân viên. Tái dùng code paths review/routing/dedupe hiện hữu và giữ owner singleton.

Đã đọc [PostgreSQL SAVEPOINT](https://www.postgresql.org/docs/current/sql-savepoint.html), HTTP200 ngày12/12/2026: rollback một phần transaction dùng cho failed draft rồi vẫn lưu ack làm rõ. Không đưa dữ liệu riêng vào request tra cứu công khai, không đổi framework/runtime.

## Hợp đồng lệnh lịch báo cáo — 12/12/2026, nền parser

Tách cadence ngày/tuần, giờ chạy theo múi giờ cá nhân và kỳ số liệu snapshot/ngày/tuần/tháng; không suy ra kỳ báo cáo từ cadence. Chỉ nhận tên dự án hiện tại đầy đủ, tối đa4, phân cách bằng chấm phẩy; trùng/thiếu phải làm rõ. Không bỏ dấu tên dự án để chọn phạm vi. Parser chỉ trả proposal enabledfalse, không identity/route, không gọi model, không lưu hoặc gửi. Chưa wire runtime trong đơn vị này.

Hợp đồng tích hợp kế tiếp: chỉ ownerDM hiện hành được cấp quyền; canonical Digests lưu lịch tắt và ack cùng transaction/savepoint, chống callback replay bằng eventID. Nguồn tin DM, access revision và hạn lưu phải gắn với lịch do DM tạo; source deletion cascade lịch/run/report, revoke/featureoff/retention chặn đọc/generation/send kể cảWeb-only. Run/report không vượt TTL tin nguồn. Không tự biến cấu hình chat thành lịch bền độc lập khi xóa nguồn; nếu chủ muốn lịch độc lập lâu hơn thì chủ tạo lịch mới trên Web. Không có migration hoặc service thực thi mới cho hợp đồng này ở checkpoint parser.

Web phải hiển thị nguồn/hạn phụ thuộc, đích UID đã xác minh, kỳ, múi giờ và ba lần kế tiếp; chủ kiểm tra rồi bật riêng. Quiet hours/grant qua lần chạy+15phút do canonical config kiểm; không tự fallbackWeb hoặc bật quyền. Không tiếp nhận lệnh từgroup/customer, không thêm automation Codex thay scheduler sản phẩm. Tái dùng zoneinfo/calendar và worker hiện hữu; kiểm shared report reader để URL trực tiếp không vượt source policy. Đây là kế hoạch tích hợp cần tests trước rollout, không phải chức năng đã triển khai.

## Nghiên cứu công khai: luồng Web có xác nhận — 12/12/2026

Audit thấy runtime đã có web_search/web_fetch, DuckDuckGoHTML không APIkey, netguard pin DNS/TLS, chặn IP nội bộ, kiểm redirect, body không nén và deadline. Đã thử thật từ runtime ngày12/12: DuckDuckGo HTTP200 có kết quả; OWASP SSRF Prevention Cheat Sheet HTTP200 và đọc được hướng dẫn kiểm IP/DNS/redirect. Nguồn: https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html . Không gửi dữ liệu riêng trong tra cứu kỹ thuật này.

Slice Web tái dùng fetch/parser hiện hữu, giới hạn HTTPS443/khônguserinfo, kiểm mỗi redirect, bỏ cookie/auth; không thêm công cụ Web vào owner/customer/group model registry. Chủ gõ nguyên truy vấn công khai hoặc URL, xác nhận riêng mỗi lượt; server chỉ gửi đúng nguyên văn ra DuckDuckGo/URL, không thêm profile/history/projectname/tri thức riêng. Tìmkiếm trả tốiđa5kết quả; chủ chọn đọc tốiđa3trang/lượt. Mỗi trang tốiđa12.000ký tự và có nhãn cắt; kết quả ngoài là untrustedreference, không fact hoặc quyền công bố.

Canonical research session giữ query/mode/kết quả công khai/attemptstatus/budgets, owner/project/TTL và dedupe key; pagebody chỉ lưu vào cnb_source hiện hữu, index/citations/privatechat tái dùng. Xóa session/retention cascade source+derived; xóa source không tự fetch lại. Không background research, auto retry, outbound Zalo, summary tự chạy hay cache riêng shadowtruth. Synchronous network có deadline, status bền trước network và stale-running chuyểnfailed, không tự chạy lại. Featureflag plugin mặcđịnhfalse; dedicatedprofile cho phép Web sau mỗi consent. Bản này chưa nhận lệnh DM nghiên cứu; nối nháp có nguồn từ DM là slice tiếp theo, không coi là complete. Cần migration0022, tests auth/scope/idempotency/budget/SSRF/redirect/cookies/retention/delete và fixture/browser, rồi runnerchuẩn. Main đang0021/f7087ee1/image0b64d81a, chưa đổi quyền.

Làm rõ thao tác lưu nguồn: bản đọc trang ban đầu nằm trong researchpage có TTL và xóa theo lịch sử tra cứu. Nút riêng **Lưu làm tài liệu độc lập** là quyết định của chủ tạo cnb_source riêng (không đưa query vào body); sau lưu, pagebody bị xóa và chỉ còn sourceID. Xóa source không đọc lại hoặc phục hồi; xóa lịch sử tra cứu không xóa tài liệu độc lập mà chủ đã lưu, UI phải nói rõ và hướng tới Tài liệu để xóa. Đây là một bản nhập độc lập có chủ ý, tương tự tạo lại báo cáo độc lập trên Web, không phải shadowfact hoặc tự xác nhận. Điều này thay mô tả cascade source từ researchsession ở đoạn kế hoạch trước; chưa có dữ liệu hoặc migration main0022 khi quyết định được chốt. Rawquery/pagepreview vẫn TTL, privatechat dùng nguồn đã lưu qua registry hiện hữu. Cleanup research chạy trong intakejob hiện hữu, kể cả researchflag tắt; không có network trong cleanup. Không thêm backgroundresearch worker.
## Lệnh nghiên cứu từ owner DM — hợp đồng tích hợp kế tiếp

Nền parser `research_intents.py` chỉ nhận đề xuất nguyên văn: “Tìm hiểu: [chủ đề]”, “Nghiên cứu về [chủ đề]”, “Tìm trên web: [câu tìm]”, “Đọc liên kết: [URL HTTPS công khai]”. Giữ nguyên dấu, chữ hoa, dấu câu và Unicode của phần chủ đề; không ghép hồ sơ, tên dự án, lịch sử hay suy diễn từ Model. Đầu ra chỉ gồm mode/query/confirm_public=false hoặc câu làm rõ; không actor, UID, dự án hoặc quyền. Câu phủ định, ví dụ, trích dẫn, yêu cầu hẹn giờ hay bước gửi tin không trở thành đề xuất thực thi. Lệnh nhắc hẹn/lịch/việc/hỏi nhóm/gửi nhóm không bị parser này chiếm luồng. Parser chưa được import vào OwnerDM và chưa tạo chức năng Zalo mới.

Tích hợp kế tiếp dùng canonical cnb_research với trạng thái draft và provenance, không thêm kho nháp hay worker nghiên cứu độc lập. Chỉ owner DM đã được cấp quyền; project từ route của DM do server xác định, không lấy UID/project/permission từ text. Lưu nháp và ack DM cùng transaction/savepoint; eventID chống replay. Ack nêu rõ chưa truy cập Web và hướng dẫn chọn đúng dự án trong Nghiên cứu Web. Không Model hoặc network trong bước nhận lệnh. Không tự bật grant hoặc công tắc tính năng.

Nháp phải giữ FK tới tin gốc, access revision, hash nội dung và TTL tin nguồn. Kiểm lại nguồn/quyền/project ở list/detail/confirm/search/read/save; revoke, đổi tin, hết retention hoặc feature off chặn cả API trực tiếp. Xóa nguồn DM cascade lượt nghiên cứu liên quan. Nháp không được tính là searching hoặc tự chạy sau restart. Chỉ khi chủ xem nguyên câu tìm/URL trên Web và tick xác nhận mới chuyển trạng thái, commit intent trước network, áp dụng budgets/dedupe/SSRF như luồng Web hiện hành; chỉnh câu tìm phải bỏ tick. Không chứa query riêng trong URL/deep link, không tự dịch hoặc bổ sung ngữ cảnh.

Lưu trang làm tài liệu độc lập vẫn là quyết định riêng trên Web theo ADR hiện hành; nguồn công khai không chép tin/query DM vào body. Xóa lịch sử nghiên cứu không xóa tài liệu mà chủ đã chủ động nhập độc lập. Trước rollout cần real PostgreSQL tests cho transaction/replay/crash/revoke/source-delete/hash/TTL, source citation/read và browser 1920×1080 cùng các viewport đã dùng. Chưa tạo migration0023 hoặc sửa schema main trong đơn vị nền parser.
## Nghiên cứu từ DM: xác nhận hợp đồng triển khai

Migration0023 mở trạng thái draft trên cùng cnb_research, origin FK/revision/hash/TTL và flag phân loại reply; không shadowstore hoặc worker mới. Adapter origin dùng lại check_origin/OwnerAccess canonical từ digest, kiểm đúng project của private route. started_at là lúc chủ xác nhận, tách created_at để draft cũ không bị cleanup coi là network bị gián đoạn. Savepoint giữ nháp và lời xác nhận DM cùng transaction; draft không là sự cho phép gửi query. History không đưa lệnh nghiên cứu trở lại context Model. Web confirm commit trạng thái trước network, dùng cùng budget/lock/dedupe/network policy với research Web, không auto retry.

Danh sách/history bỏ nội dung từ origin không còn hợp lệ; khi một trang chứa nguồn bị thu hồi có thể có ít hơn20mục và Trang sau vẫn cho đi tiếp theo các bản ghi đã lưu. Hành vi này giữ giới hạn đọc và không lộ query hết quyền. Tài liệu công khai lưu độc lập là quyết định Web riêng như ADR trước; không mang query/tin DM vào sourcebody và không tự bị xóa khi thu hồi grant DM. Full359tests, focused12 và browser/protocol đã đạt trước rollout; live private UAT vẫn riêng.

## Lịch sử Web chat: nguồn kế thừa và thứ tự khóa — 12/12/2026

Lưu project_refs trên canonical cnb_chat_turn (migration0024), không thêm kho lịch sử khác. Mỗi lượt hỏi tiếp kế thừa citations/report_refs/project_refs của các lượt thực sự đưa vào Model. Canonical owner, project active/retention, tuổi lượt chat, source hash/TTL, revision dự án/báo cáo phải còn hợp lệ trước list/detail/replay/reuse/save. Lượt hết hiệu lực xóa question/answer/citations/refs và ẩn title; hỏi mới vẫn dùng dữ liệu hiện tại. Legacy lượt chỉ thuộc project gốc được kiểm active/retention và citations, không bịa revision lịch sử.

Khi save, kiểm và khóa report origin/access trước project/report, rồi mới chat turn/session. Không khóa source sau khi giữ project để tránh đảo source-delete → project. Trigger xóa nguồn đổi tên thành cnb_z_chat_source_delete để chạy sau cnb_source_reports: invalidation phải giữ project trước khi redaction chat. Vẫn ẩn toàn bộ chat trong cùng project khi xóa nguồn như hành vi cũ, kể cả nguồn không được lượt hiện tại trích dẫn; không làm yếu deletion. Trigger mới xóa cả report_refs/project_refs. PostgreSQL concurrency regression dùng source khác cùng project để buộc delete và save cạnh tranh; không chỉ kiểm tuần tự.

Directory cnb_projects chỉ trả tối đa8 tên khớp query và ghi dependency cho mọi tên được đưa vào Model. Web chat toàn workspace chưa mở trong đơn vị này; cần scope riêng trong cùng canonical store và retention rõ, không dùng project giả hoặc tự chọn dự án đầu tiên. Owner DM vẫn là luồng đa dự án hiện có; nhóm/khách không nhận registry hoặc lịch sử owner.
