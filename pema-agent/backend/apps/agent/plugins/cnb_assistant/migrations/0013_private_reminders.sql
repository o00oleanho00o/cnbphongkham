-- One logical reminder occurrence. Provider acceptance is distinct from Web readiness/read receipts.
CREATE TABLE cnb_reminder (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL,
 owner_subject text NOT NULL, project_id text NOT NULL, title text NOT NULL,
 remind_at timestamptz NOT NULL, timezone text NOT NULL,
 route text NOT NULL CHECK(route IN ('web','zalo')), identity_id text, access_revision integer,
 status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','web_ready','provider_sent','unknown','blocked','expired','canceled')),
 request_id text NOT NULL, payload_hash text NOT NULL, event_id text,
 prepared_text text, prepared_at timestamptz, finished_at timestamptz, acknowledged_at timestamptz, error_code text,
 revision integer NOT NULL DEFAULT 1, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(tenant_id,agent,id), UNIQUE(tenant_id,agent,owner_subject,request_id),
 FOREIGN KEY(tenant_id,agent,project_id) REFERENCES cnb_project(tenant_id,agent,id) ON DELETE CASCADE,
 FOREIGN KEY(tenant_id,agent,event_id) REFERENCES cnb_event(tenant_id,agent,id) ON DELETE CASCADE,
 CHECK(length(title) BETWEEN 1 AND 500),
 CHECK((route='web' AND identity_id IS NULL AND access_revision IS NULL) OR
       (route='zalo' AND identity_id IS NOT NULL AND access_revision IS NOT NULL))
);
CREATE INDEX cnb_reminder_due ON cnb_reminder(tenant_id,agent,remind_at,id) WHERE status='pending';
CREATE INDEX cnb_reminder_owner ON cnb_reminder(tenant_id,agent,owner_subject,remind_at);
CREATE TABLE cnb_reminder_runtime (
 tenant_id text NOT NULL,agent text NOT NULL,last_tick_at timestamptz NOT NULL,
 last_error_code text,PRIMARY KEY(tenant_id,agent)
);
