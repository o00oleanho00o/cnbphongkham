-- CNB has its own database and one owner workspace (tenant_id, agent).
-- The source/event stores below are canonical for CNB, never mirrored into legacy KB/CV.
CREATE TABLE cnb_project (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL,
 title text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
 customer text NOT NULL DEFAULT '', kind text NOT NULL DEFAULT 'project' CHECK (kind IN ('project','area','resource','inbox')),
 status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','archived')),
 timezone text NOT NULL DEFAULT 'Asia/Ho_Chi_Minh', retention_days integer CHECK (retention_days BETWEEN 1 AND 3650),
 revision integer NOT NULL DEFAULT 1, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY (tenant_id,agent,id)
);
CREATE TABLE cnb_person (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL, name text NOT NULL,
 aliases text NOT NULL DEFAULT '', revision integer NOT NULL DEFAULT 1,
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id,agent,id)
);
CREATE TABLE cnb_identity (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL, provider text NOT NULL,
 account text NOT NULL, external_id text NOT NULL, person_id text, is_owner boolean NOT NULL DEFAULT false,
 confirmed_by text NOT NULL, confirmed_at timestamptz NOT NULL DEFAULT now(),
 revision integer NOT NULL DEFAULT 1, PRIMARY KEY (tenant_id,agent,id),
 UNIQUE (tenant_id,agent,provider,account,external_id),
 FOREIGN KEY (tenant_id,agent,person_id) REFERENCES cnb_person(tenant_id,agent,id)
);
CREATE UNIQUE INDEX cnb_one_owner_identity ON cnb_identity(tenant_id,agent,provider,account) WHERE is_owner;
CREATE TABLE cnb_conversation (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL, project_id text NOT NULL,
 channel text NOT NULL, thread_id text NOT NULL, is_group boolean NOT NULL, title text NOT NULL DEFAULT '',
 listen boolean NOT NULL DEFAULT false, respond boolean NOT NULL DEFAULT false CHECK (respond = false),
 revision integer NOT NULL DEFAULT 1, approved_by text NOT NULL, approved_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY (tenant_id,agent,id), UNIQUE (tenant_id,agent,channel,thread_id,is_group),
 UNIQUE (tenant_id,agent,project_id,id),
 FOREIGN KEY (tenant_id,agent,project_id) REFERENCES cnb_project(tenant_id,agent,id)
);
CREATE TABLE cnb_event (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL, project_id text NOT NULL, conversation_id text NOT NULL,
 message_id text NOT NULL, sender_id text NOT NULL, sender_name text NOT NULL DEFAULT '',
 origin text NOT NULL CHECK (origin IN ('inbound','own','agent')), source_at timestamptz,
 received_at timestamptz NOT NULL DEFAULT now(), body text NOT NULL,
 status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','processed','review','dead_letter')),
 attempts integer NOT NULL DEFAULT 0, last_error text, revision integer NOT NULL DEFAULT 1,
 PRIMARY KEY (tenant_id,agent,id), UNIQUE (tenant_id,agent,conversation_id,message_id),
 FOREIGN KEY (tenant_id,agent,project_id,conversation_id) REFERENCES cnb_conversation(tenant_id,agent,project_id,id)
);
CREATE INDEX cnb_event_queue ON cnb_event(tenant_id,agent,status,received_at);
CREATE TABLE cnb_source (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL, project_id text NOT NULL,
 title text NOT NULL, format text NOT NULL CHECK (format IN ('txt','md','text')),
 body text NOT NULL, content_hash text NOT NULL, version integer NOT NULL DEFAULT 1,
 visibility text NOT NULL DEFAULT 'private' CHECK (visibility = 'private'),
 created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), revision integer NOT NULL DEFAULT 1,
 PRIMARY KEY (tenant_id,agent,id), UNIQUE (tenant_id,agent,project_id,id),
 UNIQUE (tenant_id,agent,project_id,content_hash),
 FOREIGN KEY (tenant_id,agent,project_id) REFERENCES cnb_project(tenant_id,agent,id)
);
CREATE TABLE cnb_fact (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL, project_id text NOT NULL, source_id text NOT NULL,
 statement text NOT NULL, quote text NOT NULL, line integer NOT NULL CHECK (line > 0),
 status text NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed','confirmed','rejected','archived','superseded')),
 revision integer NOT NULL DEFAULT 1, reviewed_by text, reviewed_at timestamptz, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY (tenant_id,agent,id),
 FOREIGN KEY (tenant_id,agent,project_id,source_id) REFERENCES cnb_source(tenant_id,agent,project_id,id) ON DELETE CASCADE
);
CREATE TABLE cnb_request (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL, project_id text NOT NULL,
 title text NOT NULL, event_id text, state text NOT NULL DEFAULT 'new'
 CHECK (state IN ('new','assessing','accepted','rejected','deferred','fulfilled','closed')),
 revision integer NOT NULL DEFAULT 1, created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id,agent,id),
 UNIQUE (tenant_id,agent,project_id,id), UNIQUE (tenant_id,agent,event_id),
 FOREIGN KEY (tenant_id,agent,project_id) REFERENCES cnb_project(tenant_id,agent,id),
 FOREIGN KEY (tenant_id,agent,event_id) REFERENCES cnb_event(tenant_id,agent,id) ON DELETE CASCADE
);
CREATE TABLE cnb_task (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL, project_id text NOT NULL, title text NOT NULL,
 kind text NOT NULL DEFAULT 'owner' CHECK (kind IN ('owner','human','assessment')),
 assignee_id text, source_id text, request_id text, due_at timestamptz,
 state text NOT NULL DEFAULT 'open' CHECK (state IN ('open','in_progress','waiting','deferred','reported_done','completed','canceled')),
 revision integer NOT NULL DEFAULT 1, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY (tenant_id,agent,id),
 FOREIGN KEY (tenant_id,agent,project_id) REFERENCES cnb_project(tenant_id,agent,id),
 FOREIGN KEY (tenant_id,agent,assignee_id) REFERENCES cnb_person(tenant_id,agent,id),
 FOREIGN KEY (tenant_id,agent,project_id,source_id) REFERENCES cnb_source(tenant_id,agent,project_id,id) ON DELETE CASCADE,
 FOREIGN KEY (tenant_id,agent,project_id,request_id) REFERENCES cnb_request(tenant_id,agent,project_id,id) ON DELETE CASCADE
);
CREATE TABLE cnb_commitment (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL, project_id text NOT NULL, source_id text NOT NULL,
 quote text NOT NULL, due_at timestamptz, status text NOT NULL DEFAULT 'recorded'
 CHECK (status IN ('recorded','active','fulfilled','missed','renegotiated','canceled')),
 revision integer NOT NULL DEFAULT 1, created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id,agent,id),
 FOREIGN KEY (tenant_id,agent,project_id,source_id) REFERENCES cnb_source(tenant_id,agent,project_id,id) ON DELETE CASCADE
);
CREATE TABLE cnb_inbox (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL, project_id text NOT NULL, reason text NOT NULL,
 entity_type text NOT NULL, entity_id text NOT NULL, state text NOT NULL DEFAULT 'open' CHECK (state IN ('open','resolved','dismissed')),
 resolution text NOT NULL DEFAULT '', revision integer NOT NULL DEFAULT 1, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY (tenant_id,agent,id), UNIQUE (tenant_id,agent,entity_type,entity_id,reason),
 FOREIGN KEY (tenant_id,agent,project_id) REFERENCES cnb_project(tenant_id,agent,id)
);
CREATE TABLE cnb_audit (
 tenant_id text NOT NULL, agent text NOT NULL, id bigint GENERATED ALWAYS AS IDENTITY,
 actor text NOT NULL, action text NOT NULL, entity_type text NOT NULL, entity_id text NOT NULL,
 at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id,agent,id)
);
