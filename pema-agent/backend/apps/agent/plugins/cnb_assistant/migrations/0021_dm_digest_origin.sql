-- A command creates a disabled canonical schedule; source deletion removes every derived run/report.
ALTER TABLE cnb_digest_schedule ADD COLUMN origin_event_id text;
ALTER TABLE cnb_digest_schedule ADD COLUMN origin_access_revision integer;
ALTER TABLE cnb_digest_schedule ADD COLUMN origin_retain_until timestamptz;
ALTER TABLE cnb_digest_schedule ADD COLUMN origin_content_hash text;
ALTER TABLE cnb_digest_schedule ADD CONSTRAINT cnb_digest_origin_complete CHECK (
 (origin_event_id IS NULL AND origin_access_revision IS NULL AND origin_retain_until IS NULL AND origin_content_hash IS NULL)
 OR (origin_event_id IS NOT NULL AND origin_access_revision IS NOT NULL AND origin_retain_until IS NOT NULL AND origin_content_hash IS NOT NULL AND origin_content_hash ~ '^[a-f0-9]{64}$')
);
ALTER TABLE cnb_digest_schedule ADD CONSTRAINT cnb_digest_origin_event
 FOREIGN KEY(tenant_id,agent,origin_event_id) REFERENCES cnb_event(tenant_id,agent,id) ON DELETE CASCADE;
CREATE INDEX cnb_digest_origin_retention ON cnb_digest_schedule(tenant_id,agent,origin_retain_until)
 WHERE origin_event_id IS NOT NULL;
-- Keep a command receipt out of conversational model history even after the schedule is removed.
ALTER TABLE cnb_owner_dm_reply ADD COLUMN digest_schedule_id text;
