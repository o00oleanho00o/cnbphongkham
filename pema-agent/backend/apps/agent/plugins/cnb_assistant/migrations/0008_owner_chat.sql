CREATE TABLE cnb_chat_session (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL, project_id text NOT NULL,
 owner_subject text NOT NULL, title text NOT NULL DEFAULT 'Cuộc trò chuyện mới',
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(tenant_id,agent,id),
 FOREIGN KEY(tenant_id,agent,project_id) REFERENCES cnb_project(tenant_id,agent,id)
);
CREATE TABLE cnb_chat_turn (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL, session_id text NOT NULL,
 request_id text NOT NULL, question text NOT NULL, answer text NOT NULL DEFAULT '',
 status text NOT NULL CHECK(status IN ('running','completed','failed','redacted')),
 created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(tenant_id,agent,id), UNIQUE(tenant_id,agent,session_id,request_id),
 FOREIGN KEY(tenant_id,agent,session_id) REFERENCES cnb_chat_session(tenant_id,agent,id) ON DELETE CASCADE
);
CREATE INDEX cnb_chat_sessions_owner ON cnb_chat_session(tenant_id,agent,owner_subject,project_id,updated_at);
CREATE FUNCTION cnb_redact_chat_on_source_delete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 UPDATE agent_rt.cnb_chat_turn t SET question='',answer='',status='redacted'
 FROM agent_rt.cnb_chat_session s
 WHERE (s.tenant_id,s.agent,s.id)=(t.tenant_id,t.agent,t.session_id)
 AND (s.tenant_id,s.agent,s.project_id)=(OLD.tenant_id,OLD.agent,OLD.project_id);
 RETURN OLD;
END;
$$;
CREATE TRIGGER cnb_chat_source_delete AFTER DELETE ON cnb_source FOR EACH ROW EXECUTE FUNCTION cnb_redact_chat_on_source_delete();
