-- Private owner access is a separate Web consent, never implied by identity verification.
CREATE TABLE cnb_owner_dm (
 tenant_id text NOT NULL, agent text NOT NULL, conversation_id text NOT NULL,
 identity_id text NOT NULL, owner_subject text NOT NULL,
 enabled boolean NOT NULL DEFAULT false, expires_at timestamptz NOT NULL,
 retention_days integer NOT NULL CHECK(retention_days BETWEEN 1 AND 365),
 revision integer NOT NULL DEFAULT 1, approved_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(tenant_id,agent,conversation_id), UNIQUE(tenant_id,agent,identity_id),
 FOREIGN KEY(tenant_id,agent,conversation_id) REFERENCES cnb_conversation(tenant_id,agent,id) ON DELETE CASCADE
);
CREATE TABLE cnb_owner_dm_reply (
 tenant_id text NOT NULL, agent text NOT NULL, event_id text NOT NULL,
 access_revision integer NOT NULL, status text NOT NULL DEFAULT 'pending'
 CHECK(status IN ('pending','provider_sent','unknown','canceled','failed')),
 prepared_text text, citations jsonb NOT NULL DEFAULT '[]',
 created_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
 error_code text,
 PRIMARY KEY(tenant_id,agent,event_id),
 FOREIGN KEY(tenant_id,agent,event_id) REFERENCES cnb_event(tenant_id,agent,id) ON DELETE CASCADE
);
CREATE INDEX cnb_owner_dm_reply_pending ON cnb_owner_dm_reply(tenant_id,agent,created_at) WHERE status='pending';
CREATE FUNCTION cnb_redact_dm_on_source_delete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 UPDATE agent_rt.cnb_event e SET body=''
 FROM agent_rt.cnb_owner_dm_reply r
 WHERE (e.tenant_id,e.agent,e.id)=(r.tenant_id,r.agent,r.event_id)
 AND r.tenant_id=OLD.tenant_id AND r.agent=OLD.agent
 AND r.citations @> jsonb_build_array(jsonb_build_object('project_id',OLD.project_id));
 UPDATE agent_rt.cnb_owner_dm_reply SET prepared_text=NULL,citations='[]',status='canceled',error_code='source_deleted'
 WHERE tenant_id=OLD.tenant_id AND agent=OLD.agent
 AND citations @> jsonb_build_array(jsonb_build_object('project_id',OLD.project_id));
 RETURN OLD;
END;
$$;
CREATE TRIGGER cnb_dm_source_delete BEFORE DELETE ON cnb_source FOR EACH ROW EXECUTE FUNCTION cnb_redact_dm_on_source_delete();
