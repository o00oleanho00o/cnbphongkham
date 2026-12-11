ALTER TABLE cnb_group_reply ADD COLUMN prepared_text text;
ALTER TABLE cnb_group_reply ADD COLUMN prepared_at timestamptz;
ALTER TABLE cnb_group_reply ADD COLUMN owner_identity_id text;
ALTER TABLE cnb_group_reply ADD COLUMN owner_command boolean NOT NULL DEFAULT false;
ALTER TABLE cnb_group_reply ADD COLUMN next_attempt_at timestamptz NOT NULL DEFAULT now();
CREATE INDEX cnb_group_reply_due ON cnb_group_reply(tenant_id,agent,next_attempt_at,created_at) WHERE status='pending';
