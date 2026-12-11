-- One explicitly reviewed question, one correlated response; no copied answer or generic outbound.
CREATE TABLE cnb_group_question (
 tenant_id text NOT NULL,agent text NOT NULL,id text NOT NULL,owner_subject text NOT NULL,
 request_key text NOT NULL,request_digest text NOT NULL,project_id text NOT NULL,conversation_id text NOT NULL,
 conversation_revision integer NOT NULL,project_revision integer NOT NULL,
 recipient_identity_id text,identity_revision integer NOT NULL,publication_id text NOT NULL,
 code text NOT NULL CHECK(code ~ '^[A-F0-9]{8}$'),
 status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','waiting','answered','canceled','expired','unavailable','unknown')),
 revision integer NOT NULL DEFAULT 1,engine_id bigint,reply_event_id text,
 created_at timestamptz NOT NULL DEFAULT now(),deadline timestamptz NOT NULL,retain_until timestamptz NOT NULL,
 finished_at timestamptz,error_code text,
 PRIMARY KEY(tenant_id,agent,id),UNIQUE(tenant_id,agent,owner_subject,request_key),
 UNIQUE(tenant_id,agent,publication_id),UNIQUE(tenant_id,agent,code),
 FOREIGN KEY(tenant_id,agent,project_id) REFERENCES cnb_project(tenant_id,agent,id) ON DELETE CASCADE,
 FOREIGN KEY(tenant_id,agent,conversation_id) REFERENCES cnb_conversation(tenant_id,agent,id) ON DELETE CASCADE,
 FOREIGN KEY(tenant_id,agent,publication_id) REFERENCES cnb_publication(tenant_id,agent,id) ON DELETE CASCADE,
 FOREIGN KEY(tenant_id,agent,recipient_identity_id) REFERENCES cnb_identity(tenant_id,agent,id) ON DELETE SET NULL(recipient_identity_id),
 FOREIGN KEY(tenant_id,agent,reply_event_id) REFERENCES cnb_event(tenant_id,agent,id) ON DELETE SET NULL(reply_event_id),
 CHECK(deadline>created_at AND deadline<=created_at+interval '1 day'),
 CHECK(retain_until>=created_at)
);
CREATE INDEX cnb_group_question_active ON cnb_group_question(tenant_id,agent,status,created_at);
CREATE TABLE cnb_question_runtime (
 tenant_id text NOT NULL,agent text NOT NULL,last_tick_at timestamptz NOT NULL,last_error_code text,
 PRIMARY KEY(tenant_id,agent)
);

CREATE FUNCTION cnb_question_project_policy() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 UPDATE agent_rt.cnb_group_question SET
 retain_until=least(retain_until,created_at+make_interval(days=>coalesce(NEW.retention_days,0))),
 status=CASE WHEN status IN ('pending','waiting') THEN 'unavailable' ELSE status END,
 error_code='project_policy_changed',revision=revision+1
 WHERE tenant_id=NEW.tenant_id AND agent=NEW.agent AND project_id=NEW.id;
 RETURN NEW;
END;
$$;
CREATE TRIGGER cnb_question_project_change AFTER UPDATE ON cnb_project
 FOR EACH ROW EXECUTE FUNCTION cnb_question_project_policy();
