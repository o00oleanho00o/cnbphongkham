# Test report CNB Assistant

Base `3d37741d1bf45bdeb8f53c937a4bc09af6bf5d8b`, branch `feat/cnb-assistant`. Ngày 11/12/2026, Asia/Ho_Chi_Minh.

| Check | Kết quả thực tế |
|---|---|
| Baseline `docker run --rm -e PYTHONPYCACHEPREFIX=/tmp/pycache pema-agent-agent:local python -m compileall -q /app/backend/apps/agent/agent_app /app/backend/apps/agent/plugins` | exit 0 |
| Baseline `docker run --rm pema-agent-agent:local python -m unittest discover -v` | 0 tests; NO TESTS RAN; chưa có regression coverage |
| Clinic `docker compose ps` | các service hiện running/healthy; không restart |
| Live Zalo / QR / gửi tin / provider delivery | NOT RUN — cần operator UAT |

R0.1: IN PROGRESS. Chưa release-ready. Không có test count nào được suy diễn từ build hoặc healthcheck.

## Foundation checkpoint

- CNB standalone compose build/migrate/start: exit 0; assistant `http://localhost:8091/health` trả status ok, setup cần owner (`needs_setup=true`). PostgreSQL không publish port.
- Shared image UI build: knowledge, skills, conversations, jev, connectors, cnb_assistant, web đều build thành công; TypeScript check đi kèm từng UI. Lần build đầu phát hiện component `Alert` không tồn tại; sửa dùng `Notice` của SDK rồi build qua.
- Isolated PostgreSQL integration command: `docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml run --rm --no-deps -e PYTHONPATH=/workspace/pema-agent/backend/apps/agent/plugins:/workspace/pema-agent/backend/apps/agent -v "${PWD}:/workspace:ro" migrate python -m unittest discover -s /workspace/pema-agent/backend/apps/agent/plugins/cnb_assistant/tests -p 'test*.py' -v`.
- Lần đầu: 10 tests, 8 pass + 2 errors do nullable PostgreSQL parameter chưa cast. Sửa query bằng CAST text. Chạy lại: **10 tests PASS**, 9.653s. Test DB sinh `cnb_test_<uuid>` trong instance CNB, cleanup sau suite, không dùng Clinic.
- Coverage: 100 accepted synthetic observations + inbound replay cùng message; readback bằng service object mới; unknown group/DM và listen=false không lưu; tenant mismatch; customer deny owner reads; owner scope field forgery bị 422; stale project revision 409; source hash dedupe/private default; owner task confirmation guard; live response bật bị chặn.
- Readback test chứng minh DB persistence, chưa thay thế crash process/restart fault injection. Strict connector capture và standalone connector QR/JWKS vẫn chưa xong nên R0.1 PARTIAL.

Callback regression added: required receiver missing fails closed; legacy default remains old dispatch; signed observed callback returns failure when persistence raises; invalid HMAC never reaches persistence. Full suite after these tests: **14/14 PASS**, 9.299s. Ruff F/I checks auto-fixed 3 issues, formatter applied; no claim of full strict lint yet. Compose rebuild/restart CNB after those fixes succeeded; Clinic was not restarted.

## Memory/work backend checkpoint

Isolated PostgreSQL suite with migration 0002: **17/17 PASS**, 10.497s. Includes typed fact proposal → owner confirmation + revision history, evidence-backed task → reported_done → owner completed, explicit identity ownership confirmation gate, and prior 14 ingress/security tests. No live model or Zalo calls.

The first UI build after Context Studio changes failed TypeScript's empty-array inference in no-project branch. Fixed with explicit Source[]/Fact[] locals. Rerun build result recorded at next checkpoint. R0.2/R0.3 remain PARTIAL pending usable UI flows, extraction/runtime and remaining gates.

Project scope correction: UI is split into project-selected tabs instead of silently selecting the first project. The Work API now accepts project_id as an explicit owner-authorized filter. A separate compose project `cnb-assistant-ui-check` at localhost:8092 is used for synthetic browser verification; it has separate volumes and will be removed after evidence capture. Main CNB owner setup at :8091 is preserved.

## UI verification (synthetic instance :8092)

- Build after tab split passed TypeScript + Vite for CNB and existing plugin UIs; standalone migrated and restarted successfully.
- Browser actual workflow: first-owner setup with synthetic test identity → CNB navigation → create project → Context Studio paste/save transcript → select source → original two lines shown → Memory proposal with exact quote → owner confirmation shown as confirmed → Work create task → reported_done shown as “Báo xong · chờ duyệt” → separate owner confirmation shown as “Đã xác nhận xong”.
- No browser error logs were observed (`dev.logs(error)` returned empty). Screenshots of actual Memory and Work states were visually inspected in the chat tool output. No screenshot file was exported to the repository; responsive viewport matrix remains NOT RUN.
- The :8092 stack and its synthetic volumes are removed after this check. Main :8091 still requires owner setup; no default login was created there.
- This is manual browser verification, not an automated browser-test count. It does not validate Zalo, LLM extraction, file upload, full pagination, backup or customer-facing retrieval.

## Additional security checks

CNB integration suite after deletion/correction/filter gates: **21/21 PASS**, 11.517s. Source deletion removes fact history, derived tasks and their inbox entries; fabricated quote/cross-project source read is rejected; duplicate extraction cannot overwrite owner correction; task filter and group/DM type mismatch fail closed.

Connector opt-in strict admission added: `STRICT_ADMISSION=true` forces explicit listen DM/group lists before contacts, receipts, observer or outbox receive the body; legacy default unchanged. Synthetic connector suite: **5/5 PASS**, 0.008s, including absent/provider timestamp handling. No live Zalo call.

Standalone auth adapter + full CNB suite: **25/25 PASS**, 11.173s. The extra test verifies an Ed25519 CNB owner token with the actual independent Zalo connector verifier using a synthetic JWKS transport. Customer/group owner token issuance is denied, JWT lifetime is 60 seconds, and public JWKS contains no private key. `--profile connector config --quiet` succeeds. The connector profile has not been started, and no QR/live account action was performed.

After adding connector BFF routes and profile config, CNB image rebuild/migration smoke completed successfully. Assistant is healthy and `/health` returns `{"status":"ok"}`. No Clinic container was changed.

## Intake checkpoint

Clear-request intake and completion-claim tests passed with the prior suite: **27/27 PASS**, 13.394s before migration 0003, then 27/27 PASS, 12.471s after adding exact duplicate evidence. Intake is deterministic marker parsing, not an LLM extraction claim. Owner-run bounded batch only; background scheduling/failure recovery is still pending. Added tests for distinct repeated events, retention-policy admission and revision-checked internal request decisions; results pending collection.

Latest full CNB integration suite: **32/32 PASS**, 14.141s. It includes exact repeated-request evidence without duplicate work, retention admission, revision-checked request decisions, scoped owner chat tool allowlists and customer denial. UI Action Inbox and AI Chat build verification remains pending after the latest source additions.

Latest UI build after Action Inbox/AI Chat sources: Docker `agent.Dockerfile` completed successfully; CNB plugin noEmit/Vite output was produced (`client.js` 16.27 kB, `ui.css` 4.08 kB) and existing plugin/UI builds passed. CNB was recreated and migration service exited 0. No responsive browser run was repeated after the new tabs.

## Private report checkpoint — 11/12/2026

- Full CNB command above: **36/36 PASS, 17.638s**, with migrations 0001–0004 loaded from sorted SQL files in a disposable CNB database. Four new scenarios: concurrent same-period generation dedupes; different project/customer cannot read; task change invalidates and regenerates revision; source deletion physically clears snapshot body; newly added work and project archive invalidate.
- Shared Docker build + compose migrate/start exit 0; CNB TypeScript/Vite outputs `client.js` 19.13 kB, `ui.css` 4.26 kB. Existing plugin UI builds pass. `/health` returns `{"status":"ok"}`. Browser Reports/responsive verification NOT RUN yet.
- Ruff F/I + formatter via temporary `ghcr.io/astral-sh/uv:python3.12-bookworm-slim` container: 1 import issue fixed, 0 remaining; 3 files formatted. Initial attempt inside runtime image failed (`uv: not found`); no host dependency installed. Incorrect smoke URL `/v1/auth/status` returned 404; it is not an authentication test or application failure.
- No live model, QR, Zalo, publication or external delivery was exercised. ScriptedModel coverage proves tool registration/scoping, not provider answer quality. Source/fact/task history tests are real PostgreSQL integration; connector transports remain mocked.

## Channels and identity checkpoint — 11/12/2026

- Integration command after Channels/Identity changes: **41/41 PASS, 23.775s**. Added tests for revision-checked conversation pause/resume, retention/archive fail-closed capture, connector allowlist derivation by account mapping, identity namespace rebinding, identity revoke, and HTTP connector route authorization/derived policy.
- One intermediate run had **37 tests with 1 error** because an identity fixture omitted the service default for `is_owner`; the service was hardened to default false and the complete suite was rerun to 41/41 PASS.
- `docker build --target ui` initially caught four TypeScript strictness issues in new Channels/Identity UI; fixed optional QR access and used the existing `api.del`. Full `agent.Dockerfile` rebuild then passed: CNB UI `client.js` 28.64 kB, `ui.css` 4.84 kB, all existing plugin builds passed.
- Channels UI creates personal Zalo account through the authenticated BFF, shows connector-offline/error state, operator-only QR controls, and maps project conversations with listen off by default. Identity UI links `(provider, account, external_id)` to a person, requires explicit owner confirmation for owner identity, and supports revision-checked revoke. No live connector profile, QR scan, external send or browser UAT was run.
- Follow-up retention revoke regression was added after the 41/41 result: it checks that removing `retention_days` blocks new capture, moves already-persisted pending events to review without deriving tasks, and removes the connector allowlist. Full suite result: **42/42 PASS, 26.507s**.
- A new disposable `cnb-assistant-ui-check` stack at :8092 was created with separate random DB/app secrets, network and volumes for browser verification. Main CNB :8091 remains `needs_setup=true`. First fixture env generation failed Compose interpolation; no service started from that attempt. Its unused `.local` env remains ignored; a computed-path cleanup command was rejected by execution policy and was not retried.
- Browser verification on the disposable stack: synthetic owner setup → project → Channels page → connector-offline error is visible without blocking project mapping → map conversation defaults to listen off → owner toggles listen on/off with revision 2/3 → People creates synthetic record, links a stakeholder identity, then revokes it → Reports creates a private report, a new task marks it invalidated, and “Tạo lại” produces revision 2. Console error log was empty. Required matrix found a shell overflow at 1024×768 (fixed by `min-w-0` on the shared Web `<main>` plus wrapping CNB forms); 1920×1020, 1440×900, 1280×720 and 390×844 had no document overflow. The 1024×768 result must be rerun after the rebuild before marking the matrix pass.
- Final rebuilt UI result: **Reports, Channels, People passed document-overflow checks at all 5 viewports**, including 1024×768. Existing fixture report readback survived image restart. Owner identity submit remains disabled until the separate ownership confirmation checkbox is checked. Console error log remained empty. Actual screenshots at 1440×900 and 390×844 were visually inspected in tool output; no screenshot files were exported into the repository. This is manual browser evidence, not 15 new automated test cases, and does not cover live QR, contact discovery, customer delivery or all other pages.
- Teardown completed for the specifically named `cnb-assistant-ui-check` project, including all three containers, both fixture volumes and its network. Main :8091 restarted with the final image and returned health OK / `needs_setup=true`; Clinic containers remained unchanged. Two temporary fixture env files stay under ignored `.local/cnb-assistant/`; command approval review rejected cleanup, so no claim of file deletion. Their disposable databases no longer exist.

## Bounded processing checkpoint — 11/12/2026

- Initial full CNB integration suite after migration 0005 and retry worker: **50/50 PASS, 28.420s**. It covers savepoint rollback, retry scheduling, poison-event isolation, three-attempt dead-letter, owner retry with revision/scope/policy checks, cancellation recovery, durable pause/resume, lock-based overlap prevention, redacted worker failure, event activity pagination and raw-body omission.
- Follow-up full result with opt-in job registration, batch bound and Activity/settings HTTP authorization/revision checks: **51/51 PASS, 28.607s**. UI TypeScript/Vite and full Docker image build passed (`client.js` 35.06 kB, `ui.css` 4.97 kB). Migration 0005 is being applied once to the existing local CNB instance; older migrations remain recorded and are not reapplied. Activity browser UAT is still pending. No production deployment.
- Migration command `docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml run --rm --no-deps migrate agent db migrate-plugins` returned only `cnb_assistant: ran 0005_ingress_recovery.sql` plus runtime-role table grants. Main assistant was recreated without rerunning the migration service. `/health` returned OK; querying through the runtime role found a real `cnb_processing_state` heartbeat with `paused=false,last_error_code=NULL`. Main owner setup remains untouched. Fresh disposable :8092 is being used for Activity/restart UAT, never real Zalo.
- Synthetic :8092 Activity UAT: authenticated owner saw `paused` state, one review event with metadata only, opened owner-private evidence, entered a retry reason, and got `pending` revision 3 with “chưa xác nhận xử lý thành công”; console error log was empty. The worker pause setting and one pending event survived an assistant restart (`paused=true`, `pending=1`), then the setting was resumed through the authenticated API. Fixture containers/volumes/network were torn down after the check. Main :8091 health remained OK. No live connector or outbound path was touched.

## Checkpoint 11/12/2026 — commitments và LAN
Commitments/work review: full PostgreSQL integration suite 53/53 PASS (31.283s); Docker image, TypeScript và Vite build exit 0. Migration runner chỉ apply 0006_commitment_review.sql. Main assistant recreated; LAN health http://192.168.100.188:8091/health trả 200/status ok. Browser UAT commitments còn pending. LAN binding cấu hình qua CNB_BIND_HOST; local .env đặt 0.0.0.0, không commit secret. Tạo Windows Firewall rule LocalSubnet TCP 8091 bị Access denied; cần Administrator nếu máy khác bị chặn. Không live Zalo/outbound/production. User đã cho phép push feat/cnb-assistant; không merge.

## Zalo Web login — 11/12/2026 21:00 (Asia/Ho_Chi_Minh)

- Final full CNB suite: **57/57 PASS, 34.987s**. Command: compose `run --rm --no-deps` migrate, checkout mounted read-only, PYTHONPATH as previous checkpoints, `python -m unittest discover -s /workspace/pema-agent/backend/apps/agent/plugins/cnb_assistant/tests -p 'test*.py' -q`. Added four API lifecycle tests call the actual independent connector app, SQLite account store and Ed25519/JWKS verifier, replacing only external bridge/network. Includes create/duplicate, owner/customer/unauthenticated access, QR waiting/scanned/success/expired/declined, credential encryption/readback, enabled pause/resume, persisted settings, allowlist injection rejection and redacted offline/auth failures. This is synthetic bridge integration, not proof of real Zalo delivery.
- Strict connector suite: **5/5 PASS, 0.005s**, via compose `run --rm --no-deps -v "${PWD}:/workspace:ro" zalo python -m unittest discover -s /workspace/pema-agent/connectors/zalo/tests -p 'test*.py' -q`. Legacy non-strict behavior remains covered.
- Both assistant and connector Docker builds exit 0. Assistant build includes `tsc --noEmit && vite build` (CNB client 52.30 kB, CSS 5.31 kB). Ruff F/I final pass for changed backend/routes/new tests/operator provisioning script. Earlier lint attempts used an image without shell/Python and failed; using `ghcr.io/astral-sh/uv:python3.12-bookworm-slim` with entrypoint uv succeeded. Initial new test fixture lacked `database` (4 errors), then added credential assertion used the wrong callback field `kind` (1 failure); corrected fixture to real callback field `type`, final full suite rerun passed. These were fixture failures, not hidden pass claims.
- Dedicated registry helper executed twice, exit 0; reuses existing connector key and refuses revoked/disabled/mismatched settings. Neither keys nor sessions printed. Bundled bridge smoke inside the real read-only connector container: installed=true, bundled=true, running=true, error=None; process stopped after check; no account or live QR started by smoke. No migration rerun on main.
- Disposable `cnb-zalo-ui-check` stack at :8092, own DB/home/Zalo volumes; actual owner auth/BFF/connector routes, synthetic bridge. Browser created clearly labelled SYNTHETIC account, displayed synthetic QR state, auto changed to connected after sealed synthetic credential, paused/resumed and survived page reload. Required sizes 1920×1020, 1440×900, 1280×720, 1024×768 and 390×844 had no document overflow for empty/connected account states. Desktop/narrow screenshots visually inspected in tool output. Console error list empty at the inspected point. No fixture screenshots exported to repo. All four fixture containers, three volumes and network removed after UAT.
- Main local owner Web displays account running/has_credentials and zero approved groups/DMs; no account identifier, real QR or session copied to report. Actual QR scan/phone action was performed outside agent automation; only resulting connected state was observed. `/health` on LAN returns status ok; assistant/postgres/zalo healthy. Actual message ingest, live reconnect after outage, history, roster, customer response and delivery remain **NOT RUN**. No outbound or production modifications.


## Đang triển khai 11/12/2026 21:10 — Duyệt nhóm và trả lời
User đã kết nối nick và phản hồi group policy khó dùng. Commit 5f1608d8 đã hoàn tất onboarding. Đang bổ sung discovery tên nhóm có phân trang, form project + off/listen/reply một lần Lưu & áp dụng, migration 0007/public note + reply queue. Reply chỉ khi @, model chỉ chọn dòng owner duyệt cho cả nhóm; không dùng private KB/tools/history. Worker recheck revoke/expiry trước send, connector immediate one-part dedupe/unknown không retry. Main chưa apply 0007 và chưa tự bật quyền nhóm nào. Mốc test giữa chừng 62/62 PASS; bổ sung connector dedupe/routing test, full rerun/build/UAT pending. Không được claim live trả lời đã pass.


21:12: full suite 63 tests có 4 errors do indentation khi bổ sung validation note vào group_channels.py; chưa apply main. Đang sửa trước test/build/UAT tiếp.

## Group approval / bounded replies — 11/12/2026 21:23

- Final full suite **64/64 PASS, 42.924s** using the same isolated CNB PostgreSQL unittest command. Security coverage added: public-note consent, project/retention and stale-revision gates, scoped response allowlists + forced mention, DM response off, observation vs inbound queue, event dedupe, exact published line selection, untrusted model prose/tool output excluded, revocation during inference, expiry, flood budget, unknown send no retry, discovery projection removing roster/phone, connector destination group metadata and direct-send dedupe/unknown behavior. Same delivery ID does not send twice. Generic response-enable API remains denied; only explicit group publication route enables it.
- Strict connector suite **5/5 PASS, 0.005s**. Bridge `bun run typecheck` succeeded after fixing a new empty-map TypeScript union error; initial typecheck failed with TS7053. Ruff F/I final pass. Full assistant and connector image builds exit 0; final CNB UI `client.js` 56.82 kB / CSS 5.84 kB, TypeScript noEmit/Vite pass. Intermediate 62/62 and 63/63 passes were followed by a validation indentation regression (63 tests / 4 errors); fixed before deployment and rerun to 64/64. Do not treat intermediate runs as final.
- Disposable browser environment :8092 used actual owner auth, group policy API, dedicated DB/connector and host worker; fake bridge/provider only. Operator UI loaded synthetic group metadata, chose project + reply, entered synthetic public note/expiry/consent, saved once and received synced=true. Injected one synthetic signed ingress through connector outbox; actual reply worker persisted and processed it, scoped connector reply invoked fake provider, Web showed provider_sent with no read/delivered claim. No real model was configured in this fixture, so this end-to-end run exercised the safe fallback; exact-line model selection was checked with ScriptedModel in the integration tests.
- Synthetic group turned off in UI, then authenticated API readback confirmed listen=false/respond=false/revision=2. Expanded reply form no document overflow at 1920×1020,1440×900,1280×720,1024×768,390×844. Desktop/narrow screenshots visually inspected only in tool output; no real-name screenshot saved. Console error list empty at inspected checkpoints. All 4 test containers, 3 test volumes, network removed.
- Main plugin migration command output only `cnb_assistant: ran 0007_group_reply.sql` plus grants. Main assistant and Zalo recreated with existing volumes. Health OK on LAN, 3 services healthy; account connected after restart. Authenticated live Web discovery successfully rendered **7 group names**; only the count recorded, no titles/IDs/roster/history exported. Agent did not configure real group permissions or send a real message. Live answer selection with actual model, group receipt/read confirmation, forced network outage, missed history recovery, DM reply and file delivery remain NOT RUN/unsupported in this slice.


## UX/E2E audit đang chạy 11/12/2026 21:23
User yêu cầu rà toàn bộ UI/UX và nghiệp vụ end-to-end tại 1920x1080; đã cho phép đọc/gửi thử chỉ trong nhóm AgentTest. Baseline commit818ee2ea: MyDay đặt create project sai chỗ, chỉ1project vẫn không auto chọn/không nhớ scope, chat không lịch sử, UID phải tự gõ, knowledge review nhiều thao tác không liền mạch, khung maxwidth1100 phí desktop. Đang sửa theo các journey liên kết (projects/scope, directory identity, source→fact→chat/task/report, conversations/group). Không tự thao tác nhóm thật khác. Onboarding/group slices đã commit local, chưa push thêm trong lượt này. Tiếp tục giữ lease và ghi actual E2E results; không gọi release complete khi thiếu live/model/acceptance.


## Steering 11/12/2026 21:36 — owner/persona/onboarding
User hỏi agent biết owner bằng gì, cấu hình vai trò/giọng điệu chung hoặc từng nhóm, tri thức ban đầu, ý nghĩa public note và checkbox bỏ tick sau save. Đã giải thích Web owner≠Zalo UID, checkbox bị reset UI không phải revoke. Scope thêm Thiết lập trợ lý: owner profile riêng, persona chung, override nhóm, đường dẫn liên kết owner/danh bạ; giữ nguyên quyền server. Cần sửa checkbox persistent saved-state. User đã cho phép live read/send chỉ AgentTest; chưa chạy live E2E mới. Migration0008 đã apply main một lần (hiện main UI vẫn release818ee2ea); đừng chạy lại. Dirty UI/chat core đang implement; full64 suite baseline pass, chưa claim flows mới pass.



## Owner toàn workspace và UX — 11/12/2026

Lỗi baseline mới: suite67 lỗi1 do SQLAlchemy hiểu chuỗi `:cnb-profile` là bind parameter; đã thay bằng tham số khóa workspace riêng. Kết quả cuối trên DB disposable: **69 tests PASS, 38.579s**. Bổ sung kiểm tra cùng profile qua hai project, stale revision, private/public projection, principal khác bị403, owner nhất quán qua account/project/revoke, hai xác minh owner đồng thời chỉ một thành công, HTTP auth và body không được chèn project_id. Connector lifecycle kiểm tra roster offset và loại phone/raw roster khỏi projection.

Lệnh CNB: `docker compose --env-file pema-agent/infra/cnb-assistant/.env -f pema-agent/infra/cnb-assistant/compose.yml run --rm --no-deps -e PYTHONPATH=/workspace/pema-agent/backend/apps/agent/plugins:/workspace/pema-agent/backend/apps/agent -v "${PWD}:/workspace:ro" migrate python -m unittest discover -s /workspace/pema-agent/backend/apps/agent/plugins/cnb_assistant/tests -p 'test*.py' -q`. Strict suite cùng migrate image, `PYTHONPATH=/workspace/pema-agent/connectors/zalo/src`, discover `pema-agent/connectors/zalo/tests`, pattern `test_strict_admission.py`: **5/5 PASS, 0.005s**. Ruff F/I pass; full Docker/TypeScript/Vite build pass trước cập nhật notice/CSS cuối, final build đang được xác minh.

Browser fixture riêng :8092, bridge giả lập không chạm Zalo. 1920×1080: profile create/save/reload giữ dữ liệu; danh bạ và roster lấy2 người synthetic; liên kết owner bị chặn trước checkbox xác nhận; saved owner tồn tại sau reload; khi chọn thêm nick owner, person selector khóa vào hồ sơ chủ hiện có. Tạo projectA auto chọn và sang MyDay; tạo projectB rồi mở settings: selector project ẩn, profile chung giữ nguyên. Không document overflow trên màn profile; console errors `[]`. Roster/projection là synthetic, chưa nghiệm thu provider roster thật. Các case source/fact/chat history/group consent mới còn cần browser kiểm tra bổ sung.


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

Lint cuối: Ruff F/I PASS với --no-cache. Lần đầu lint không chạy được vì cache mặc định nằm trên checkout mount read-only; đã chạy lại không ghi cache, không đổi source để né lỗi. git diff --check PASS.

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