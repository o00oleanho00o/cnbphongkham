ALTER TABLE cnb_conversation DROP CONSTRAINT cnb_conversation_respond_check;
ALTER TABLE cnb_conversation ADD COLUMN reply_note text NOT NULL DEFAULT '';
ALTER TABLE cnb_conversation ADD COLUMN share_expires_at timestamptz;
ALTER TABLE cnb_conversation ADD CONSTRAINT cnb_group_reply_policy CHECK (
 NOT respond OR (listen AND is_group AND length(reply_note) BETWEEN 1 AND 8000 AND share_expires_at IS NOT NULL)
);
CREATE TABLE cnb_group_reply (
 tenant_id text NOT NULL, agent text NOT NULL, event_id text NOT NULL,
 conversation_revision integer NOT NULL,
 status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','provider_sent','unknown','canceled','failed')),
 created_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
 error_code text,
 PRIMARY KEY(tenant_id,agent,event_id),
 FOREIGN KEY(tenant_id,agent,event_id) REFERENCES cnb_event(tenant_id,agent,id) ON DELETE CASCADE
);
CREATE INDEX cnb_group_reply_pending ON cnb_group_reply(tenant_id,agent,status,created_at);
