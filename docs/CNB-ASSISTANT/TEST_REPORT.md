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
