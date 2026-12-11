# Operations and deployment

## Dedicated instance
Use actual repo tooling to derive compose/profile for CNB Assistant. Separate Postgres DB and role, file volumes, connector account storage/keys, app signing keys, network and configuration. Include Redis/bridge only if runtime needs. Keep existing clinic services untouched. Document exact build/migrate/start/stop/log/test commands after audit. `.env.example` contains placeholders and required variable descriptions only. Secrets injected via approved mechanism, `.env` ignored, no production tokens in logs or Git. Localhost default; remote use authenticated TLS/reverse proxy, no public connector admin/DB/debug endpoints. Model provider and embedding optional config validated, no invented key. Test mode uses mock connector/model and prohibits live sends. Live enabling explicit owner action.

## Runtime schedules (proposed local defaults)
- Observation extraction every ~5 minutes or ~30 new events; bounded per-scope batches and priority for explicit owner/customer mention.
- Deadline/wait scan every 15 minutes, no LLM call if no changed state.
- Morning 08:00, daily 17:30, Friday 16:30; private briefing stored to Web and sent to verified owner when allowed.
- Consolidation 02:00, incremental by cursor and scope; budget and pause.
- Case checks per allowed event or configured interval, bounded expiry/run/token limit, no indefinite loops.
- Connector health and coverage, backup daily with retention approved by owner.
Timezone Asia/Ho_Chi_Minh; all configurable. Idempotent job occurrence, durable schedule state and leases, crash recovery, missed-run policy and expiry; avoid sending stale reports after long outage. Track actual send status. Quiet hours and notification severity rules. Owner can run now/disable; validate outbound before run. Distinguish queued from sent and delivered.

## Operational visibility
Readiness includes DB migrations, required plugin auth, connector state (offline is degraded not fake healthy), queue backlog, dead-letter count, last received/processed times, scheduled runs and errors. Expose authenticated diagnostics, retry only safe operations, show coverage gaps. Track actual model usage/cost if provider reports; unknown otherwise. Protect logs and metrics. Use redacted correlation IDs for debugging. No full payload logs. Alert owner on repeated failures, disabled schedules and significant coverage gaps.

## Backup and recovery
Backup database plus authorized original document storage/config manifests; encrypt and restrict, document restoration to isolated instance, retention/expiry and credential recovery separately. Restore defaults to outbound disabled to avoid replaying historical messages; operator revalidates grants and resumes queues. Provide safe migration strategy and rollback instructions (no destructive migration on live DB without authorization). Verify backup/restore via synthetic test.

## Onboarding and rollout
1. Start standalone in mock/test mode. Login, create projects, import synthetic transcript, map fictional contacts and run end-to-end tests.
2. Operator provisions dedicated Zalo account, accepts unofficial connector risks, authorizes test group, verifies owner identity and delivery. Complete live UAT capability matrix.
3. Owner configures privacy/retention for PEMA, informs participants and obtains authorization. Import meeting transcripts via authenticated Web. No patient records. Review extracted roles, mappings, important facts and audience grants.
4. Begin passive listening and private reports; enable customer mention reply after retrieval security gate. Enable approved file sends only when capability and publication policy proven. Pause on leakage or reliability concern. Owner can disable observation/response/automation independently.

## Codex recovery is separate
No production assistant job should launch Codex. The optional Codex supervisor is a development-session feature only if supported and explicitly authorized. Otherwise use checkpoint docs/manual resume.
