-- Durable retry state belongs to the canonical event; no duplicate shadow queue.
ALTER TABLE cnb_event ADD COLUMN next_attempt_at timestamptz NOT NULL DEFAULT now();
ALTER TABLE cnb_event ADD COLUMN processed_at timestamptz;
CREATE INDEX cnb_event_due ON cnb_event(tenant_id,agent,status,next_attempt_at,received_at);

CREATE TABLE cnb_event_attempt (
 tenant_id text NOT NULL, agent text NOT NULL, project_id text NOT NULL, event_id text NOT NULL,
 event_revision integer NOT NULL, attempt_number integer NOT NULL CHECK(attempt_number > 0),
 outcome text NOT NULL CHECK(outcome IN ('processed','retry','dead_letter')),
 error_code text, finished_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(tenant_id,agent,event_id,event_revision),
 FOREIGN KEY(tenant_id,agent,project_id,event_id) REFERENCES cnb_event(tenant_id,agent,project_id,id) ON DELETE CASCADE
);

CREATE TABLE cnb_processing_state (
 tenant_id text NOT NULL, agent text NOT NULL, paused boolean NOT NULL DEFAULT false,
 revision integer NOT NULL DEFAULT 1, heartbeat_at timestamptz, last_finished_at timestamptz,
 last_processed integer NOT NULL DEFAULT 0, last_failed integer NOT NULL DEFAULT 0,
 last_error_code text, PRIMARY KEY(tenant_id,agent)
);

CREATE TABLE cnb_event_retry (
 tenant_id text NOT NULL, agent text NOT NULL, project_id text NOT NULL, event_id text NOT NULL,
 event_revision integer NOT NULL, actor text NOT NULL, reason text NOT NULL CHECK(char_length(reason) BETWEEN 1 AND 2000),
 at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(tenant_id,agent,event_id,event_revision),
 FOREIGN KEY(tenant_id,agent,project_id,event_id) REFERENCES cnb_event(tenant_id,agent,project_id,id) ON DELETE CASCADE
);
