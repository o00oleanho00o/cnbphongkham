# Test report CNB Assistant

Base `3d37741d1bf45bdeb8f53c937a4bc09af6bf5d8b`, branch `feat/cnb-assistant`. Ngày 11/12/2026, Asia/Ho_Chi_Minh.

| Check | Kết quả thực tế |
|---|---|
| Baseline `docker run --rm -e PYTHONPYCACHEPREFIX=/tmp/pycache pema-agent-agent:local python -m compileall -q /app/backend/apps/agent/agent_app /app/backend/apps/agent/plugins` | exit 0 |
| Baseline `docker run --rm pema-agent-agent:local python -m unittest discover -v` | 0 tests; NO TESTS RAN; chưa có regression coverage |
| Clinic `docker compose ps` | các service hiện running/healthy; không restart |
| Live Zalo / QR / gửi tin / provider delivery | NOT RUN — cần operator UAT |

R0.1: IN PROGRESS. Chưa release-ready. Không có test count nào được suy diễn từ build hoặc healthcheck.
