ALTER TABLE cnb_request ADD COLUMN dedupe_key text;
CREATE UNIQUE INDEX cnb_request_exact_duplicate ON cnb_request(tenant_id,agent,dedupe_key) WHERE dedupe_key IS NOT NULL;
ALTER TABLE cnb_event ADD CONSTRAINT cnb_event_project_key UNIQUE(tenant_id,agent,project_id,id);
CREATE TABLE cnb_request_event (
 tenant_id text NOT NULL, agent text NOT NULL, project_id text NOT NULL, request_id text NOT NULL, event_id text NOT NULL,
 PRIMARY KEY(tenant_id,agent,request_id,event_id),
 FOREIGN KEY(tenant_id,agent,project_id,request_id) REFERENCES cnb_request(tenant_id,agent,project_id,id) ON DELETE CASCADE,
 FOREIGN KEY(tenant_id,agent,project_id,event_id) REFERENCES cnb_event(tenant_id,agent,project_id,id) ON DELETE CASCADE
);
