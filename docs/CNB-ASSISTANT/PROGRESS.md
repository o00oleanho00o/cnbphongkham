# Tiến độ CNB Assistant

Base `3d37741d1bf45bdeb8f53c937a4bc09af6bf5d8b`; nhánh `feat/cnb-assistant`. Checkpoint: 11/12/2026, Asia/Ho_Chi_Minh.

| Section | Trạng thái | Owner |
|---|---|---|
| A Audit/contracts | audit và ADR ban đầu xong; tiếp tục kiểm chứng khi tích hợp | Lead |
| B Deployment | tiếp theo: compose độc lập, schema/plugin profile | Lead |
| C Zalo/identity | chưa; live disabled | Lead |
| D Second Brain | chưa | Lead |
| E Work/cases | chưa | Lead |
| F Dashboard | chưa | Lead |
| G Jobs/reports | chưa | Lead |
| H Integration | baseline compile exit 0, discovery 0 tests | Lead |

Đã đọc 14 spec, AGENTS/AGENT và PB01. Không subagent được spawn vì toolset không có API. Xem AUDIT.md, ADR.md, TEST_REPORT.md.

Next atomic task: migration `cnb_`, scoped repository/services và owner-auth API; standalone Docker startup. Không push/merge, không live customer data. Không commit ZIP hoặc `.env`.
