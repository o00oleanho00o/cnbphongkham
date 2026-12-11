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
