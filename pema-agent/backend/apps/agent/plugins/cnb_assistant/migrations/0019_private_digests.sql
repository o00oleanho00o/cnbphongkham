CREATE TABLE cnb_digest_schedule (
 tenant_id text NOT NULL,agent text NOT NULL,id text NOT NULL,owner_subject text NOT NULL,
 title text NOT NULL,project_refs jsonb NOT NULL CHECK(jsonb_typeof(project_refs)='array' AND jsonb_array_length(project_refs) BETWEEN 1 AND 4),
 timezone text NOT NULL,cadence text NOT NULL CHECK(cadence IN ('daily','weekly')),
 weekday integer NOT NULL CHECK(weekday BETWEEN 0 AND 6),local_time text NOT NULL,
 report_kind text NOT NULL CHECK(report_kind IN ('snapshot','daily','weekly','monthly')),previous boolean NOT NULL DEFAULT false,
 route text NOT NULL CHECK(route IN ('web','zalo')),identity_id text,access_revision integer,
 quiet_enabled boolean NOT NULL DEFAULT true,quiet_start text NOT NULL DEFAULT '22:00',quiet_end text NOT NULL DEFAULT '07:00',
 enabled boolean NOT NULL DEFAULT false,revision integer NOT NULL DEFAULT 1,next_run_at timestamptz NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now(),error_code text,
 request_key text NOT NULL,request_digest text NOT NULL,
 PRIMARY KEY(tenant_id,agent,id),UNIQUE(tenant_id,agent,owner_subject,request_key),
 FOREIGN KEY(tenant_id,agent,identity_id) REFERENCES cnb_identity(tenant_id,agent,id) ON DELETE SET NULL(identity_id)
);
CREATE INDEX cnb_digest_schedule_due ON cnb_digest_schedule(tenant_id,agent,enabled,next_run_at);
CREATE TABLE cnb_digest_run (
 tenant_id text NOT NULL,agent text NOT NULL,id text NOT NULL,schedule_id text NOT NULL,
 schedule_revision integer NOT NULL,purpose text NOT NULL CHECK(purpose IN ('scheduled','preview')),
 occurrence_key text NOT NULL,scheduled_at timestamptz NOT NULL,skipped_through timestamptz,
 project_refs jsonb NOT NULL,report_refs jsonb NOT NULL DEFAULT '[]',
 route text NOT NULL CHECK(route IN ('web','zalo')),identity_id text,access_revision integer,
 status text NOT NULL CHECK(status IN ('queued','generating','ready','web_ready','sending','provider_sent','unknown','blocked','missed','canceled','expired','error')),
 attempts integer NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 3),revision integer NOT NULL DEFAULT 1,
 created_at timestamptz NOT NULL DEFAULT now(),finished_at timestamptz,retain_until timestamptz NOT NULL,error_code text,
 PRIMARY KEY(tenant_id,agent,id),UNIQUE(tenant_id,agent,schedule_id,occurrence_key),
 FOREIGN KEY(tenant_id,agent,schedule_id) REFERENCES cnb_digest_schedule(tenant_id,agent,id) ON DELETE CASCADE,
 FOREIGN KEY(tenant_id,agent,identity_id) REFERENCES cnb_identity(tenant_id,agent,id) ON DELETE SET NULL(identity_id)
);
CREATE INDEX cnb_digest_run_queue ON cnb_digest_run(tenant_id,agent,status,created_at);
CREATE TABLE cnb_digest_runtime (
 tenant_id text NOT NULL,agent text NOT NULL,last_tick_at timestamptz NOT NULL,last_error_code text,
 PRIMARY KEY(tenant_id,agent)
);
ALTER TABLE cnb_report ADD COLUMN digest_run_id text;
ALTER TABLE cnb_report ADD COLUMN retain_until timestamptz;
ALTER TABLE cnb_report ADD CONSTRAINT cnb_report_digest_run FOREIGN KEY(tenant_id,agent,digest_run_id)
 REFERENCES cnb_digest_run(tenant_id,agent,id) ON DELETE CASCADE;
CREATE INDEX cnb_report_digest_retention ON cnb_report(tenant_id,agent,retain_until) WHERE digest_run_id IS NOT NULL;

CREATE FUNCTION cnb_digest_project_policy() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 UPDATE agent_rt.cnb_digest_run SET retain_until=least(retain_until,created_at+make_interval(days=>coalesce(NEW.retention_days,0))),
 status=CASE WHEN status IN ('queued','generating','ready') THEN 'canceled' ELSE status END,
 error_code='project_policy_changed',revision=revision+1
 WHERE tenant_id=NEW.tenant_id AND agent=NEW.agent AND project_refs @> jsonb_build_array(jsonb_build_object('project_id',NEW.id));
 UPDATE agent_rt.cnb_report r SET retain_until=least(r.retain_until,d.retain_until)
 FROM agent_rt.cnb_digest_run d WHERE (d.tenant_id,d.agent,d.id)=(r.tenant_id,r.agent,r.digest_run_id)
 AND d.tenant_id=NEW.tenant_id AND d.agent=NEW.agent;
 RETURN NEW;
END;
$$;
CREATE TRIGGER cnb_digest_project_change AFTER UPDATE ON cnb_project FOR EACH ROW EXECUTE FUNCTION cnb_digest_project_policy();

CREATE FUNCTION cnb_digest_private_policy() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 UPDATE agent_rt.cnb_digest_run SET retain_until=least(retain_until,created_at+make_interval(days=>NEW.retention_days)),
 status=CASE WHEN status IN ('queued','generating','ready') THEN 'canceled' ELSE status END,
 error_code='private_policy_changed',revision=revision+1
 WHERE tenant_id=NEW.tenant_id AND agent=NEW.agent AND identity_id=NEW.identity_id;
 UPDATE agent_rt.cnb_report r SET retain_until=least(r.retain_until,d.retain_until)
 FROM agent_rt.cnb_digest_run d WHERE (d.tenant_id,d.agent,d.id)=(r.tenant_id,r.agent,r.digest_run_id)
 AND d.tenant_id=NEW.tenant_id AND d.agent=NEW.agent;
 RETURN NEW;
END;
$$;
CREATE TRIGGER cnb_digest_private_change AFTER UPDATE ON cnb_owner_dm FOR EACH ROW EXECUTE FUNCTION cnb_digest_private_policy();
