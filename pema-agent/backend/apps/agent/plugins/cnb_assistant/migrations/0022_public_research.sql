-- Explicit owner Web research; outside text is reference, never approved knowledge.
CREATE TABLE cnb_research (
 tenant_id text NOT NULL,agent text NOT NULL,id text NOT NULL,project_id text NOT NULL,owner_subject text NOT NULL,
 request_key text NOT NULL,input_hash text NOT NULL,mode text NOT NULL CHECK(mode IN ('search','url')),
 query text NOT NULL CHECK(char_length(query) BETWEEN 1 AND 2000),status text NOT NULL CHECK(status IN ('searching','ready','failed')),
 results jsonb NOT NULL DEFAULT '[]',fetch_count integer NOT NULL DEFAULT 0 CHECK(fetch_count BETWEEN 0 AND 3),
 error_code text,created_at timestamptz NOT NULL DEFAULT now(),finished_at timestamptz,retain_until timestamptz NOT NULL,
 PRIMARY KEY(tenant_id,agent,id),UNIQUE(tenant_id,agent,project_id,id),UNIQUE(tenant_id,agent,owner_subject,request_key),
 FOREIGN KEY(tenant_id,agent,project_id) REFERENCES cnb_project(tenant_id,agent,id) ON DELETE CASCADE
);
CREATE INDEX cnb_research_owner ON cnb_research(tenant_id,agent,owner_subject,created_at);
CREATE TABLE cnb_research_page (
 tenant_id text NOT NULL,agent text NOT NULL,id text NOT NULL,project_id text NOT NULL,research_id text NOT NULL,
 url text NOT NULL,url_hash text NOT NULL,final_url text NOT NULL DEFAULT '',title text NOT NULL DEFAULT '',
 status text NOT NULL CHECK(status IN ('reading','ready','failed')),body text NOT NULL DEFAULT '' CHECK(char_length(body)<=12000),
 cut boolean NOT NULL DEFAULT false,source_id text,error_code text,
 created_at timestamptz NOT NULL DEFAULT now(),finished_at timestamptz,
 PRIMARY KEY(tenant_id,agent,id),UNIQUE(tenant_id,agent,research_id,url_hash),
 FOREIGN KEY(tenant_id,agent,project_id,research_id) REFERENCES cnb_research(tenant_id,agent,project_id,id) ON DELETE CASCADE,
 FOREIGN KEY(tenant_id,agent,project_id,source_id) REFERENCES cnb_source(tenant_id,agent,project_id,id) ON DELETE SET NULL (source_id)
);
