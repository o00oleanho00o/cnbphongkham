CREATE TABLE cnb_assistant_profile (
 tenant_id text NOT NULL, agent text NOT NULL, owner_subject text NOT NULL,
 owner_name text NOT NULL DEFAULT '', owner_role text NOT NULL DEFAULT '', address_owner_as text NOT NULL DEFAULT '',
 private_context text NOT NULL DEFAULT '', assistant_name text NOT NULL DEFAULT 'CNB Assistant',
 assistant_role text NOT NULL DEFAULT 'Trợ lý điều hành cá nhân', tone text NOT NULL DEFAULT 'professional',
 private_instructions text NOT NULL DEFAULT '', revision integer NOT NULL DEFAULT 1,
 updated_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(tenant_id,agent,owner_subject), UNIQUE(tenant_id,agent)
);
-- The owner is a workspace person, independently of any project or Zalo account.
CREATE TABLE cnb_workspace_owner (
 tenant_id text NOT NULL, agent text NOT NULL, person_id text NOT NULL,
 confirmed_by text NOT NULL, confirmed_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(tenant_id,agent),
 FOREIGN KEY(tenant_id,agent,person_id) REFERENCES cnb_person(tenant_id,agent,id)
);
DO $$ BEGIN
 IF EXISTS(SELECT 1 FROM cnb_identity WHERE is_owner GROUP BY tenant_id,agent HAVING count(DISTINCT person_id)>1) THEN
  RAISE EXCEPTION 'Conflicting workspace owners: review existing owner identity links before migrating';
 END IF;
END $$;
INSERT INTO cnb_workspace_owner(tenant_id,agent,person_id,confirmed_by)
 SELECT DISTINCT ON(tenant_id,agent) tenant_id,agent,person_id,confirmed_by
 FROM cnb_identity WHERE is_owner ORDER BY tenant_id,agent,confirmed_at,id;
ALTER TABLE cnb_person ADD COLUMN role_label text NOT NULL DEFAULT 'stakeholder'
 CHECK(role_label IN ('staff','customer','partner','stakeholder'));
ALTER TABLE cnb_conversation ADD COLUMN role_in_group text NOT NULL DEFAULT '';
ALTER TABLE cnb_conversation ADD COLUMN tone_in_group text NOT NULL DEFAULT 'inherit';
ALTER TABLE cnb_task ADD COLUMN command_event_id text;
ALTER TABLE cnb_task ADD CONSTRAINT cnb_task_command_once UNIQUE(tenant_id,agent,command_event_id);
ALTER TABLE cnb_task ADD CONSTRAINT cnb_task_command_event FOREIGN KEY(tenant_id,agent,command_event_id) REFERENCES cnb_event(tenant_id,agent,id) ON DELETE CASCADE;
