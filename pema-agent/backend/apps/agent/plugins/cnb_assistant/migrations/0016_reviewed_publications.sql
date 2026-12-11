-- One-off group publication is separate from permission to answer group mentions.
CREATE TABLE cnb_publication (
 tenant_id text NOT NULL,agent text NOT NULL,id text NOT NULL,owner_subject text NOT NULL,
 request_key text NOT NULL,origin_event_id text,origin_access_revision integer,conversation_id text,
 public_text text NOT NULL DEFAULT '' CHECK(char_length(public_text)<=1000),
 status text NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','queued','sending','provider_sent','unknown','canceled','expired')),
 revision integer NOT NULL DEFAULT 1,preview jsonb NOT NULL DEFAULT '{}',review_digest text,
 previewed_at timestamptz,approved_at timestamptz,approved_by text,
 created_at timestamptz NOT NULL DEFAULT now(),expires_at timestamptz NOT NULL,
 retain_until timestamptz NOT NULL,next_attempt_at timestamptz NOT NULL DEFAULT now(),
 finished_at timestamptz,error_code text,delivery_id text,
 PRIMARY KEY(tenant_id,agent,id),UNIQUE(tenant_id,agent,owner_subject,request_key),
 FOREIGN KEY(tenant_id,agent,origin_event_id) REFERENCES cnb_event(tenant_id,agent,id) ON DELETE CASCADE,
 FOREIGN KEY(tenant_id,agent,conversation_id) REFERENCES cnb_conversation(tenant_id,agent,id) ON DELETE CASCADE
);
CREATE INDEX cnb_publication_queue ON cnb_publication(tenant_id,agent,status,next_attempt_at);
CREATE TABLE cnb_publication_runtime (
 tenant_id text NOT NULL,agent text NOT NULL,last_tick_at timestamptz NOT NULL,last_error_code text,
 PRIMARY KEY(tenant_id,agent)
);
ALTER TABLE cnb_owner_dm_reply ADD COLUMN publication_draft_id text;

CREATE FUNCTION cnb_cancel_publication_on_policy_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 UPDATE agent_rt.cnb_publication SET status='canceled',finished_at=now(),error_code='group_policy_changed',revision=revision+1
 WHERE tenant_id=NEW.tenant_id AND agent=NEW.agent AND conversation_id=NEW.id AND status='queued';
 RETURN NEW;
END;
$$;
CREATE TRIGGER cnb_publication_group_policy AFTER UPDATE ON cnb_conversation
 FOR EACH ROW EXECUTE FUNCTION cnb_cancel_publication_on_policy_change();

CREATE FUNCTION cnb_cancel_publication_on_access_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 UPDATE agent_rt.cnb_publication r SET status='canceled',finished_at=now(),error_code='private_access_changed',revision=r.revision+1
 FROM agent_rt.cnb_event e WHERE (e.tenant_id,e.agent,e.id)=(r.tenant_id,r.agent,r.origin_event_id)
 AND e.tenant_id=NEW.tenant_id AND e.agent=NEW.agent AND e.conversation_id=NEW.conversation_id AND r.status='queued';
 RETURN NEW;
END;
$$;
CREATE TRIGGER cnb_publication_private_access AFTER UPDATE ON cnb_owner_dm
 FOR EACH ROW EXECUTE FUNCTION cnb_cancel_publication_on_access_change();

CREATE FUNCTION cnb_publication_project_policy() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 UPDATE agent_rt.cnb_publication r SET retain_until=least(r.retain_until,r.created_at+make_interval(days=>coalesce(NEW.retention_days,0))),
 status=CASE WHEN r.status='queued' THEN 'canceled' ELSE r.status END,
 error_code=CASE WHEN r.status='queued' THEN 'project_policy_changed' ELSE r.error_code END,revision=r.revision+1
 FROM agent_rt.cnb_conversation c WHERE (c.tenant_id,c.agent,c.id)=(r.tenant_id,r.agent,r.conversation_id)
 AND c.tenant_id=NEW.tenant_id AND c.agent=NEW.agent AND c.project_id=NEW.id;
 RETURN NEW;
END;
$$;
CREATE TRIGGER cnb_publication_project_change AFTER UPDATE ON cnb_project
 FOR EACH ROW EXECUTE FUNCTION cnb_publication_project_policy();
