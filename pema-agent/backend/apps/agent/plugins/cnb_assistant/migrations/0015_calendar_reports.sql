ALTER TABLE cnb_report ADD COLUMN artifact jsonb NOT NULL DEFAULT '{}';
ALTER TABLE cnb_report ADD COLUMN origin_event_id text;
ALTER TABLE cnb_report ADD CONSTRAINT cnb_report_origin_event FOREIGN KEY(tenant_id,agent,origin_event_id)
 REFERENCES cnb_event(tenant_id,agent,id) ON DELETE CASCADE;
ALTER TABLE cnb_owner_dm_reply ADD COLUMN report_refs jsonb NOT NULL DEFAULT '[]';
ALTER TABLE cnb_chat_turn ADD COLUMN report_refs jsonb NOT NULL DEFAULT '[]';
CREATE INDEX cnb_task_change_period ON cnb_task_change(tenant_id,agent,project_id,at);
CREATE INDEX cnb_task_created_period ON cnb_task(tenant_id,agent,project_id,created_at);
CREATE INDEX cnb_request_created_period ON cnb_request(tenant_id,agent,project_id,created_at);

-- A deleted canonical input must not survive inside a report-derived private answer.
CREATE FUNCTION cnb_redact_report_answers(t text,a text,p text,rid text DEFAULT NULL) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
 UPDATE agent_rt.cnb_event e SET body='' FROM agent_rt.cnb_owner_dm_reply r
 WHERE (e.tenant_id,e.agent,e.id)=(r.tenant_id,r.agent,r.event_id)
 AND r.tenant_id=t AND r.agent=a
 AND r.report_refs @> jsonb_build_array(jsonb_build_object('project_id',p)||CASE WHEN rid IS NULL THEN '{}'::jsonb ELSE jsonb_build_object('id',rid) END);
 UPDATE agent_rt.cnb_owner_dm_reply SET prepared_text=NULL,citations='[]',report_refs='[]',
 status=CASE WHEN status='pending' THEN 'canceled' ELSE status END,error_code='report_input_deleted'
 WHERE tenant_id=t AND agent=a AND report_refs @> jsonb_build_array(jsonb_build_object('project_id',p)||CASE WHEN rid IS NULL THEN '{}'::jsonb ELSE jsonb_build_object('id',rid) END);
 UPDATE agent_rt.cnb_chat_session s SET title='Cuộc trò chuyện đã ẩn'
 WHERE s.tenant_id=t AND s.agent=a AND EXISTS
 (SELECT 1 FROM agent_rt.cnb_chat_turn c WHERE (c.tenant_id,c.agent,c.session_id)=(s.tenant_id,s.agent,s.id)
 AND c.report_refs @> jsonb_build_array(jsonb_build_object('project_id',p)||CASE WHEN rid IS NULL THEN '{}'::jsonb ELSE jsonb_build_object('id',rid) END));
 UPDATE agent_rt.cnb_chat_turn SET question='',answer='',citations='[]',report_refs='[]',status='redacted'
 WHERE tenant_id=t AND agent=a AND report_refs @> jsonb_build_array(jsonb_build_object('project_id',p)||CASE WHEN rid IS NULL THEN '{}'::jsonb ELSE jsonb_build_object('id',rid) END);
END;
$$;
CREATE OR REPLACE FUNCTION cnb_invalidate_reports() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='INSERT' THEN
  PERFORM 1 FROM agent_rt.cnb_project WHERE tenant_id=NEW.tenant_id AND agent=NEW.agent AND id=NEW.project_id FOR UPDATE;
  UPDATE agent_rt.cnb_report SET body='',artifact='{}',status='invalidated'
  WHERE tenant_id=NEW.tenant_id AND agent=NEW.agent AND project_id=NEW.project_id;
  RETURN NEW;
 END IF;
 PERFORM 1 FROM agent_rt.cnb_project WHERE tenant_id=OLD.tenant_id AND agent=OLD.agent AND id=OLD.project_id FOR UPDATE;
 UPDATE agent_rt.cnb_report SET body='',artifact='{}',status='invalidated'
 WHERE tenant_id=OLD.tenant_id AND agent=OLD.agent AND project_id=OLD.project_id;
 IF TG_OP='DELETE' THEN
  PERFORM agent_rt.cnb_redact_report_answers(OLD.tenant_id,OLD.agent,OLD.project_id);
 END IF;
 RETURN OLD;
END;
$$;
CREATE OR REPLACE FUNCTION cnb_project_invalidate_reports() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 UPDATE agent_rt.cnb_report SET body='',artifact='{}',status='invalidated'
 WHERE tenant_id=OLD.tenant_id AND agent=OLD.agent AND project_id=OLD.id;
 RETURN NEW;
END;
$$;
CREATE TRIGGER cnb_task_change_reports AFTER INSERT OR UPDATE OR DELETE ON cnb_task_change
 FOR EACH ROW EXECUTE FUNCTION cnb_invalidate_reports();
CREATE FUNCTION cnb_redact_report_on_delete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 PERFORM agent_rt.cnb_redact_report_answers(OLD.tenant_id,OLD.agent,OLD.project_id,OLD.id);
 RETURN OLD;
END;
$$;
CREATE TRIGGER cnb_report_delete_answers BEFORE DELETE ON cnb_report FOR EACH ROW EXECUTE FUNCTION cnb_redact_report_on_delete();
CREATE OR REPLACE FUNCTION cnb_redact_dm_on_source_delete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 UPDATE agent_rt.cnb_event e SET body='' FROM agent_rt.cnb_owner_dm_reply r
 WHERE (e.tenant_id,e.agent,e.id)=(r.tenant_id,r.agent,r.event_id) AND r.tenant_id=OLD.tenant_id AND r.agent=OLD.agent
 AND r.citations @> jsonb_build_array(jsonb_build_object('project_id',OLD.project_id));
 UPDATE agent_rt.cnb_owner_dm_reply SET prepared_text=NULL,citations='[]',report_refs='[]',
 status=CASE WHEN status='pending' THEN 'canceled' ELSE status END,error_code='source_deleted'
 WHERE tenant_id=OLD.tenant_id AND agent=OLD.agent AND citations @> jsonb_build_array(jsonb_build_object('project_id',OLD.project_id));
 RETURN OLD;
END;
$$;
