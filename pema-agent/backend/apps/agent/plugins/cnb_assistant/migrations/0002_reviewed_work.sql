-- Evidence-backed review, task transitions, and deletion propagation. Never edit 0001 after it ran.
ALTER TABLE cnb_fact ADD COLUMN kind text NOT NULL DEFAULT 'claim'
 CHECK (kind IN ('fact','claim','proposal','inference','decision','preference'));
ALTER TABLE cnb_fact ADD COLUMN effective_from timestamptz;
ALTER TABLE cnb_fact ADD COLUMN effective_to timestamptz;
ALTER TABLE cnb_fact ADD COLUMN corrected_by_owner boolean NOT NULL DEFAULT false;
CREATE UNIQUE INDEX cnb_fact_evidence_once ON cnb_fact(tenant_id,agent,source_id,line,kind);
ALTER TABLE cnb_task ADD COLUMN evidence_quote text NOT NULL DEFAULT '';
ALTER TABLE cnb_task ADD COLUMN source_line integer CHECK (source_line > 0);
ALTER TABLE cnb_task ADD CONSTRAINT cnb_task_scoped_key UNIQUE(tenant_id,agent,project_id,id);
CREATE TABLE cnb_task_change (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL, project_id text NOT NULL, task_id text NOT NULL,
 revision integer NOT NULL, from_state text NOT NULL, to_state text NOT NULL, actor text NOT NULL,
 reason text NOT NULL, source_event_id text,
 at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(tenant_id,agent,id), UNIQUE(tenant_id,agent,task_id,revision),
 FOREIGN KEY(tenant_id,agent,project_id,task_id) REFERENCES cnb_task(tenant_id,agent,project_id,id) ON DELETE CASCADE,
 FOREIGN KEY(tenant_id,agent,source_event_id) REFERENCES cnb_event(tenant_id,agent,id) ON DELETE CASCADE
);
CREATE INDEX cnb_fact_search ON cnb_fact USING gin(to_tsvector('simple',statement));
CREATE INDEX cnb_source_search ON cnb_source USING gin(to_tsvector('simple',body));
CREATE TABLE cnb_fact_revision (
 tenant_id text NOT NULL, agent text NOT NULL, fact_id text NOT NULL, revision integer NOT NULL,
 statement text NOT NULL, status text NOT NULL, actor text NOT NULL, reason text NOT NULL,
 at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(tenant_id,agent,fact_id,revision),
 FOREIGN KEY(tenant_id,agent,fact_id) REFERENCES cnb_fact(tenant_id,agent,id) ON DELETE CASCADE
);
