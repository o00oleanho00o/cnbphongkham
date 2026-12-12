-- Private requests are drafts until the owner approves an exact public query on Web.
ALTER TABLE cnb_research DROP CONSTRAINT cnb_research_status_check;
ALTER TABLE cnb_research ADD CONSTRAINT cnb_research_status_check CHECK(status IN ('draft','searching','ready','failed'));
ALTER TABLE cnb_research ADD COLUMN origin_event_id text,
 ADD COLUMN origin_access_revision integer,
 ADD COLUMN origin_retain_until timestamptz,
 ADD COLUMN origin_content_hash text,
 ADD CONSTRAINT cnb_research_origin_fk FOREIGN KEY(tenant_id,agent,origin_event_id)
 REFERENCES cnb_event(tenant_id,agent,id) ON DELETE CASCADE,
 ADD CONSTRAINT cnb_research_origin_complete CHECK(
 (origin_event_id IS NULL AND origin_access_revision IS NULL AND origin_retain_until IS NULL AND origin_content_hash IS NULL)
 OR (origin_event_id IS NOT NULL AND origin_access_revision IS NOT NULL AND origin_access_revision>0
 AND origin_retain_until IS NOT NULL AND origin_content_hash IS NOT NULL AND origin_content_hash ~ '^[a-f0-9]{64}$')),
 ADD CONSTRAINT cnb_research_draft_origin CHECK(status<>'draft' OR origin_event_id IS NOT NULL);
CREATE UNIQUE INDEX cnb_research_origin ON cnb_research(tenant_id,agent,origin_event_id) WHERE origin_event_id IS NOT NULL;
ALTER TABLE cnb_research ADD COLUMN started_at timestamptz;
UPDATE cnb_research SET started_at=created_at;
ALTER TABLE cnb_owner_dm_reply ADD COLUMN research_command boolean NOT NULL DEFAULT false;
