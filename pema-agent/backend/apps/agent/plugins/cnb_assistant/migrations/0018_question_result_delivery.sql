-- Optional private owner receipt. The source stays canonical; no copied reply payload here.
CREATE TABLE cnb_question_delivery (
 tenant_id text NOT NULL,agent text NOT NULL,question_id text NOT NULL,
 identity_id text,access_revision integer,
 status text NOT NULL DEFAULT 'awaiting_result' CHECK(status IN ('awaiting_result','queued','sending','provider_sent','unknown','blocked','canceled','expired')),
 revision integer NOT NULL DEFAULT 1,created_at timestamptz NOT NULL DEFAULT now(),
 ready_at timestamptz,finished_at timestamptz,retain_until timestamptz NOT NULL,
 event_id text,event_hash text,outcome text,error_code text,
 PRIMARY KEY(tenant_id,agent,question_id),
 FOREIGN KEY(tenant_id,agent,question_id) REFERENCES cnb_group_question(tenant_id,agent,id) ON DELETE CASCADE,
 FOREIGN KEY(tenant_id,agent,identity_id) REFERENCES cnb_identity(tenant_id,agent,id) ON DELETE SET NULL(identity_id),
 FOREIGN KEY(tenant_id,agent,event_id) REFERENCES cnb_event(tenant_id,agent,id) ON DELETE SET NULL(event_id)
);
CREATE INDEX cnb_question_delivery_queue ON cnb_question_delivery(tenant_id,agent,status,created_at);
