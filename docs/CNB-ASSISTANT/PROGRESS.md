# Tiến độ CNB Assistant

Base `3d37741d1bf45bdeb8f53c937a4bc09af6bf5d8b`; nhánh `feat/cnb-assistant`. Checkpoint mới nhất: 12/12/2026, migration0014, Asia/Ho_Chi_Minh. Các mục bên dưới là lịch sử theo từng lát cắt, không phải tất cả release đã hoàn tất.

| Section | Trạng thái | Owner |
|---|---|---|
| A Audit/contracts | audit và ADR ban đầu xong; tiếp tục kiểm chứng khi tích hợp | Lead |
| B Deployment | local/LAN8091, migration0014 và auth độc lập healthy; backup/restore chưa kiểm chứng | Lead |
| C Zalo/identity | owner chung, UID/consent, discovery/onboarding; AgentTest giới thiệu/thông báo/ghi lịch đã live PASS, DM thật còn cần bật quyền/UAT | Lead |
| D Second Brain | tài liệu riêng dùng ngay, locator/citations, optional batch review/correction/delete; hai transcript và Web/model thật đã kiểm; parser/consolidation còn thiếu | Lead |
| E Work/cases | intake/task/reported_done/owner review/commitments; browser báo xong→report invalidated PASS; bounded cases còn thiếu | Lead |
| F Dashboard | scope, history, nguồn/việc/chat, Reports đối chiếu1–4project và drilldown; năm viewport PASS cho slice đã kiểm, chưa phải toàn bộ màn | Lead |
| G Jobs/reports | one-shot private reminders qua restart và private report invalidation; recurring digest, report delivery và publication workflow còn thiếu | Lead |
| H Integration | full134/134 PASS81.139s, strict5/5 ở checkpoint trước; Web/model thật trả số việc đúng; private DM comparison mới synthetic PASS | Lead |

Đã đọc 14 spec, AGENTS/AGENT và PB01. Không subagent được spawn vì toolset không có API. Xem AUDIT.md, ADR.md, TEST_REPORT.md.

## Checkpoint foundation

- CNB chạy độc lập ở localhost:8091; migration cnb_ và profile web+cnb_assistant+connectors, không CRM/legacy KB/CV/memory.
- API project create/edit có revision, conversation mapping, event store/dedupe, source import hash/private, dashboard counts/task/inbox reads. UI dashboard dùng API thật, tạo project được.
- Opt-in connector durable receiver được await trước ACK; CNB bypass generic chat dispatcher; thiếu receiver fail closed. Clinic default giữ cũ.
- Test isolated PostgreSQL: 10/10 PASS sau sửa nullable parameter; xem TEST_REPORT. Callback/security regressions đang bổ sung. R0.1 vẫn PARTIAL: strict capture và standalone Zalo auth/QR chưa triển khai, live disabled.
- Next atomic task: chốt foundation checks/commit, rồi Context Studio + evidence/work review UI/API. Không push/merge, không live customer data. Không commit ZIP hoặc `.env`.

## R0.2/R0.3 backend checkpoint

- Added migration `0002_reviewed_work.sql`: typed fact kind/effective dates, owner correction flag, fact revision history, evidence-backed task fields and task transition history.
- Added owner-only Context Studio APIs: source listing/paged line preview, quote validation, source deletion propagation, fact proposal/review/history. Added people/identity listing, explicit owner confirmation and revocation; identity suggestion never grants permissions.
- Added work APIs: evidence-backed task creation, optimistic revision/state changes, reported_done inbox and owner confirmation, task timeline. No external assignment message.
- Added 3 new integration checks to existing 14 baseline checks: 17/17 PASS. UI now has project scope selector, My Day, Context Studio text import + line evidence, Memory Explorer proposal/review, Work task/report/confirm, and People records. Build verification is running after final UI split.

## R0.1 connector checkpoint

- Zalo connector now has opt-in `STRICT_ADMISSION`: explicit `listen_user_ids` and `listen_group_ids` are separate from response allowlists. Unknown DM/group exits before contacts, receipts, observation or outbox. Provider source timestamp is preserved when present and remains empty when absent; receipt time is assigned only by CNB ingress.
- Synthetic connector tests: 5/5 PASS. Legacy connector defaults remain unchanged. CNB compose still does not enable live Zalo because standalone owner auth/JWKS, QR UAT and connector capability checks are unfinished; no live credential was added.

Standalone auth adapter now implemented: short-lived Ed25519 CNB owner JWT, public JWKS, authenticated fixed-route connector BFF and optional internal-only connector compose service. Full CNB suite 25/25 PASS including compatibility against the connector's real verifier with mocked JWKS. CNB rebuild/migration/health passed. Live connector service still not started and QR remains operator UAT. Next: Channels UI and request/intake processing, bounded reporting/case integration.

## Intake checkpoint

Implemented conservative request-marker intake as an explicit bounded owner-run batch. Allowed persisted event → Request(new) + linked assessment task + owner inbox in one transaction. Completion claims create review entries and never complete a task. No LLM classification, no outbound path. Added migration 0003 for exact same sender/thread/day/body dedupe and multiple event evidence links. Full suite reached 27 PASS before dedupe extension; latest run recorded in TEST_REPORT. Next: request/inbox UI, background job/failure handling and recovery helper.
Action Inbox and AI Chat UI are integrated into the same project-scoped shell. Request decisions remain internal and revision-checked; chat requires model configuration and does not fall back to unsafe global context.

## Checkpoint 11/12/2026 18:25 (Asia/Ho_Chi_Minh)

Intake/chat/inbox/recovery/report slice đã kiểm chứng: **36 tests PASS, 17.638s** trên PostgreSQL disposable. Report chỉ owner/project, sinh trùng cùng kỳ được khóa/dedupe, task/request/project thay đổi hoặc source bị xóa sẽ xóa body cũ và invalidate; tạo lại cùng ID tăng revision. UI Reports nối API thật, có phân trang/loading/error và không gọi outbound. Count toàn bộ task tách khỏi giới hạn 100 dòng hiển thị.

Docker build các plugin UI + migrate + start exit 0; health CNB OK. Ruff F/I qua sau sửa import, 3 file được format. Lần gọi lint bằng runtime thiếu uv đã fail, sau đó dùng container uv riêng qua. Chưa browser-test tab Reports; không tính build là UAT. R0.1–R0.3 vẫn PARTIAL; R0.4–R0.5 chưa qua gate. Next atomic task: bounded background processing/dead-letter và case engine, sau đó scheduler/private digest.

## Checkpoint 11/12/2026 19:03 (Asia/Ho_Chi_Minh)

Channels/identity slice đã hoàn tất ở mức local API/UI: conversation mapping luôn tạo với listen tắt; owner bật/tắt bằng revision guard; active project + retention policy bắt buộc trước capture; archive và pause chặn event mới. Allowlist gửi connector được server tính từ mapping `zalo-<account>` đã duyệt, không nhận danh sách tùy ý từ body và luôn tắt response/group response. People UI thêm liên kết Zalo theo namespace account + external UID, bắt owner confirmation riêng và revoke revision-checked.

Kiểm chứng: PostgreSQL suite **42/42 PASS, 26.507s**, gồm retention revoke regression. Strict connector suite trước đó 5/5 PASS. Docker UI noEmit/Vite và full assistant image build exit 0. Browser synthetic :8092 đã xác minh map listen off → duyệt → pause, identity link/revoke + owner checkbox gate, report create → task mutation invalidates → regenerate v2. Reports/Channels/People đều không tràn document ở 1920×1020, 1440×900, 1280×720, 1024×768, 390×844 sau sửa `min-w-0` shared shell; console error log trống. Screenshot desktop/narrow được xem trong tool output, chưa xuất file repo. Fixture containers/volumes/network đã xóa; CNB :8091 đã cập nhật image mới, health OK và `needs_setup=true`; connector live chưa bật. Next: bounded worker/dead-letter, commitments/cases, scheduler/private digest; live Zalo vẫn cần operator UAT.

## Checkpoint đang triển khai — 11/12/2026 19:38 (Asia/Ho_Chi_Minh)

Đã commit `83d62374`: migration 0005 và bounded ingress worker qua `ctx.register_job`, chỉ opt-in profile CNB. Event canonical giữ next_attempt_at/processed_at, savepoint rollback derivation lỗi, 3 attempts rồi dead_letter, lịch sử retry/attempt private. Worker pause lưu DB, lock theo tenant/agent chống overlap, host supervisor nhận lỗi đã redacted. API Activity/evidence/retry owner-only và Activity UI đã có. Suite **51/51 PASS, 28.607s** trên DB disposable; full Docker/UI build qua. Migration runner apply đúng file 0005 (không chạy lại bản cũ); main :8091 health OK và heartbeat worker thực tế từ runtime role. Synthetic Activity UAT kiểm tra pause/restart, evidence, retry pending revision 3, resume; sau resume + restart, worker tự xử lý event thành `processed=1` mà không chạy intake tay. Fixture stack đã teardown. Lát cắt commitments migration 0006/API đang triển khai; chưa claim pass. Next: commitments UI/tests, cases và scheduler/private digest.

## Checkpoint 11/12/2026 — commitments và LAN
Commitments/work review: full PostgreSQL integration suite 53/53 PASS (31.283s); Docker image, TypeScript và Vite build exit 0. Migration runner chỉ apply 0006_commitment_review.sql. Main assistant recreated; LAN health http://192.168.100.188:8091/health trả 200/status ok. Browser UAT commitments còn pending. LAN binding cấu hình qua CNB_BIND_HOST; local .env đặt 0.0.0.0, không commit secret. Tạo Windows Firewall rule LocalSubnet TCP 8091 bị Access denied; cần Administrator nếu máy khác bị chặn. Không live Zalo/outbound/production. User đã cho phép push feat/cnb-assistant; không merge.

## Checkpoint 11/12/2026 21:00 — Đăng nhập Zalo

Đã hoàn tất luồng thêm nick/QR trên Web: menu trái **Tài khoản Zalo**, độc lập project; sinh account ID dùng được trên HTTP LAN; polling QR bounded/hết hạn/lỗi, kiểm tra credential + running trước báo thành công; tạm dừng/kết nối lại, đồng bộ mapping đã duyệt. BFF vẫn owner-only, upstream auth failure không logout owner. Helper local cấu hình registry/secret idempotent, không reset credential, không in key. Dedicated Zalo service và bundled Bun bridge thật đã chạy; main assistant/postgres/zalo healthy, Web LAN health OK. Không thêm migration.

Kiểm thử mới: **57/57 PASS, 34.987s** toàn suite CNB với real connector API/verifier và bridge synthetic; strict connector **5/5 PASS**; Ruff F/I pass, TypeScript/Vite/full Docker build exit 0. Browser disposable :8092 kiểm chứng create → QR synthetic → auto connected → pause/resume → reload giữ phiên, 5 viewports không document overflow, không console error ở lượt kiểm tra. Fixture containers/volumes/network đã teardown. Helper chạy lại giữ key, bundled bridge smoke running=true/error=None, không mở QR ở lượt smoke.

Main :8091 được đọc qua owner Web và có một tài khoản đã lưu phiên/đang kết nối, 0 nhóm/DM được duyệt; agent không quét QR/đọc hội thoại/gửi tin. Đây là xác nhận account connection hiện tại; live reconnect, thu tin nhóm/DM, customer response/delivery vẫn chưa nghiệm thu. Không ghi ID/nick/QR/credential thật vào repo. R0.1–R0.3 chưa được nâng thành complete: commitments browser UAT, cases, scheduler/private digest và các release gates khác còn mở. Next: theo RESUME_PROMPT, ưu tiên phần chưa đạt ngoài Zalo login; không tự bật listen hoặc send.


## Đang triển khai 11/12/2026 21:10 — Duyệt nhóm và trả lời
User đã kết nối nick và phản hồi group policy khó dùng. Commit 5f1608d8 đã hoàn tất onboarding. Đang bổ sung discovery tên nhóm có phân trang, form project + off/listen/reply một lần Lưu & áp dụng, migration 0007/public note + reply queue. Reply chỉ khi @, model chỉ chọn dòng owner duyệt cho cả nhóm; không dùng private KB/tools/history. Worker recheck revoke/expiry trước send, connector immediate one-part dedupe/unknown không retry. Main chưa apply 0007 và chưa tự bật quyền nhóm nào. Mốc test giữa chừng 62/62 PASS; bổ sung connector dedupe/routing test, full rerun/build/UAT pending. Không được claim live trả lời đã pass.

## Checkpoint 11/12/2026 21:23 — Nhóm Zalo & trả lời

Đã deploy local slice nhóm: menu **Nhóm Zalo & trả lời**, danh sách nhóm thật có phân trang và tìm tên; chọn project và off/listen/reply, một lần **Lưu & áp dụng** ghi DB + đồng bộ connector. Mode reply cần note owner công bố cho cả nhóm + consent + expiry. Model chỉ chọn dòng đã công bố, không private KB/tools/session. Observed-only không enqueue reply, @ inbound mới queue. Recheck quyền sau inference, lock policy khi immediate send, dedupe/no blind retry, flood cap 15s/nhóm, expiry pending 3 phút. UI có kết quả gửi gần đây, unknown không giả là sent/read. DM replies còn tắt.

Final suite **64/64 PASS, 42.924s**, strict connector **5/5 PASS**, bridge TypeScript typecheck, Ruff F/I và full assistant/connector builds exit 0. Synthetic browser :8092 đã save reply policy+sync, chạy signed ingress → real CNB worker → real connector route → fake provider success, UI thấy provider_sent; sau off/save, API readback listen=false/respond=false/revision=2. Form expanded qua 5 viewports không tràn; console errors trống. Fixture đã teardown cả 4 containers/3 volumes/network.

Main runner chỉ apply mới **0007_group_reply.sql**, không chạy lại migration cũ. Assistant/Zalo recreated giữ volumes/phiên; cả ba services healthy, LAN health OK. Web thật tải được **7 tên nhóm**, không lưu tên/ID thật vào repo và không bật policy/gửi tin nhóm thật. Live response/model/provider delivery chưa chạy, cần owner tự chọn nhóm/note/quyền rồi @ trong nhóm thử. Main account connected sau recreate là bằng chứng reconnect local, không chứng minh recovery sau outage/history. R0.1–R0.3 vẫn partial vì các gate còn lại, không đánh dấu cả project complete. Next: commitments browser UAT, case engine/scheduler/private digest theo kế hoạch gốc.


## UX/E2E audit đang chạy 11/12/2026 21:23
User yêu cầu rà toàn bộ UI/UX và nghiệp vụ end-to-end tại 1920x1080; đã cho phép đọc/gửi thử chỉ trong nhóm AgentTest. Baseline commit818ee2ea: MyDay đặt create project sai chỗ, chỉ1project vẫn không auto chọn/không nhớ scope, chat không lịch sử, UID phải tự gõ, knowledge review nhiều thao tác không liền mạch, khung maxwidth1100 phí desktop. Đang sửa theo các journey liên kết (projects/scope, directory identity, source→fact→chat/task/report, conversations/group). Không tự thao tác nhóm thật khác. Onboarding/group slices đã commit local, chưa push thêm trong lượt này. Tiếp tục giữ lease và ghi actual E2E results; không gọi release complete khi thiếu live/model/acceptance.


## Steering 11/12/2026 21:36 — owner/persona/onboarding
User hỏi agent biết owner bằng gì, cấu hình vai trò/giọng điệu chung hoặc từng nhóm, tri thức ban đầu, ý nghĩa public note và checkbox bỏ tick sau save. Đã giải thích Web owner≠Zalo UID, checkbox bị reset UI không phải revoke. Scope thêm Thiết lập trợ lý: owner profile riêng, persona chung, override nhóm, đường dẫn liên kết owner/danh bạ; giữ nguyên quyền server. Cần sửa checkbox persistent saved-state. User đã cho phép live read/send chỉ AgentTest; chưa chạy live E2E mới. Migration0008 đã apply main một lần (hiện main UI vẫn release818ee2ea); đừng chạy lại. Dirty UI/chat core đang implement; full64 suite baseline pass, chưa claim flows mới pass.



## Checkpoint 11/12/2026 — owner chung và UX management

Đã sửa owner thành một person toàn workspace; nhiều nick cùng chủ không tạo nhiều owner. Thêm migration0009, hồ sơ riêng/persona chung, API `/workspace-owner`, khóa chống xác minh đồng thời, giữ hồ sơ sau revoke. UI thiết lập/Con người không phụ thuộc project, tải danh bạ và roster (có tải thêm thành viên), yêu cầu xác nhận UID. Không tự xác minh nick thật từ tên.

Đã nối UI projects/My Day/scope, chat có lịch sử owner+project và lỗi model rõ, tài liệu chọn dòng→fact (duplicate không ghi đè correction), hội thoại Zalo có attribution, checkbox công khai giữ trạng thái sau lưu. Full suite mới **69/69 PASS, 38.579s**, strict connector **5/5 PASS, 0.005s**, Ruff F/I pass. Browser disposable1920×1080 xác nhận profile save/reload, danh bạ/roster, consent gate, owner person locked và profile không đổi khi chuyển hai project; console error rỗng. Các journey còn lại chưa nghiệm thu đầy đủ; không gọi toàn release complete.

Owner DM, phân lệnh owner trong nhóm, chat qua nhiều project, nhắc nhóm có draft/review và scheduler còn dang dở. `owner_access.py`, `owner_commands.py` và thay đổi `work.py` là WIP chưa wire; không được báo đã bật DM/lên lịch tự động. Chỉ AgentTest được phép live read/send. Chưa có bằng chứng live message trong checkpoint này.


Checkpoint triển khai: runner chỉ apply **0009_assistant_profile.sql** trên main, giữ0008 đã apply trước. Final TypeScript/Vite/full Docker build exit0. Assistant/Postgres/Zalo đều healthy; LAN `/health` trả `ok`. Main Web đã đọc được profile và owner đã được người dùng xác minh; không sửa hồ sơ hay UID live bằng agent.

Browser bổ sung trên image cuối: source→chọn dòng→confirm→fact persisted, reimport fact báo duplicate và không ghi đè; chat thiếu model hiển thị lỗi rõ và giữ turn failed trong lịch sử; đổi project→reload nhớ đúng scope và tách history. Profile/Con người không document overflow ở1920×1080,1440×900,1280×720,1024×768,390×844. Ở390 menu sidebar ẩn theo shell, cần quay về desktop hoặc dùng link trong trang để chuyển mục; không đánh dấu toàn bộ mobile navigation PASS. Stack test `cnb-zalo-ui-check` đã teardown cả volumes/network. Live DM/model/group reply chưa nghiệm thu trong checkpoint này.


## Hotfix giới thiệu trong nhóm — 11/12/2026

User báo câu “bạn là ai” bị trả fallback thiếu tri thức trong AgentTest. Đã thêm nhánh giới thiệu xác định, chỉ đọc public projection tên/vai trò trợ lý; không gọi model, không đọc hồ sơ chủ/private instructions, vẫn tuân theo group policy/revoke/expiry/flood/dedupe hiện hữu. Không có migration. **70/70 tests PASS, 44.667s**, full TypeScript/Vite/Docker build pass. Main assistant recreated. Synthetic test kiểm chứng public persona đi qua durable queue→sender fake, private fields không xuất hiện. Live thử lại chưa chạy; không ghi sự kiện/UID thật vào Git.

Song song đang sửa intake tri thức: user có hai transcript dài đã lưu nhưng chưa có fact, chat cũ chỉ đọc fact confirmed. Kế hoạch: raw document private retrieval có locator/timestamp không cần duyệt từng dòng; typed facts vẫn review riêng và có batch/revision. Không tự xác nhận nội dung transcript là sự thật hay suy ra UID/owner từ speaker name.


## Tài liệu dài: tra cứu riêng ngay, duyệt ý theo nhóm — 11/12/2026

Đã kiểm tra hai transcript user tải:116 và1.652 dòng; đều là ghi chép cuộc họp có timestamp/người nói, không có fact đã duyệt. Nguyên nhân chat không biết là chỉ tìm fact confirmed. Đã thêm index đoạn gốc có locator/hash, lexical search tiếng Việt không dấu, tool đọc đoạn trong đúng project, citation persisted và đường mở nguồn từ chat. Tải lên dùng được ngay như private reference, không tự xác nhận phát biểu thành fact/quyết định/cam kết, không tự suy ra UID hoặc quyền từ người nói, không chia sẻ vào nhóm. Existing corrections được ưu tiên; xóa nguồn xóa chunks, citations và redacts lịch sử/title chat.

UI Tài liệu/Tri thức hiển thị nguồn sẵn sàng, đọc/tìm đoạn không cần duyệt từng dòng. Chọn đoạn nhiều dòng để lưu một ý chính khi cần. Có tìm/lọc/phân trang facts, batch review tối đa50 ý đang chờ với revision và transaction all-or-nothing; không bulk ghi đè ý chủ đã sửa. Sửa/lịch sử/evidence đã nối. Chat render Markdown/table an toàn, không raw HTML hay tự tải ảnh, source buttons mở đúng dòng được highlight. Thêm dependencies react-markdown10.1.0/remark-gfm4.0.1 và lockfile.

**77/77 tests PASS, 48.039s** trên DB disposable; Ruff F/I và final Docker/TypeScript/Vite pass. Tests gồm toàn bộ dòng của transcript synthetic814 lượt, long-line split không mất chữ, private retrieval không tạo fact, cross-project/tenant/customer deny, source deletion/citation recheck, multiline evidence và atomic batch/correction protection, HTTP auth cho document-search. Browser fixture :8092: batch3 ý, correction/history, tìm đoạn→mở trang, chọn2 lượt nói→lưu ý, persisted citation→mở đúng trang, import→reload sẵn sàng không duyệt. Markdown security fixture: table1, img/script/javascript-link đều0; highlight dòng121 nằm trong vùng đọc. Tài liệu/Tri thức/Chat không document overflow qua1920×1080,1440×900,1280×720,1024×768,390×844.

Main runner chỉ apply **0010_document_reference.sql**, không chạy lại0008/0009. Hai nguồn thật đã backfill thành5 và64 chunks, giữ body/hash/revision, không tạo hoặc duyệt fact. Private lexical search trả6 đoạn với locator. Web/model thật đã trả lời câu hỏi nghiệp vụ từ cả hai nguồn, phân biệt đề xuất và quyết định, có10 nút nguồn; mở trích dẫn đúng tài liệu và dòng. Không ghi nội dung/ID/tên người thật hoặc screenshot vào Git. Real AgentTest đã quan sát phản hồi giới thiệu đúng lúc22:38, không do agent gửi thêm test. Lệnh nhắc nhóm lúc22:39 vẫn fallback; owner command/DM là đơn vị kế tiếp, chưa được gọi complete. Không có live outbound khác.


## Đang hoàn thiện owner command — 11/12/2026

Đơn vị docs đã commit `ebdd5f36`; main đã apply0010 và có real private model/source UAT như trên. Đang nối `owner_commands.py` với group reply: nhắc mọi người/named current group là thông báo ngay từ nguyên văn yêu cầu công khai; lên lịch/tạo việc là internal owner task, không giả bật scheduled reminders. UID kiểm tra provider/account/external_id + canonical workspace owner; không dùng sender_name. Prepared task+reply intent commit trước provider, recheck policy/owner khi send; cooldown defer giữ intent thay vì drop. Đang thêm0011_group_owner_commands.sql, **chưa apply main tại checkpoint này**.

Intermediate full86 tests: lần đầu2fail do test gọi tasks(project_id) nhầm tham số state, đã sửa test dùng keyword project_id; full rerun **86/86 PASS,56.140s**. Thêm kiểm tra timezone ngoài VN và chạy Intake song song để loại deadlock; final88 suite/build đang chạy. Không gọi pending88 PASS trước kết quả. Main group còn bản trước owner commands; `owner_access.py` vẫn WIP, DM chưa bật. Không reset dirty work, không chạy lại0010. Lease owner zalo-integration-2010.

## Owner command đã triển khai — 11/12/2026 23:25

Final full CNB **89/89 PASS, 53.825s** trên DB disposable, gồm quoted/meta instruction guard, timezone Tokyo, Intake concurrency, verified UID, prepared-intent restart/dedupe, cooldown defer và revoke-before-send. Final Docker/TypeScript/Vite build exit0. Main runner chỉ apply **0011_group_owner_commands.sql**; assistant recreated, giữ phiên Zalo và volumes. Live browser chỉ AgentTest: lệnh thông báo synthetic nhận phản hồi đúng lúc23:24; lệnh lên lịch synthetic nhận xác nhận đúng **12/12/2026 09:00 giờ Việt Nam** lúc23:25. Đây là kiểm tra hiển thị thật phía người nhận, không chỉ provider_sent; không khẳng định đã đọc bởi mọi thành viên. Không gửi sang nhóm khác, không đọc/thay hồ sơ owner.

Lệnh nhắc mọi người là thông báo ngay, chỉ dùng nội dung owner vừa công khai. Lên lịch/tạo việc lưu task nội bộ; chưa có scheduled notification. Meta/ví dụ/phủ định, ngày/giờ thiếu hoặc đã qua được hỏi lại; chưa tự giao việc cho nhân viên. Task + prepared reply commit trước provider, retry không tạo trùng; outcome unknown không blind retry. Hai transcript vẫn private: yêu cầu tóm tắt trong nhóm chưa được cấp quyền chia sẻ, không lấy nguồn riêng để trả ra nhóm. Tiếp theo: explicit owner DM consent/retention + revoke + durable USER reply, private discussion across owner projects. `owner_access.py` vẫn WIP chưa wire; không claim DM complete. HEAD trước commit slice là ebdd5f36; không merge/base/forcepush.

## Owner DM WIP — 11/12/2026 23:43

Group command slice48adf093 đã push và remote ref đã kiểm tra khớp. Main0011, live AgentTest announcement/calendar đã pass; DM chưa apply0012. Đang thêm Web consent/expiry/retention, verified USER-only reply, durable queue/history, workspace-scoped tools, revoke/source-deletion checks. First99 suite có10errors vì SQLAlchemy parse ':owner-dm' trong literal thành bind; đã đổi advisory key thành một parameter. Focused10 DM tests **PASS13.661s** sau sửa. UI build đầu lỗi TypeScript indexed optional number; đã sửa helper validDays, build rerun đang thu kết quả. Final full suite + connector dedicated DM route tests đang chạy; chưa claim main/live DM pass. Không enable quyền DM thật thay user. Dirty files là slice này; không reset/stage package/cache.

## Owner DM đã triển khai — 11/12/2026 23:54

Main runner chỉ apply **0012_owner_dm.sql**; assistant và Zalo recreated giữ volumes/phiên, cả assistant/postgres/zalo healthy; LAN /health trả ok. **0 quyền DM thật đang enabled**, không tự cấp quyền thay người dùng. Group introductions và owner commands đã kiểm tra live AgentTest ở checkpoint trước; không gửi tin live mới trong phần DM này. Owner DM thật/LLM qua Zalo còn cần owner tự bật quyền tại Thiết lập trợ lý rồi UAT; không gọi release toàn bộ complete.

Luồng mới: một owner toàn workspace, explicit Web consent theo UID đã xác minh + provider/account; expiry1–90ngày và retention1–365ngày (mặc định30). Bật/tắt lưu và sync connector; stale revision bị chặn. Đường gửi riêng chỉ ThreadKind.USER, không nhận group destination hay generic send từ model. Private chat đọc hồ sơ chủ và các dự án active qua registry đóng; broad search giới hạn8dự án/lượt, có tool chọn project cụ thể. Lịch sử riêng8lượt, prepared reply durable, workspace worker lock chống worker trùng, recheck UID/policy/source ở lúc gửi. Xóa source redacts câu trả lời/lịch sử liên quan, gồm follow-up thừa hưởng citations. Unknown outcome không tự gửi lại. Intake không tạo customer assessment cho DM chủ. Lệnh lịch lưu một task Cá nhân có dedupe; chưa bật scheduled notification; nhắc nhóm từ DM hướng dẫn mở đúng nhóm, không giả đã gửi.

Full **103/103 PASS,71.637s**; sau sửa default thời hạn chưa có policy, focused **13/13 PASS,14.880s**. Strict connector **5/5 PASS,0.005s**; final Ruff F/I cả plugin và connector routes PASS; Docker/TypeScript/Vite/connector builds exit0. First99 có10errors do SQLAlchemy parse colon trong literal lock key; đã sửa parameter key. Build đầu cóTS2532, đã sửa validation và persisted duration; các lần fail đã ghi trong WIP.

Disposable browser :8092: chưa consent thì nút disabled; bật7ngày/lưu14ngày → saved+synced; reload giữ quyền và14ngày, final fix giữ cả7ngày; tắt chặn pending. Không overflow ở1920×1080,1440×900,1280×720,1024×768,390×844; console errors empty. Signed connector ingress→real DB→background owner worker→dedicated connector route→fake provider đã tạo1task và1delivery USER; gửi lại cùng messageID vẫn1task/1delivery. Đây là E2E synthetic, không live Zalo/model. Fixture project cnb-dm-ui-check đã teardown cả connector/volumes/network. Không export screenshot chứa dữ liệu thật hoặc stage secrets/package/cache.

Giới hạn cần rõ: tin và việc gắn trực tiếp command_event_id bị xóa theo retention DM; UI đã thông báo. Không thu hồi được tin đã gửi trên Zalo. Tra tài liệu trả đoạn có nguồn, không giả đã đọc toàn bộ transcript dài. Scheduler/reminders theo giờ, gửi từ DM sang nhóm, case engine/private digest và các gate vận hành còn là phần tiếp theo. Recovery: main0001–0012 đã apply; không chạy SQL cũ thủ công, không tự bật DM/grant hoặc gửi ngoài AgentTest; đọc checkpoint mới nhất và lease trước tiếp tục. Branch feat/cnb-assistant, group slice48adf093 đã push; slice DM commit sau checkpoint này, không merge base.

## Heartbeat đang triển khai — 12/12/2026 00:17

Tiếp tục cùng coordinator lease zalo-integration-2010, không tạo worker/chat trùng. Main vẫn migration0012/image c8ca23bd; không deploy, không push hoặc gửi/grant live trong heartbeat. Tạo ASSISTANT_JOURNEYS.md với32 case hỏi/đáp + luồng từng màn, roadmap reminder→discussion/comparison→report→approved outbound→bounded interview case→opt-in research. Đã đọc official PostgreSQL SKIP LOCKED và Celery periodic tasks; dùng PG/runtime jobs hiện hữu, không thêm framework. LangGraph page trả shell, không coi là nguồn đã xác minh.

WIP0013_private_reminders.sql + reminders.py: private Web/Zalo, explicit owner request, due/timezone,15phút grace, persistent prepared intent, cancellation/revision, idempotent occurrence, unknown không retry, current DM grant/revoke/expiry check, no group/staff target. Web cá nhân không buộc tạo project; reminder khác task ghi lịch. Nối API, natural “nhắc tôi…” của verified owner và màn Lịch & nhắc hẹn + MyDay summary. Runtime heartbeat/error metadata đang thêm để không hứa worker khỏe chỉ vì flag bật. Chưa apply0013 main.

Baseline sau wire103/103 PASS59.414s; focused mới17tests PASS8.257s trước bổ sung runtime heartbeat/lock fixes. Intermediate Docker/TS/Vite build PASS trước UI runtime-copy cuối. Full mới/final build/browser pending; chưa claim reminder live hoặc release complete. Dirty WIP này cần hoàn thiện, review và commit sau verification. Không reset package/cache/secrets; automatic scheduler của Codex tách riêng product reminders.

## Reminder UAT checkpoint — 12/12/2026 00:29

Full123/123 PASS72.102s, Docker/TypeScript/Vite build PASS. Synthetic cnb-reminder-ui-check :8092 đang chạy (riêng DB/home/connector, fake bridge, không thể gửi Zalo thật). Đã seed owner/UID/DM consent synthetic. Signed “nhắc tôi sau1phút…” tạo reminder; restart assistant khi còn pending, real clock đến17:23:18Z và provider_sent17:23:20Z; fake provider có2USER messages (1ack+1reminder), replay cùng messageID không tạo reminder mới. Chưa live.

Browser phát hiện ô datetime-local không giữ ngày khi nhập/chuyển focus, nút tạo không bật. Đang sửa thành Ngày nhắc + Giờ nhắc riêng, giữ native draft qua polling, onInput/onChange; không đánh dấu Web CRUD pass trước khi retest. Bản fix UI đang build; session build xem command_sessions. CUA activity đã complete, tab12 đã đóng và viewport reset. Fixture chưa teardown; main vẫn0012/imagec8ca23bd, không deploy/push/live. Next: recreate fixture assistant theo image mới, browser create/reload/filter/cancel + MyDay/5viewport, kiểm tra deliverycount replay, teardown fixture, cập nhật docs/ADR và commit section nếu pass.

## Nhắc hẹn riêng đã kiểm thử — 12/12/2026 00:50

Hoàn tất slice0013: menu Lịch & nhắc hẹn, My Day summary, tạo/hủy/đã xem, Web cá nhân không cần chọn project, Zalo riêng theo đúng UID đã xác minh + consent. Ghi task lịch khác đặt reminder. Persistent intent/dedupe, khóa chống worker trùng, recheck grant/revision/project, unknown không retry, grace15phút rồi expired. Runtime heartbeat/error hiện trên UI; lỗi worker chặn lời hứa mới. Chưa có recurring digest, DM-to-group publication, staff interview/case hoặc browser push.

Full suite cuối sau đổi lời hướng dẫn fallback nhóm: **123/123 PASS,73.532s**. Checkpoint trước:123full76.966s và20focused13.425s sau acknowledge terminal states. Final Docker/TypeScript/Vite build exit0; UI build cached từ bản đã kiểm thử, backend fallback được build mới. Synthetic real timer qua restart: due17:23:18Z, provider_sent17:23:20Z, đúng2USER messages gồm1ack+1reminder; replay không tăng số gửi. Đây là fake provider, chưa phải reminder Zalo thật.

Browser fixture: sửa lỗi date input mất ngày khi blur bằng Ngày/Giờ riêng; tạo Web không project→reload/filter→My Day→hủy PASS; chọn synthetic Zalo account/Tokyo→hủy PASS. Web đến giờ→Đã xem→reload persisted/My Day cất mục PASS. Năm viewport1920×1080,1440×900,1280×720,1024×768,390×844 không overflow, console errors empty. Sidebar390ẩn là hạn chế shell, không gọi mobile navigation complete. Fixture cnb-reminder-ui-check đã down cùng profile connector, xóa đủ4containers/3volumes/network; không còn browser task hoặc fixture chờ dọn.

User báo lại fallback22:25: live thử đúng câu hỏi giới thiệu trong AgentTest00:44 và thấy câu giới thiệu phía người nhận; cũng đã thấy câu đúng22:38. Không tự cấp quyền hoặc gửi nhóm khác. Commit161d66d6 đổi fallback để hướng dẫn AI Chat/chat riêng hoặc nội dung chia sẻ nhóm, không mở private documents vào group. Không ghi transcript/UID/screenshot thật trong checkpoint.

Tại thời điểm checkpoint: main vẫn migration0012/imagec8ca23bd; image candidate local đã build, review image trước được giữ tag reminders-review. Thử gắn lại tag image cũ từ running image ID thất bại No such image; không recreate main hoặc thay DB từ lần thử đó. Chưa push/merge. Bước tiếp: commit slice sau lint/diff, runner apply duy nhất0013 rồi local rollout/health/UI smoke nếu không có thay đổi khác; không tự bật DM thật. So sánh/thảo luận/report journeys là slice kế tiếp; xem ASSISTANT_JOURNEYS.

## Triển khai local hoàn tất — 12/12/2026 00:52

Checkpoint này thay trạng thái main0012 ở trên: main đã chạy migration0001–0013 và image657fa13690e99df3b7fc41aa84e5268ea0e8fb27c11ebe9089a38fb4ca4e8b0f. Commit161d66d6 là hướng dẫn phạm vi nhóm; ede0f36d là private reminders. Supported runner chỉ apply0013_private_reminders.sql, giữ phiên Zalo/home/DB; không chạy lại migration cũ. Assistant/Postgres/Zalo healthy, LAN /health200/statusok. Runtime reminder có heartbeat<10giây và errornull;0DM grants enabled, không tự bật quyền thật.

Main browser smoke: tạo1Web reminder synthetic không chọn project→reload vẫn còn→hủy thành công, không để reminder pending; console errors empty, tab smoke đã đóng. Live AgentTest00:44 quan sát giới thiệu đúng; sau rollout00:52 quan sát fallback mới hướng dẫn hỏi riêng hoặc cập nhật nội dung chia sẻ, không đưa private source ra nhóm. Chỉ2câu test live trong lượt này, không nhóm khác, không gửi Zalo reminder hoặc tự cấp UID/DM consent. Live reminder và DM/LLM thật còn cần owner bật quyền và UAT.

Cold-start health request ngay khi container vừa Start bị ResponseEnded; kiểm tra lại sau startup đã200 và healthyruntime. Reload Web có nháy trạng thái “Không có trang này” trước khi plugin manifest tải xong, sau đó route tự mở đúng; ghi nhận là UX shell cần sửa, không gọi toàn bộ UI đã hoàn thiện. Không có process/test/fixture đang dở; chỉ package-pormpt-no-commit và skill cache là untracked ngoài phạm vi.

Next: sửa loading state khi manifest chưa sẵn, tiếp tục E2E thảo luận/so sánh dự án và báo cáo, rồi approved DM-to-group/case/research theo ASSISTANT_JOURNEYS. Recurring digest, backup/restore gates chưa complete. Heartbeat44f0987f-4df6-4ba4-8c33-90be1a96bed9 vẫn hữu ích, không tạo worker/automation mới. Recovery dùng main0013, không downgrade image/migration hoặc chạy lại SQL tay. Đẩy commit đã kiểm thử lên feat/cnb-assistant theo yêu cầu push trước đó; không merge hoặc force-push.

## Heartbeat WIP — 12/12/2026 · project briefs

Main vẫn0013/5edad25f và healthy, không apply0014 hoặc tự bật DM thật. Đang thêm project_briefs.py: số liệu cùng tiêu chí từ canonical task/request/commitment/inbox/source,1–4project/lượt, không suy ra % tiến độ/weekly activity hoặc coi không có dữ liệu là không hoạt động. Nối private model tool và Reports UI không bắt chọn project mới so sánh. Sửa shell hiển thị loading trước khi plugin manifest tải xong; phân biệt lỗi/missing page. Skill ui-ux-pro-max dùng existing Docker Python, focused loading/error guidance; không cài runtime host.

Draft0014_private_project_refs.sql thêm metadata project/revision vào private DM reply để recheck archive/change trước gửi và bỏ history ngoài scope; source từ task/commitment được theo dõi citations để xóa nguồn cũng redacts work-based answers. Focused source-deletion test cũ1/1PASS2.414s. Initial Docker build đang thu kết quả; chưa có full suite/UAT cho slice này. Dirty WIP cần tiếp tục, không reset; fixture chưa start. Tag local có thể là candidate0014 sau build; đừng recreate main trước migration runner. Leaseowner zalo-integration-2010. Next: comparison/security/DM journey tests + build final, disposable browser fixture, teardown/commit rồi local rollout sau verification.

## Project brief verification checkpoint — 12/12/2026

Focused9newjourneys PASS9.272s: full counts beyond20tasks, reported_done separate, same as_of/order, owner/customer/namespace/archive/auth bounds, project-bound Web tool deny crossscope, owner DM compare→prepare→new worker→1USER send/dedupe, archive during inference/before send, history exclusion, work-source deletion. Initial123regression run failed3old exact-toolset assertions because the new read-only tool was not yet in expected lists; assertions updated, full132rerun pending. Ruff initial F401 unused import fixed; F/I finalPASS. Initial TS/Vite/full image buildPASS; backend work-source citation changes were added afterward, final build rerun pending result. Disposable fixture cnb-brief-ui-check starting on8092; main remains0013/5edad25f, no live actions or grants in this heartbeat.

Verification bổ sung: final132/132PASS82.330s; Docker/TypeScript/Vite build exit0 imagec1a8fd0c76e322d2a2291295880c98ca333c9a9f29109ef2888e86a872f9acff (tag briefs-review). Fixture cnb-brief-ui-check0014 healthy trên8092, main0013 không đổi. Browser UAT đang chuẩn bị; chưa đánh dấu UI/comparison/live model PASS.

## Browser comparison UAT — 12/12/2026

Fixture8093 là proxy chỉ trì hoãn /v1/admin/ui4giây tới fixture8092, không proxy main. Reload hiển thị loading có role=status rồi mở CNB đúng, không nháy plugin đã tắt. Shell fix đã commit riêng. Browser1920×1080: không chọn project→Reports vẫn mở→chọnAlpha/Beta→canonical3/1tasks và1/0sources; chọn đủ4 thì project5disabled. Drilldown Beta→đúng việc; Alpha→đúng tài liệu; Thảo luận riêng→đúngBeta/history. Báo cáoBeta v1→Báo xong task→reported_done+inbox giữ1việc chưa xác nhận→reportinvalidated→tạo lạiv2; brief mới rd1/inbox1, không biến completed. Bảng4project không document overflow ở1920×1080,1440×900,1280×720,1024×768,390×844. MobileMenu mở nav và chuyển Lịch & nhắc hẹn được, aria-expanded trởfalse; đây là hai route đã kiểm, không toàn bộ mobile. Console errors empty; viewportreset/tab16đã đóng.

Signed synthetic callback→real PostgreSQL→actual worker→OpenAI-compatible SSE fake provider3calls(cnb_projects→brief→answer)→dedicated connector USER route→fake sender1message có đúngAlpha3/Beta1; replay giữ3modelcalls/1send. Đây là end-to-end protocol thật với external model/Zalo được giả lập, không live LLM/Zalo. Initial seed helper loopback sai trong one-off container bị connectionrefused trước khi tạo dữ liệu; đổi sang serviceassistant rồi seedAPI thành công. Fixture vẫn còn5containers/3volumes/network, cần teardown với cả override vàprofileconnector.

Review thêm: metadata refs legacy cần scope_checked flag; draft0014bổ sung, oldprepared/history không đủscope không tái gửi/tái dùng. Full133/finalimage đang chạy, chưa claimPASS. Copybasisđổi tiếngViệt không lộas_of/reported_done. Cần đưa fixture theo schema draft cuối để smoke lại rồi teardown. Main vẫn0013, không liveoutbound/grant trong heartbeat.

## Final scope provenance checkpoint — 12/12/2026

Draft0014 gồm project_refs vàscope_checked. Legacy pending thiếuprovenance bịcancel, legacyhistory được giữ nhưng không đưa lại vào model; turnmới đóngdấu sau recheck. Projectversion xungđột không được ghiđè silencely. Added1legacyregression, final133 đang thu kết quả. Finalimagea54056889002f16a0d86a54d81b068724f6f0bbe576880b90109bc6bd52460db buildPASS, TypeScript/Vite reuseUI đãUAT; backend copybasis tiếngViệt. Fixture đã applydraft14trước lúc thêmflag, nên bổ sung riêng cột bằngALTER trên containerpostgresfixture; không chạy lại migration14 hoặc sửa migrationrecord. Fresh disposable suite dùngSQLdraftcuối từđầu. Đang recreatefixture3services rồi thử actualworker/fakeSSE theo schema cuối; main0013 vẫn giữnguyên.

## So sánh dự án: hoàn tất kiểm chứng — 12/12/2026

Full suite cuối đạt **134/134, 81.139 giây** trên PostgreSQL disposable; Ruff F/I và Docker/TypeScript/Vite build đạt. Trước đó133/133 đạt85.445giây; bổ sung thêm case Web dùng project do server xác định nên không cần mã. Có11case mới cho đối chiếu số liệu, quyền, archive/revision, legacy history và xóa nguồn công việc. Không tính API build thành live/model UAT.

Fixture theo schema cuối đã nhận signed callback, thực hiện3modelcalls qua OpenAI-compatible SSE giả lập, đọc số liệu Alpha3/Beta1 (Beta đã báo xong1), lưu scope_checked=true và2projectrefs, rồi gửi đúng1USER message tới provider giả lập. Replay không tăng sốmodelcalls/sends. Metadata được đối chiếu bằng psql sau khi helperPython chẩn đoán bị lỗi newline; lỗi helper không sửa dữ liệu. Không dùng Zalo hoặc model thật trong fixture.

Toàn bộ5containers,3volumes vànetwork của cnb-brief-ui-check đã được teardown cùng cả override/profileconnector; browserfixture đã đóng vàviewportreset. Shell fix f49887cc đã commit riêng. Feature+docs sẵn sàng commit; main vẫn0013 ở thời điểm này. Bước triển khai tiếp là runner chỉ apply0014, recreateassistant giữphiên/volumes, health/runtime và Web smoke. Không tự cấp DM grant hoặc testgửi Zalo thật. Không mergebase/forcepush.

Giới hạn còn rõ: report artifact cũ còn ID/trạng thái kỹ thuật; tên kỳ chưa lọc hoạt động tuần/tháng, chưa gửi report/digest hay DM-to-group. Đây là phần tiếp theo, cùng bounded interview case/research và backup/retention gates. Heartbeat đang hoạt động, không tạo coordinator thứ hai.

## Triển khai0014 và kiểm thử Model thật — 12/12/2026

Main đã chạy code890d3fbf và shellf49887cc trên imagea65b0674384b65221d5c107494cd49f82733ede375d03b464f311dd83993a0a5. Runner chỉ apply0014_private_project_refs.sql sau0013; không sửa/checksum hoặc chạy lại SQL cũ. Assistant/Postgres/Zalo healthy, LAN /health trả200/statusok. Reminder heartbeat còn mới, không lỗi. Không bật DM thật:0grant đang hiệu lực; phiên/volumes/Model config được giữ, không thao tác hệ thống production.

Main Web đã mở được Reports mới và đếm đúng dữ liệu hiện có. AI Chat hỏi số việc của dự án đang mở với Model thật: trả1việc chưa xác nhận,0báoxong,0quáhạn, có thời điểm01:31:53 ngày12/12. Đối chiếu database và Web đều1; sau hỏi database vẫn1, không tạo task. Reload→AI Chat→chọn lượt kiểm thử còn nguyên câu trả lời. Tab17đã đóng, console errors empty. Không ghi tên/ID/quote tài liệu hoặc screenshot thật vào Git. Đây là live Web/model UAT cho số liệu một dự án; không phải live Zalo DM/comparison UAT.

Full134/134PASS81.139s, Ruff F/I và finalbuild PASS. Synthetic DM comparison dùng actual signed ingress/DB/worker/OpenAI SSE protocol/USER route với external model và Zalo giả lập; replay không tăng3modelcalls/1send, scope_checked=true và2refs persisted. Browser so sánh/drilldown/report invalidation và5viewports đã kiểm ở fixture riêng. Fixture đã teardown đủ5containers/3volumes/network; không còn browser/test process chờ dọn.

Next: làm report artifact dễ đọc và đúng kỳ hoạt động trước khi gửi qua DM; rồi bounded publication từ DM sang nhóm đã chọn, theo dõi/hỏi người cụ thể bằng case có expiry/budget. Giữ group/private boundary, explicit audience review và unknown không retry. Recurring digest, research opt-in, full retention/backup/restore vẫn là gate mở. Không gọi toàn bộ sản phẩm complete. Heartbeat44f0987f-4df6-4ba4-8c33-90be1a96bed9 tiếp tục, leaseowner zalo-integration-2010; không tạo worker/automation trùng. Commit/push integration branch sau checkpoint, không mergebase/forcepush.

## Heartbeat đang làm báo cáo theo kỳ — 12/12/2026

Main0014/2511081a healthy, không grant hoặc gửi Zalo thật. Tiếp tục cùng lease zalo-integration-2010. Đã xác nhận report cũ chỉ là snapshot có nhãn kỳ; đang triển khai report_periods.py dùng calendar/timezone server, tách hoạt động trong ngày/tuần/tháng khỏi backlog hiện tại, artifact có cấu trúc và nội dung Việt không opaque IDs. Draft0015 thêm artifact/report_refs và invalidation/redaction cho câu trả lời dẫn xuất từ report khi canonical input bị xóa. Chưa apply main.

Đã đọc official Python zoneinfo và PostgreSQL range bounds (HTTP200); dùng ZoneInfo, tuần ISO thứ Hai→thứ Hai, cửa sổ[start,end) và cắt tại as_of, không thêm framework. UX skill tìm date/time formatting, áp dụng ngày địa phương rõ ràng. Backend đang viết; chưa gọi tests/build PASS. Next: period/security fixtures, UI reader/form, explicit private report tool + DM/Web references, full checks/UAT/teardown/commit rồi rollout nếu đạt. Không reset dirty work hoặc tạo worker khác.

Checkpoint backend: focused report legacy5tests có1assertion cũ tìm mã reported_done trongbody. Body mới đã Việt hóa; đang đổi kiểm tra sang trạng thái canonical trongartifact. RuffF/I PASS. report_periods test mới đang thêm; chưa có finalfull/build. Main0014 không đổi, draft0015 chưaapply. Migration thêmartifact/refmetadata và xóa report-derived history trêncanonicalDELETE; task_change thêmtriggerinvalidation.

Checkpoint kỳ báo cáo:18focused report/period tests PASS6.673s, gồm DST23/25giờ, ISOweek qua năm, leapmonth, exclusivebound và futuredeny; full147/backend+UIbuild đang thu kết quả. UIđã đổi sang chọn loại/ngày và reportreaderstructured, không rawIDs. Đang nối report tool chỉ khi có yêu cầu rõ và featureflag, refs vàoWeb/DM với recheckrevision. Quyết định privacy: report tạo từDM gắn origin_event_id/retention tin gốc; tạo lại trênWeb giữ bản độc lập. Dự thảo0015 đang bổ sung FKcascade và giữ kếtquảprovider_sent/unknown khiredact nội dung, không đổi lịch sử gửi thànhcanceled. Chưaapplymain, không livegrant/send.

## Checkpoint báo cáo và câu hỏi AgentTest — 12/12/2026

Đối chiếu trực tiếp code trong container main: identity_question nhận đúng câu hỏi giới thiệu user đã báo (có mention/dấu xuống dòng), nhánh trả persona công khai không gọi model. Lỗi lúc22:25 thuộc bản trước hotfix; checkpoint live22:38 và00:44 đã có câu giới thiệu đúng. Không gửi thêm tin live, không cấp quyền DM. Main vẫn0014, imagea65b0674.

Báo cáo WIP: focused20report tests PASS16.788s, initial Docker/TS/Vite build PASS. Đã nối tool có featureflag + yêu cầu hiện tại rõ, Web/DM receipts và history provenance, recheck trước lưu/gửi; origin FK/retention DM và Web promotion độc lập. Thêm tests cho outcome preservation và intent guards sau focused run; full suite/finalbuild đang chạy, chưa claimPASS. Fixture cnb-report-ui-check đang khởi tạo riêng, fake provider/Model, không thể liên hệ Zalo thật. Không apply0015main hoặc push WIP.
## Báo cáo theo kỳ: kiểm chứng chức năng — 12/12/2026

Full158/158 PASS106.997s, Ruff F/I và Docker/TypeScript/Vite build PASS. Sau đó bổ sung hai biến thể yêu cầu báo cáo về “việc chưa hoàn thành/không có hạn” để không nhầm phủ định trạng thái với phủ định tạo bản lưu; full158cuối đang chạy. Không claim lượt cuối trước khi xong.

Browser fixture1920×1080: chat→tạo weekly artifact thật→reload→mở receipt đúng dự án/phiên bản; tuần trước có0việc mới và3backlog; đổi task sangreported_done→receipt cũ lỗi rõ→tạo lại có1lượt báo xong,0xác nhận hoàn tất,3việc còn mở. Nămviewports1920×1080,1440×900,1280×720,1024×768,390×844 khôngdocumentoverflow; consoleerrors[] trước expectedHTTP404 của stale receipt. Đã sửa mởreport đặtfocus/cuộn nội dung; kiểm tra focused=true vàheading hiện trongviewport. Nhãn kỳinvalidated cần suy ra từperiod thay vì “Bản chụp cũ”; finalUIlabelbuild đang kiểm.

Fixture lần đầu thiếu registryconnector nên callback401 và outbox giữ lại; không bỏqua auth. Provision đúngregistry trong stackdisposable, sync lại cùngsynthetic UID/grant rồi signed request vàoDB/worker. FakeSSE thêm3modelcalls(cnb_projects→cnb_generate_report→answer), tổng5kể cả2Webcalls; fakeprovider1USERdelivery, scope_checked=true/report_refs1. Replay giữ5calls/1send. Đây là protocolE2E với externalModel/Zalo giảlập, chưa phải liveZaloDM. Main vẫn0014,0DMgrants thật, khôngliveoutbound. Fixture cònchạy để finalsmoke/teardown.
## Báo cáo riêng: sẵn sàng triển khai0015 — 12/12/2026

Final full **158/158 PASS104.373s**, RuffF/I PASS, finalDocker/TypeScript/Vite buildPASS, image **74bfa43240a15f591b99da514b609287cd7a1aecb509607e2f599358378038b5**. Fulltrước158/158106.997s; focused20/2016.788s. Sau đó chỉ docs thayđổi, khôngthêm code chưa kiểm.

Browser1920×1080 và bốnviewport khác đã kiểm khôngdocumentoverflow trong lượtđầu. Finalreader screenshot390 hiển thịmetrics xếpdọc; finalbatchedresize có1lượt390 đo vẫn1024do viewport chưa layout xong, không dùng mẫu đó làm bằngchứng390; ảnh390và lượtđầu đo375/390 là bằngchứng. Nhãn bảninvalidated đã giữ Tuần49/2026 thay vì gọi nhầm bảnchụpcũ, readerfocus/scrollđúng. Finalreloadconsoleerrors[], stale receiptHTTP404 là kếtquả mongđợi đã kiểm riêng. Tab18đã đóng, viewportreset.

Fixture protocol cuối vẫn5modelcalls(2Web+3DM)/1USERsend sau replay; scope_checked=true và1report_ref. KhôngliveZalo/model trongcaseDM. Fixture **cnb-report-ui-check** đã teardown đủ4containers/3volumes/network, khôngđụngmain/Clinic. Main còn0014tại checkpoint này; bước kếtiếp commit→runner chỉ thêm0015→recreateassistant giữvolumes/phiên→health/Websmoke→pushintegration. KhôngtựbậtgrantDMthật, khôngmergebasereset/forcepush.

Phần còn mở sau slice: DM-to-group có ownerreview đích/nội dung, boundedcase hỏi người cụ thể rồi báo chủ, digest địnhkỳ/researchopt-in, backup/restore/retentiongates. Khônggọi toàn bộ sảnphẩm complete. Recovery dùngcoordinator zalo-integration-2010 vàautomation hiệncó, khôngtạo workertrùng.
## Triển khai0015 hoàn tất — 12/12/2026

Feature **accef73daa917486844c48ece4a0ae187cba06e8** đã commit/push `feat/cnb-assistant`; remote ref được đối chiếu khớp. Main migrationrunner chỉ thêm **0015_calendar_reports.sql**; không chạy lại SQL cũ/checksum. Recreate assistant giữ phiên/volumes, Zalo không recreate. RunningimageId chính xác **c74890b1633046a67d346eb5f610c2ca287e37e8a1616ccca55f59b58ac0cb84**; 74bfa432 ở checkpoint trước là configdigest trong buildlog, không phải imageId dockerinspect. Assistant/Postgres/Zalo healthy, LAN `/health`200/statusok.

Lượt health ngay sau restart kết nối kếtthúc sớm do startup; kiểm lại sau boot đãok. Diagnostic đầu dùng nhầm cột runtime last_started_at/last_ok_at và bị SQLerror; đọc schema rồi dùng last_tick_at/last_error_code: heartbeat reminder còn mới, khônglỗi. Không sửa dữliệu vì chẩnđoán lỗi.

MainWeb LAN vàloopback mởđược trang đăngnhập bản mới, consoleerrors[]; không có phiên đăngnhập còn hiệu lực trongbrowser này nên không claim liveWeb/Model reportUAT lần này, không tự tạo principal/token hoặc đổi mật khẩu. Chức năng authenticated đã có actualAPI/DB/worker + browserfixture vàfakeModel/Zalo tests như checkpoint trên. Server nhận đúng identity_question cho câu cómention userbáo; chưa gửi lại liveAgentTest lượt này (các lần live22:38/00:44 nằm checkpointtrước).

**0 DMgrant thật đang hiệu lực**; khôngtự bật quyền hoặc gửi liveZalo. Người dùng muốn hỏi riêng cần tự bật Thiếtlập trợlý→ChatriêngZalo vớiUID đãxácminh. Fixture đãdọn, tab19đóng, khôngprocess/browser chờ. Finalsuite158/158PASS104.373s; RuffF/I+Docker/TS/VitePASS. Khôngmergebasereset/forcepush, khôngđụngproduction. Chỉ còn package-pormpt-no-commit/ vàskill__pycache__/ làuntrackedđã cótừtrước.

Tiếp theo: boundedpublication từDM sangnhóm córeview đích/nội dung, casehỏi ngườicụthể/báochủ với hạn/budget; recurringdigest/researchopt-in vàbackup/restoregates cònmở. Automation44f0987f-4df6-4ba4-8c33-90be1a96bed9 giữnguyên, coordinatorzalo-integration-2010, khôngtạo workertrùng.
## Heartbeat: thông báo nhóm có chủ duyệt — 12/12/2026

Main0015/b6279cea khỏe, khôngworker/fixture đangchạy; cùngcoordinatorzalo-integration-2010 đãrenew. Bắt đầu slice Z14: DMchủ→draft từ chínhtext hiện tại→chọn nhóm từmappingđãduyệt→preview exactaccount/group/content/audience→ownerWeb xácnhận một lần→durableworker→scoped GROUP route hiệncó. Khôngdùng privateKB/model đểviết lời côngbố, khônggeneric sender hoặcDM-to-staff. Khóa revision/digest/TTL, currentgrant/retention/revoke/source-delete trướcgửi; crash/unknown khôngblind retry. Main/DMgrants thật giữnguyên tới khi tests/build/fixture đạt. Khôngspawnworker/chatkhác.

Đọc lại SECURITY_SPEC, PRODUCT_SPEC, IMPLEMENTATION_PLAN vàASSISTANT_JOURNEYS. Đã đọc AWS officialTransactionalOutbox (HTTP200): ghiintent cùngtransaction, deliveryngoài saucommit + idempotentconsumer; áp dụngtrênPG/connectorhiệncó, khôngthêmframework. UXskill truyvấn confirmationmessages/dialogs: previewnội dung/đích rõ vàtrạngthái queued/sent/unknown táchriêng. Implementation contract: chỉgroup đãlisten/respond+activeproject+retention+shareexpiry, approvalriêng khôngđổi note/allowlist; nội dung chưaduyệt khônggửi. Webedit→previewdigest15phút→xếpgửi thời hạn2phút; DMdraft theo retentiontingốc, Webdraft theo policyproject. Trạngthái gửi bền trướcprovider, khôngtựsendlive. Tests bắtbuộc scope/revision/dedupe/crash/revoke/expiry/wrongthread, UI1920×1080 vàresponsivefixture. Chưa có code/test mớiPASS.
Checkpoint0016WIP: migration/publications.py + literalparser + privateDMdraft/API/UIreview/worker đãviết; service tạo nháp/previewdigest/ownerapproval táchkhỏi groupreplygrant. Queue commit sendingtrướcprovider vàrecover thànhunknown, khôngblindretry. API/tenantowner/targetreadonlyscopes/currentgroupgrant/DMgrant/TTL kiểmtra. Groupreplycooldown đọc cảpublication đểgiữ15giây chung. Baseline158/158PASS99.455s với0016nhưng chưacótestpublicationmới; UIbuild đangthu kếtquả. Mainvẫn0015, taglocal đangcandidate0016: đừngrecreatemaintrướcverification+migration. Tiếp theo testsnew/workerreview vàfixture1920×1080. Khôngliveoutbound hoặcDMgrantthật.
Checkpointpublication: UI/API/workerinitialbuild PASS(d8a49dbf), baseline158PASS99.455s. Thêm12integration+3parsercases: DMliteral→draft/ackprivate, preview/approval/scopedGROUP/dedupe, two workers, revokedgroup/DMsource/retention, stalehash/revision, runtimehealth/TTL, unknown/crash, wrongDMdestination, HTTPauth/extra-fields, shared15secfloodguard. Focusedpublication đangchạy. UIpoll giữformkhôngclobber, reviewpane hiệnaccount/groupID/text/allmembersconsent, queued/provider_sent/unknown riêng; approval chặnkhiruntimekhôngkhỏe. Code sauinitialbuild cầnfinalbuild/UAT. Fixturecnb-publication-ui-check đangkhởitạo; chưalogin/grant/sendthật. Main0015 khôngđổi.
Focusedpublication16tests có1fail: helpergroup_policy đãresetconfig làmworkerdisabled, khôngphải gửi trái phép. Sửa testcase bật lạiflag rồi thêm3caseprojectarchive/revoke giữa stage vàsend/retention giữprovideroutcome; rerun19đangchạy. Initialfull158vẫnPASS99.455s vàUIbuildd8a49dbfPASS; latestbuild382746b7 sau runtimeguard/UIpollfix. Khôngapply0016main. Fixturecnb-publication-ui-check startup vớifakebridge; đangprovisionregistry đúng từđầu, khôngbỏauth hoặc tạoquyềnthật. Cầnfinalfull177/TSbuild/browser+replay/UATteardown trướccommitrollout.
## Publication UAT — 12/12/2026

19 focused tests đạt17.182s trước khi bổ sung trigger hủy queue ngay lúc đổi policy dự án. Full177 và finalbuild đang thu kết quả; test projectarchive đang đổi assertion từ worker canceled sang queue đãcanceled/workeridle đúng theo trigger mới. Main0015 vẫn giữ nguyên.

Browser fixture1920×1080: signed DM tạo một nháp nguyên văn, ack riêng; mở Gửi lên nhóm→đúng account/groupID/project/text; chưa tick thì nút gửi disabled. Tick→sửa lại→previewmới tự bỏconsent, reload vẫn giữ nội dung đãsửa. Duyệt một lần→queued→provider_sent hiển thị đúng; Webdraft tạo/preview/hủy thành công. Nămviewport đã đo sau layout:1920/1920,1425/1440,1265/1280,1009/1024,375/390 không overflow. Screenshot390reviewpane xếp đích rõ, consoleerrors[]. Không giả provider_sent là đã đọc.

Fakeprovider có2deliveries:1USERack,1GROUP(g1) đúng nội dung owner đãsửa; sourceoriginal khác nội dung côngbố như chủreview. Replay callback cùngmessageID khôngtạo nháp/gửi thêm (đangđốichiếu cuối). Một Webdraft canceled còn lại, khôngqueuepending. Đây là connector protocol thật qua fakebridge, không phải liveZalo. Fixture đang schema0016drafttrước bổ sungprojectpolicytrigger; freshdisposable fullsuite kiểmtra draftcuối. Không chạy lại SQL0016 trênfixture haymain. Next thu finaltests/build, schemafixturecuối nếu cần, teardown/commit/rollout.
## Publication: final schema checkpoint

Full trước chạy176tests. Kết quả thực tế là **176 tests,1fail**,121.396s: projectpolicytrigger mới đãhủyqueue trướcworker nênexpectedcanceledphảilàidle. Đãsửaassertđốichiếu rowcanceled vàđangrerun đúng176tests; mọi số177ở WIPtrước chỉlà dựkiến, khôngphảikếtquả. Finalbuild b78bb6126e203f8d1140fca58d3547ba29e13cffca78fb8b4181452d7b2fcafb PASS; RuffF/I+diffcheck đangverify.

Đã thêm riêng function/trigger projectpolicy cuối vào database fixture disposable bằng psql, khôngchạy lại0016 hoặc sửarecord/checksum. Recreate assistant fixture theo imagecuối, giữfakeconnector. Fresh disposable fullsuite tạo schema từtoàn bộSQL0016cuối; fixture dùng cho UAT đãđồngnhất hànhvi và sẽ teardown trướcrolloutmain. KhôngapplySQL lênmain0015. Browsertab20đóng/viewportreset, tiếp theo finalfakecallback vàUIapprove/kiểmtrareplayrồiteardown. Main/Clinic/DMgrantthật giữnguyên.
## Publication: hoàn tất kiểm chứng trước rollout0016

Final full **176/176 PASS117.173s**. Sau full chỉ đổi copy prompt hướng dẫn menu Gửi lên nhóm; focused chat đangthu kếtquả (ghi riêng sau). Focusedpublication **19/19 PASS17.182s** trước triggerprojectpolicycuối; full176 đã kiểmtra triggercuối. Lầnfull trước176 có1assertionfail do queue đãcanceled bởitrigger; đãsửa kiểmtra rowcanceled+workeridle. RuffF/I, diffcheck, Docker/TypeScript/Vite builds PASS. Bảnbuildtrước b78bb612, buildcuối copy prompt đanglấyimageID, khôngdùng configdigest làmimageID.

Final fixture sau đồngnhất triggerprojectpolicy vàrecreateassistant: signed DM mới→1draft/1USERack→Webpreview/approval→1GROUPg1message nguyênvăn, receiptprovider_sent. Cộnghai case UAT:2USER+2GROUP, replay cảmessageID cũ/mới không tăng. Có1Webdraftcanceled,0queued/sending, runtime khônglỗi. Browserconsoleerrors[], tab20/21đóng, viewportreset. Fixturecnb-publication-ui-check đãteardown đủ4containers/3volumes/network. KhôngliveZalo/model, khônggrantthật.

Fileownership leadsequential: migration0016, publicationservice/parser/tests/UI, narrowOwnerDM/jobs/routes/groupcooldown integration vàdocs. Khôngsubagent vìtoolkhôngcungcấp, khôngtạochat/workertrùng. Mainvẫn0015/b6279cea healthy; taglocal làcandidate0016, đừngrecreatemaintrướcmigration. Next commitverifiedsection→runner chỉ thêm0016→recreateassistantgiữphiên/volumes→health/publicationheartbeat/zeroqueue→pushintegration, khôngmergebasereset/forcepush. Sau đó case hỏi người cụ thể/báochủ với expiry/budget/cancel làhạngmục kếtiếp; researchopt-in/digest/backupgates còn mở.
Kiểm chứng cuối: **7/7 chat tests PASS7.022s** sau cập nhật copy hướng dẫn Gửi lên nhóm. Full176/176PASS117.173s xác minh toàn bộ logic/schema; finalDocker/TS/Vite buildimageId **a1b7b87b2715f2063e5527cce79ace1a5a5c7e1327d5c46ca4f3ff9d3936267e** PASS. RuffF/I vàdiffcheckPASS. Không có code chưa kiểm sau đó. Fixture đãdọn,0pendingpublication; mainchưaapply0016trướclúccommit. Chuẩn bịcommit/push trênfeat/cnb-assistant, khôngmergebase. Khôngliveoutbound hoặc cấp quyềnDMthật.
## Đã triển khai thông báo nhóm có chủ duyệt — 12/12/2026

Feature **45f43227ee1abadeea7e75f37fd2e3badb541994** đã commit và push lên `feat/cnb-assistant`, remote ref đối chiếu khớp. Main runner chỉ thêm **0016_reviewed_publications.sql** sau0015, không sửa/chạy lại SQL hoặc checksum cũ. Assistant được recreate với image **a1b7b87b2715f2063e5527cce79ace1a5a5c7e1327d5c46ca4f3ff9d3936267e**, giữ volumes/phiên; không recreate Zalo hoặc đụng Clinic.

LAN /health200/statusok. Publication heartbeat còn mới, last_error_codeNULL; assistant/postgres/zalo healthy. Main có **0 publication records và0 DM grants đang hiệu lực**: không có pending tự gửi, không tạo/cấp quyền/gửi Zalo thật trong heartbeat. Người dùng có thể tự soạn/duyệt từ menu **Gửi lên nhóm**, hoặc bật chat riêng đã xác minh rồi yêu cầu “Nhắc lên nhóm [tên]: [nội dung]” để có nháp. Mỗi lần gửi vẫn cần kiểm tra đích/nội dung và tick xác nhận trên Web; nháp không tự gửi.

Kiểm chứng: **176/176 full PASS117.173s**, **19/19 focused publication PASS17.182s**, **7/7 chat PASS7.022s** sau copy cuối; RuffF/I, diffcheck và Docker/TS/Vite buildPASS. Browser1920×1080 +4viewport PASS, fake signed callback→real DB/worker→scoped GROUP route:2USERack+2GROUP qua hai case duyệt, replay không tăng. Không coi fake provider là live Zalo UAT; chưa xác nhận giao/đọc bởi thành viên. Fixture đã teardown đủ4containers/3volumes/network; tabs20/21 đóng, viewportreset, không có command session hoặc worker test còn chạy. Hai lần testfail và sửa assertion/helperconfig đã ghi ở WIP trước.

Phần tiếp theo: bounded case hỏi một người rồi báo chủ, chọn UID/recipient/purpose đúng và review outbound một lần, budget/expiry/cancel; không tự gửi giao việc cho nhân viên. Digest định kỳ, research opt-in và backup/restore/retention tổng thể còn mở. Không gọi toàn bộ sản phẩm complete. Giữ automation44f0987f-4df6-4ba4-8c33-90be1a96bed9 và leaseownerzalo-integration-2010; đọc checkpoint này trước khi làm tiếp, không tạo worker/chat trùng. Hai untracked cũ (package-pormpt-no-commit/ và skill__pycache__) được giữ nguyên, không stage secrets hoặc .local.
## Bounded case: audit và hợp đồng triển khai — 12/12/2026

Main0016/3192d109 ổn định, workspace sạch ngoài hai untracked cũ; cùng coordinator đã renew, không worker/chat mới. Đã đọc CaseEngine, Cases plugin interface, CodeNode/TurnNode/rules/store và strict connector admission. Case engine hiện có `ctx.register_case`/open/wake và max-age/counters; không dùng TurnNode/Proactive cho CNB vì có thể đi qua generic chat context và gửi chưa review. Mọi outbound tiếp tục qua publication đã duyệt.

Đơn vị kế tiếp chọn **hỏi một người trong nhóm đã được duyệt**, rồi báo kết quả riêng trên Web; đây là bước đầu của bounded question/report, chưa phải DM nhân viên. Lý do: không cần mở mới quyền thu DM ngoài chủ hoặc thay canonical conversation binding giữa nhiều project; giữ strict-admission hiện hữu. Chủ chọn person/UID cùng account với nhóm, nhập câu hỏi, hệ thống tạo publication nháp có mã đối chiếu; chủ vẫn review đích/nội dung/audience một lần ở Web. Chỉ nhận event inbound đúnggroup + UID + mãcase sau provider_sent, replay không tính hai lần. Tin tựnhận hoànthành không xácnhận task; câu trảlời là claim, không đổi fact/task tự động.

Case engine chỉ điều phối CodeNode đọc state canonical của nghiệp vụ (publication, ingress và result riêng), không shadow source/history và không dùng model gửi. Giới hạn1câu hỏi,1reply, hạn theo chủ chọn trong1ngày, cancel/revoke/expiry/unknown dừng rõ, không tự nhắc lại. Kết quả giữ nguồn/event/time và Webcopy, chưa gửi DM thật khi0grant. Gửi/hỏi1to1, hỏi tiếp tựđộng và báo riêngZalo là các gate kếtiếp; không hứa đã có. Tiếp theo triển khai adapter/spec+tests rồi API/UI có hành trình hoạt động, giữmain16 cho tới kiểm chứng xong.
Case engine gate được xác nhận: CodeNode cũng cần cases_enabled của agent, mặc địnhfalse ở main (chưa có recordsettings). Không bypass hoặc tựbật kill-switch. UI theo dõi sẽ hiển thị tình trạng engine và dùng thao tác Web rõ ràng của chủ để bật qua endpoint settings hiện có; riêng plugin flag không tự bật engine. Cần API runtime_for scoped kind để plugin đọc enabled/attached mà không dùng private member hoặc truy cập DBsettings ngoài CNB prefix. Đây là thay đổi hẹp, tương thích ngược trong CaseService/Cases/CaseEngine, không mở outbound.
Đã viết `group_question_case.py`: CodeNode-only spec, state chỉ giữ business id/owner và counters; max_proactive0, age2ngày, poll3000/errors3; literal question có mã đốichiếu và thôngbáo phản hồi được chuyển riêng cho chủ. Thêm narrow public `Cases.runtime/read` và `CaseEngine.runtime_for/read_for`, giữ plugin-kind binding và enginekill-switch. Ba test dùng engine thật/InMemoryStore kiểmtra wait→done, globaloff, deadline và không có Proactive.send_to; đang chạy. Chưa register hoặc bật flag trênmain, chưa có migration17/outbound mới. API/settings chuẩn `/v1/admin/settings` sẽ được UI dùng chỉ sau thao tác chủ rõ ràng.
Focused engine adapter3tests lầnđầu có2errors do Python cwd của migratecontainer trỏ package agent_app trongimagecũ, dù plugin đượcmount từworkspace. Khôngphảitest đãđọc core mới. Đổi lệnh sang `run -w /workspace` cùngPYTHONPATH workspace để import đúng CaseEngine/host mới; rerun đangthu kếtquả. Coremethods được format riêng để tránh đổi cả sharedfile. Từslice này, mọi test core phải dùngcwdworkspace hoặc imageđãbuildchứa coremới. Main16 khôngđổi.
Ba adaptertests PASS0.005s với cwdworkspace. Build41be92de đãPASS; full179đangthu cuối. Review bổsung: read_for phải lọc **stored plugin** chứ không chỉkind (CaseRecord không chứaplugin, kindcóthểđượcdùnglạisauđổiplugin). Thêm CaseStore.get_for cho cảMemory/Postgres vớiplugin+kind+tenant/agent vàtest closedrecord của plugin khác. Không thay oldget/admin hoặc semanticskill-switch. Focused4mới đangverify; baselinefull/buildtrước bổsung này chưaphảifinal.
Thêm test PostgreSQL corestore trên database disposable riêng, áp dụng corecases.sql/pending.sql vào stubsettings; khôngchạm database live. Xác minh restart vẫn đọc được record, closedstate đọc được quaCases.read, wrongplugin/kindreuse/tenant/agent bịchặn, CodeNode khôngProactive. Focused engine/store5tests đangchạy. Không có bản code backendcase nào đã wire UI hoặc capture/send mới;main16 giữnguyên. Hoàn thiện foundationcoherentunit trước tiếp tục businessAPI/enginecoordinator.
Baseline full179/179PASS120.114s trước get_for storedplugin hardening; build41be92de PASS. Test PostgreSQL mới lầnđầu fail do fixture cố dùng CaseStore.open để insert statusdone, trong khi open chỉ ghi các trường cho case mới và DBđòiend_reason cho closed. Sửa test dùng open→save(done) theo API đúng, không sửa production semantics. Focused5 đangrerun; các database test luôn cleanup. Main16 khôngđổi, khôngcase/permission/outbound mới.
## Foundation bounded case verified — 12/12/2026

Nền tảng CodeNode-only và API Cases.runtime/read đã kiểm chứng: full **181/181 PASS,118.056s**, focused engine/Postgres **5/5 PASS,0.758s**. Docker/TypeScript/Vite build exit0, image **6ab3b031ef40f785e01829e86cc79277cf58b649d0110a6ac31dc186f10bfc20**; RuffF/I và diffcheckPASS ở checkpoint trước. Postgres test chứng minh stored-plugin/kind/tenant/agent isolation và đọc closed record sau restart. State chỉ giữ business ID/owner/counters, max_proactive0, không gửi qua generic engine. Chưa đăng ký case hoặc thêm nghiệp vụ/API/UI/migration0017; đây chỉ là nền tảng, không gọi hành trình hoàn thiện. Main vẫn0016/a1b7b87b healthy; không live outbound, không bật cases_enabled hoặc DM grants. Tiếp tục service lưu câu hỏi/publication/reply và luồng Web sau commit đơn vị này.

## Bounded group question WIP — 12/12/2026

Foundation commit e508447a đã lưu. Draft0017/service/CodeNode coordinator/API và màn Hỏi & theo dõi đang kiểm chứng; chỉ synthetic/Postgres, main vẫn0016. Hành trình chọn UID cùng account → publication nháp có mã → chủ duyệt nguyên văn → một phản hồi đúng UID/group/thời hạn → nguồn riêng, không tự xác nhận task/fact. Global cases_enabled chưa bật trên main; không tự cấp DM hoặc gửi live. Newfocused **9/9 PASS20.737s** sau sửa expectedHTTP401 (routehiệnhữu trả401choCHAT-only; khôngsửaquyềnproduction). InitialDocker/TS/Vite buildPASSc51c4e17 trước integrationUI/refinement cuối, không phải final. Các lệnh lint đầu không chạy do runtime venv thiếuruff/pip vàuv scratchkhôngcóPATH; đã chạyruff qua/usr/local Python trongcontainer ephemeral, F/I sửa3imports/format3files. Không cài gì lênhost. Đang thêm restart-afterdeadline/retention vàbrowserfixture1920×1080; chưaclaimslicehoànthiện hoặcrollout.

## Bounded question slice verified — 12/12/2026

Full **195/195 PASS157.774s**, focused question **14/14 PASS33.958s**; trước hardening cuối full194/194PASS159.142s. RuffF/I finalPASS, diffcheckPASS. Docker/TypeScript/Vite finalbuild exit0 image **04b20fd68b9bffc3783752d68e0cebd594351abb2d14a5cd47176beff0147f7f**. Thêm check cancellation commit giữa validate và publicationlock, khôngprovidercall; identityFORSHAREgiữquyền qua call. API/UI/DB/CaseEngine chạy thật trênfixturedisposable; Zalo/modelngoài giảlập, khônglive.

Browser1920×1080: bậtglobalbằngWeb→chọnnhóm→tảingười/UIDcùngaccount→nháp→consenttick→đểnháp→reloadgiữnguyên→previewmớibỏconsent→duyệt→1GROUPg1→signedobservedreply→answered→nguyênvăn/UID/timestamps→reloadgiữkếtquả. Bảnreviewcuối hiệnrõUID/hạn. Câu thứhai tạo/preview/hủyquaWeb→canceled, khôngsend. Replaycùngsựkiệngiữ1delivery; DB2enginecasesđềudone/proactive_sent0,1answered+1canceled; statechỉbusinessID/owner/counters, runtimeerrorNULL. KhôngfakeDM hoặcgrantmain.

Responsive đãđo sau layout:1920×1080(document1905),1440×900(1425),1280×720(1265),1024×768(1009),390×844(375), khôngoverflow. Đo1024lầnđầuquánhanhtrảviewport1280cũ; đãđolạisaukhiAXcậpnhật, khôngdùngsốđocũ. Screenshotmobile/Desktopvàconsoleerrors[]; viewportreset/tab22đóng. Fixturecnb-question-ui-checkđãteardown3containers/3volumes/network, khôngworkertrùng. SeedlầnđầuchạytrướcfakeZalostartupbịconnectionrefusedsaukhiđãtạooperator/project/person; sửahelperidempotentlogin/reusevàrerunđạt, khôngmaincredentials.

Maintrướclocalrolloutvẫn0016/a1b7b87b healthy;0DMgrantactive,0publicationrecords/queues,cases_enabledfalse. Kiểmtracodecontaineridentity_question('@…bạnlàai') nhậnđúng; live22:38/00:44 làbằngchứngởcheckpointtrước, khônggửimớiAgentTestlượt này. Chuẩnbịcommitverifiedslice→runnerchỉthêm0017→recreateassistantgiữvolumes/phiên→health+countsgate→pushintegration. Khôngmergebase/forcepush, khôngtựbậtglobalcases/DMconsent. CậpnhậtASSISTANT_JOURNEYS/E2E_CASES/READMEoperator; hạnchếhỏitiếp,DMnhânviên,báokếtquảZaloriêng,digest/research/backupgatevẫnmở.

## Đã triển khai local và đẩy Git — 12/12/2026

Nền tảng case `e508447a` và hành trình Hỏi & theo dõi `82b4f53292f43a5a269ef9142a6c7160937286ae` đã push lên `feat/cnb-assistant`; ref remote đối chiếu khớp. Runner chỉ thêm `0017_group_questions.sql`. Assistant hiện chạy đúng image `04b20fd68b9bffc3783752d68e0cebd594351abb2d14a5cd47176beff0147f7f`; giữ nguyên volumes và phiên Zalo, không recreate connector hoặc truy cập Clinic. LAN `/health` trả200/statusok, cả ba service healthy. Nhịp question coordinator mới dưới30giây, không lỗi. Main có0group questions,0publication records/queue và0DM grants đang hiệu lực; global cases_enabled vẫn false. Không tạo quyền hoặc gửi tin Zalo thật trong lượt này.

Mở `http://192.168.100.188:8091/ui/web/#/p/cnb_assistant/questions` → Bật bộ theo dõi bằng thao tác chủ → chọn nhóm và UID đã xác minh → câu hỏi/hạn → xem bản duyệt → xác nhận audience → gửi một lần → Đọc phản hồi có nguồn. Người được hỏi bắt đầu tin bằng mã đối chiếu của câu hỏi. Cấu hình chat Zalo riêng vẫn ở Thiết lập trợ lý và cần chủ tự bật quyền; chưa được bật thay người dùng. Câu giới thiệu AgentTest đã có hotfix/live evidence ở checkpoint trước; lần này kiểm tra trực tiếp code trong main nhận đúng mẫu có mention, không gửi lại live.

Kiểm chứng cuối: **195/195 PASS157.774s**, focused **14/14 PASS33.958s**, Ruff F/I, Docker/TypeScript/Vite build và diffcheck đạt. Browser1920×1080 và bốn kích thước khác đã kiểm; signed callback → PostgreSQL/CaseEngine thật → scoped GROUP route → fake provider chỉ1tin; replay giữ nguyên. Kết quả riêng có nguồn, hủy nháp qua Web hoạt động. Đây là fake connector UAT, chưa chứng nhận live Zalo của tính năng hỏi mới. Fixture đã dọn đủ containers/volumes/network, tab22 đóng và viewport reset; không có command session còn chạy. Chỉ hai untracked cũ package-pormpt-no-commit và skill cache được giữ nguyên.

Phần kế tiếp theo ASSISTANT_JOURNEYS: báo kết quả riêng qua Zalo khi có grant do chủ bật, hỏi tiếp với giới hạn và duyệt phù hợp, digest định kỳ, research opt-in và các gate backup/restore/retention toàn bộ. Không gọi toàn bộ sản phẩm complete. Automation44f0987f-4df6-4ba4-8c33-90be1a96bed9 còn hữu ích; không tạo automation/chat/worker trùng. Điểm khôi phục là main0017; không chạy lại SQL cũ, không downgrade hoặc tự bật quyền. Kết thúc đơn vị an toàn và release lease; lần tiếp theo acquire/renew trước khi sửa.

## WIP: báo kết quả riêng cho chủ — 12/12/2026

Coordinator đã acquire lease zalo-integration-2010; main0017/aaa9f909 khỏe, không worker/chat mới. Đã đọc lại PRODUCT_SPEC/SECURITY_SPEC/IMPLEMENTATION_PLAN, OwnerAccess, ReminderWorker và connector owner-dm-reply. Thiết kế: tùy chọn theo từng câu hỏi, mặc định chỉ Web; chọn Zalo cần UID chủ đã xác minh cùng account, DM grant có hiệu lực qua hạn chờ+15phút. Báo trả lời là trích dẫn có nguồn/chưa xác minh hoặc báo hết hạn chỉ khi provider đã nhận câu hỏi; không model, không tự hỏi tiếp hoặc xác nhận task.

Draft0018 thêm outbox metadata/source references, không chép raw reply. Stage commit sending trước network; interruption thànhunknown không retry. Recheck group/project/recipient/source/owner grant revision và retention tại delivery; chỉ dùng /owner-dm-reply, không generic/group route. Đang nối UI/kiểm thử; chưa gọi tính năng hoàn thiện, chưa build/apply18/main hoặc bật quyền thật. Ruff F/I và format backend ban đầu đạt. Baseline14 group question đang chạy sau refactor result_on, chưa claimPASS.

## Kiểm chứng báo riêng đang tiếp tục — 12/12/2026

Focused owner result15/15PASS51.499s; baseline group question14/14PASS32.683s sau refactor result_on. InitialDocker/TS/Vite build b24c70b5 PASS. Đã thêm UI chọn Web/Zalo, tải UID chủ cùng account, kiểm tra hạn, bản duyệt hiện nơi nhận riêng và nút tắt báo Zalo giữ theo dõi Web; màn giữ defaultWeb. Thêm5case hardening: grant đổi trước group approval cần explicit fallbackWeb, renewedrevision không hồi intent cũ, sourceđổi/globaloff/grouprevoke giữa stage/send đều chặn. Full215 đang chạy trên snapshot trước refinementretention cuối; chưa claim finalPASS.

Review bổ sung: private route phải có cả grant và thời hạn lưu vượt deadline15phút; nếu DM feature tắt không hiển thị route. Thêm test cho hai trường hợp và đang rebuild snapshot cuối. Đã truy cập tài liệu official PostgreSQL17 explicit-locking HTTP200; dùng row-share cho authority/source qua provider call và durable marker/outbox/advisory lock hiện hữu, không thêm framework. Main vẫn0017, không autoenable cases hoặc DM/grant/live gửi.

## Snapshot kiểm chứng private result — 12/12/2026

Full215/215PASS219.581s trên snapshot trước refinement DM-feature/retention cuối. Focused21 và full216 cuối đang chạy, chưa đánh dấu PASS. FinalDocker/TS/Vite build exit0 image1f1b4941f97ac8de7555b14113a8aaf90d0c18fd164ea79df665b2c04d8f777c; RuffF/I đạt. Fixture cnb-result-ui-check riêng8092 đã áp0001–0018, Web/DB healthy; seed khởi tạo operator/project/identity thành công nhưng gọi fake connector trước ready bịconnectionrefused. Helper idempotent, đang kiểm ready rồi chạy lại, không đụngmain. Browser UAT sẽ kiểm0grant→hướng dẫn bật riêng→chọnUID→review→1GROUP→reply→1USER report→replay/cancel, không giảlập thành live Zalo.

## UAT báo riêng đang chạy — 12/12/2026

Focused21/21PASS48.894s sau DM feature/retention guard; full215PASS219.581s trước guardcuối, full216 đang thu. Browserfixture8092/0018: defaultWeb; chọnZalokhi0grant→khôngcóUID/nútcreatebịchặn→linkThiếtlậptrợlýđúng→UIDchủđãtải→bật7ngày/30ngàylưutrênfixture→backHỏi&theodõi→UIDchủtựtảiđúng→TảilạiUIDgiữngười/câuhỏi→previewhiệnđíchprivate/côngkhaitáchriêng→duyệt1câuhỏi. Đanginjectsignedobservedreplyvàkiểm1USERreport. Khôngbậtgrantmain, khôngliveZalo. Mọiapp/DB/worker/destinationroutingtrongfixturelàthật, chỉconnectorbridgeproviderlàfake.

## Đã xong UAT private report; đang chốt timestamp — 12/12/2026

Full216/216PASS222.007s, focused21/21PASS48.894s; initialfull215PASS219.581s. Browser1920×1080:0grant→hướngdẫnđúng→chủbậtgrantfixture7ngày/lưu30→tảiUIDđúng→refreshgiữngười/câuhỏi→reviewhiệnUIDchủvàđíchnhóm→duyệt→1GROUPg1→signedobservedreply→1USERsynthetic-owner report. Report ghi claim/chưa kiểm chứng, trích nguyên văn và hướng dẫn Web. Reload hiển thị actualprovider_sent/time và Đọc nguồn hoạt động. Replay giữ2deliveries(1GROUP+1USER). Câu2 tắt báo riêng→statuscanceled, questionvẫnpending/reviewchỉWeb→hủyquestion,0queue. DB2casesdone/proactive0; receipt1provider_sent+1canceled, khôngcopyrawreply.

Nămviewport khôngoverflow:1920×1080document1905,1440×9001425,1280×7201265,1024×7681009,390×844375. Screenshotdesktop/mobileđãxem, consoleerrors[]; viewportreset/tab23đóng. Fixturecnb-result-ui-checkđãteardown3containers/3volumes/network. KhôngliveZalo hoặcgrantmain.

Review cuối chỉnh label “Nhận phản hồi lúc” dùng received_at, tách rõ source_at; thêm testcase có nguồn và giờ tiếp nhận lệch5phút. Build cuối8abbe0901643b62d97f1f8c6ce0f5a084b8e278c2f360614ecb117b9cbbcd48a đang thu exitcode, full217 đang chạy; chưa claim finalPASS. Không còn sửa khác. Main vẫn0017/aaa9f909 trước commit/runner18. Next chỉ chốt checks→commit→apply18/recreateassistant→health/counts/push, không tự bật quyền.

## Private owner result: kiểm chứng hoàn tất — 12/12/2026

Full cuối **217/217 PASS229.828s**, bao gồm testcase phân biệt source_at và received_at lệch5phút. Focused trước refinement timestamp **21/21 PASS48.894s**; full216/216PASS222.007s trước refinement này. Docker/TypeScript/Vite build cuối exit0, image **8abbe0901643b62d97f1f8c6ce0f5a084b8e278c2f360614ecb117b9cbbcd48a**. Ruff F/I và diffcheck đạt. Không còn source code chưa kiểm chứng sau build/full cuối.

Hành trình Web và signed connector protocol đã đạt trên fixture: chưa có grant thì chỉ Web và hướng dẫn đúng chỗ bật; bật grant synthetic qua Web, chọn UID chủ cùng account; review tách nhóm/người hỏi và nơi nhận riêng;1GROUP câu hỏi→1observed reply→1USER báo riêng đúng chủ, claim có nguồn và giờ nhận. Reload giữ trạng thái provider_sent và nguồn. Replay không tăng2deliveries. Tắt báo Zalo của câu2 giữ question/reviewWeb, rồi hủy question; không gửi thêm,0pendingpublication. Browser1920×1080 và1440×900/1280×720/1024×768/390×844 không overflow, console errors rỗng. Tab23 đóng, viewport reset. Fixture3containers/3volumes/network đã dọn; không có command session hoặc worker thử còn chạy.

Main trước rollout vẫn0017/aaa9f909, healthy;0DMgrantactive,0question,0publicationqueue, cases_enabledfalse. Không bật quyền hoặc gửi Zalo thật trong lượt này. Bản mới cần runner chỉ thêm0018 rồi recreate assistant giữ volumes/phiên, kiểm tra heartbeat/counts và push integration. Không merge base/forcepush. Chức năng mới tùy chọn từng câu hỏi, mặc địnhWeb, chặn route/source/grant/retention thay đổi, không retryunknown, không tự hoàn tất việc. Đã cập nhật E2E_CASES/ASSISTANT_JOURNEYS/operator README; digest kế tiếp còn là kế hoạch, research/backup gates chưa hoàn thành.

## Đã triển khai báo kết quả riêng — 12/12/2026

Feature **45b8e9824e012ec889d49e47e06eb7adb92a8af5** đã push lên feat/cnb-assistant và đối chiếu remote ref khớp. Runner chỉ thêm **0018_question_result_delivery.sql**. Main chạy image **8abbe0901643b62d97f1f8c6ce0f5a084b8e278c2f360614ecb117b9cbbcd48a**; giữ volumes, secret key và phiên Zalo, không recreate connector hoặc truy cập Clinic. LAN /health200/statusok, cả3service healthy; heartbeat question coordinator dưới30giây, không lỗi. Main có0delivery intents,0DM grants active,0group questions,0publication queue; cases_enabled vẫnfalse. Không bật quyền hoặc gửi Zalo thật trong lượt này.

Trong **Hỏi & theo dõi**, trước khi tạo câu hỏi, chủ có thể chọn **Nhận kết quả riêng qua → Chat Zalo riêng của bạn + lưu Web**. UID chủ được tải từ quyền riêng đã bật trong Thiết lập trợ lý, cùng account nhóm. Mặc định chỉWeb. Bản duyệt hiển thị rõ cả đích hỏi công khai và nơi nhận riêng. Kết quả là claim có nguồn, không tự hoàn tất việc. Nút tắt báo Zalo giữ theo dõi Web. Unknown không retry, quá15phút sau khi sẵn sàng không gửi bù; nguồn/grant/revision/retention đổi sẽ chặn. Report dùng giờ server nhận, phân biệt giờ nguồn trong bản gốc trên Web.

Kiểm chứng cuối: **217/217 PASS229.828s**, Docker/TypeScript/Vite build và RuffF/I/diffcheck đạt. Browser1920×1080+4kích thước khôngoverflow; protocol thật với fake bridge:1GROUP câu hỏi,1USER báo đúng chủ, replay không tăng. Reload/đọc nguồn/tắt báo riêng và hủy question đã kiểm bằng UI. Đây là synthetic external UAT, chưa nghiệm thu báo riêng trên tài khoản Zalo thật. Fixture đã dọn3containers/3volumes/network, tab23 đóng, viewport reset; không có command session hoặc worker thử đang chạy. Hai untracked cũ được giữ nguyên.

Checkpoint tiếp theo là main0018; không chạy lại SQL cũ hoặc downgrade. Kế hoạch digest định kỳ đã ghi rõ trong ASSISTANT_JOURNEYS, chưa triển khai: lịch opt-in, project/timezone/UID, occurrence dedupe, report nguồn/retention, missed window/revoke/restart và UI lịch sử thật. Research opt-in và backup/restore/retention toàn bộ vẫn còn gate. Automation44f0987f-4df6-4ba4-8c33-90be1a96bed9 tiếp tục hữu ích; không tạo trùng. Release lease sau checkpoint này; lần tiếp theo acquire trước khi làm việc.

## WIP: hợp đồng digest định kỳ — 12/12/2026

Lease zalo-integration-2010 đã acquire; main0018/257dca1b, workspace chỉ có hai untracked cũ. Đang audit ReportService/period resolver/authority/outbox/UI. Scope đơn vị: lịch do chủ bật, tối đa3lịch active và1–4dự án/lịch, cadence ngày hoặc tuần, giờ/múi giờ rõ; loại report snapshot/ngày/tuần/tháng, kỳ hiện tại/trước theo múi giờ từng dự án. Mặc định tắt/chỉWeb; Zalo cần verified owner/grant còn hiệu lực, quiet hours và thời hạn gửi bù15phút. Không group/customer commands hoặc tự cấp quyền.

Thiết kế giữ canonical ReportService, mỗi occurrence có khóa riêng theo schedule revision+UTCslot và reference các report có nguồn; không nhân bản body trong outbox. Cần storage namespace scheduled cho artifact từng occurrence để không ghi đè report thủ công/lịch sử ngày khác, kèm retain_until/digest_run FK và reserved-prefix guard ở shared report API. Generation restart có giới hạn3attempt, network sending bền→unknown không retry. Dừng/sửa lịch hủy pending cũ, không hồi occurrence; lỗi quyền/scope dừng để chủ xem. Preview-run chỉ tạo bản Web thật, không gửi, idempotent và có budget.

Scheduler dùng zoneinfo, giờ DST không tồn tại bỏ qua, giờ lặp chọnfold0 một lần. Recovery chỉ xét slot mới nhất, ghi missed/gap cho cũ để tránh catch-up storm. UI có preview3lần kế tiếp, grant/UID, start/stop/edit, preview thật, actualhistory/read report/source/work. Digest chưa có code/API/UI/schema mới, không gọi complete hoặc applymain. Trước hết triển khai pure scheduling helper/tests coherent, rồi dịch vụ/ReportService security, UI và PostgreSQL/worker/connector/browser fixture.

## Nền lịch đã kiểm chứng — 12/12/2026

Pure digest_calendar helper đạt **6/6 tests PASS0.007s**: ngày/tuần theo local date, next strict/last inclusive, DSTgap bỏ ngày, DSTfold chỉ lần đầu, quiet qua nửa đêm và input limits. RuffF/I/format đạt. Đã đọc official Python zoneinfo HTTP200, xác nhận fold0 dùng offset trước transition; không thêm scheduler/framework. Module chưa wire vào runtime, main0018 không đổi. Commit coherent này trước schema/service/UI; không gọi digest hoàn thiện.
