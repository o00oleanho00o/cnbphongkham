CREATE TABLE cnb_report (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL, project_id text NOT NULL, period text NOT NULL,
 body text NOT NULL, status text NOT NULL DEFAULT 'private' CHECK(status IN ('private','invalidated')),
  revision integer NOT NULL DEFAULT 1, created_at timestamptz NOT NULL DEFAULT now(),
  generated_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(tenant_id,agent,id),
 UNIQUE(tenant_id,agent,project_id,period),
 FOREIGN KEY(tenant_id,agent,project_id) REFERENCES cnb_project(tenant_id,agent,id)
);
-- Derived snapshots never retain deleted/corrected source text as an alternate retrieval path.
CREATE FUNCTION cnb_invalidate_reports() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP = 'INSERT' THEN
  PERFORM 1 FROM agent_rt.cnb_project WHERE tenant_id=NEW.tenant_id AND agent=NEW.agent AND id=NEW.project_id FOR UPDATE;
  UPDATE agent_rt.cnb_report SET body='',status='invalidated'
  WHERE tenant_id=NEW.tenant_id AND agent=NEW.agent AND project_id=NEW.project_id;
  RETURN NEW;
 END IF;
 PERFORM 1 FROM agent_rt.cnb_project WHERE tenant_id=OLD.tenant_id AND agent=OLD.agent AND id=OLD.project_id FOR UPDATE;
 UPDATE agent_rt.cnb_report SET body='',status='invalidated'
 WHERE tenant_id=OLD.tenant_id AND agent=OLD.agent AND project_id=OLD.project_id;
 RETURN OLD;
END;
$$;
CREATE TRIGGER cnb_source_reports AFTER DELETE ON cnb_source FOR EACH ROW EXECUTE FUNCTION cnb_invalidate_reports();
CREATE TRIGGER cnb_fact_reports AFTER UPDATE OR DELETE ON cnb_fact FOR EACH ROW EXECUTE FUNCTION cnb_invalidate_reports();
CREATE TRIGGER cnb_task_reports AFTER INSERT OR UPDATE OR DELETE ON cnb_task FOR EACH ROW EXECUTE FUNCTION cnb_invalidate_reports();
CREATE TRIGGER cnb_request_reports AFTER INSERT OR UPDATE OR DELETE ON cnb_request FOR EACH ROW EXECUTE FUNCTION cnb_invalidate_reports();
CREATE FUNCTION cnb_project_invalidate_reports() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 UPDATE agent_rt.cnb_report SET body='',status='invalidated'
 WHERE tenant_id=OLD.tenant_id AND agent=OLD.agent AND project_id=OLD.id;
 RETURN NEW;
END;
$$;
CREATE TRIGGER cnb_project_reports AFTER UPDATE ON cnb_project FOR EACH ROW EXECUTE FUNCTION cnb_project_invalidate_reports();
