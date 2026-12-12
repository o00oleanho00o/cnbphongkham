-- Scope dependencies of persisted Web answers, including their inherited history.
ALTER TABLE cnb_chat_turn ADD COLUMN project_refs jsonb NOT NULL DEFAULT '[]'
 CHECK(jsonb_typeof(project_refs)='array');
CREATE INDEX cnb_chat_turn_session_time ON cnb_chat_turn(tenant_id,agent,session_id,created_at,id);

-- Source invalidation must acquire its project/report locks before touching chat
-- turns. The old alphabetical order (chat before source_reports) inverted save's
-- project -> turn order and could deadlock even when an unrelated source was deleted.
ALTER TRIGGER cnb_chat_source_delete ON cnb_source RENAME TO cnb_z_chat_source_delete;
CREATE OR REPLACE FUNCTION cnb_redact_chat_on_source_delete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 UPDATE agent_rt.cnb_chat_turn t SET question='',answer='',citations='[]',report_refs='[]',project_refs='[]',status='redacted'
 FROM agent_rt.cnb_chat_session s
 WHERE (s.tenant_id,s.agent,s.id)=(t.tenant_id,t.agent,t.session_id)
 AND (s.tenant_id,s.agent,s.project_id)=(OLD.tenant_id,OLD.agent,OLD.project_id);
 UPDATE agent_rt.cnb_chat_session SET title='Cuộc trò chuyện đã ẩn'
 WHERE (tenant_id,agent,project_id)=(OLD.tenant_id,OLD.agent,OLD.project_id);
 RETURN OLD;
END;
$$;
UPDATE cnb_chat_turn SET citations='[]',report_refs='[]',project_refs='[]' WHERE status='redacted';
