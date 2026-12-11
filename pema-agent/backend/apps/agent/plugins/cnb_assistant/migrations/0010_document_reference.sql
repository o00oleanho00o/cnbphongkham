ALTER TABLE cnb_source ADD COLUMN indexed_hash text;
ALTER TABLE cnb_source ADD COLUMN indexed_at timestamptz;
ALTER TABLE cnb_source ADD COLUMN line_count integer;
CREATE TABLE cnb_source_chunk (
 tenant_id text NOT NULL, agent text NOT NULL, project_id text NOT NULL, source_id text NOT NULL,
 chunk_no integer NOT NULL, line_start integer NOT NULL CHECK(line_start>0),
 line_end integer NOT NULL CHECK(line_end>=line_start), quote text NOT NULL,
 search_text text NOT NULL, source_hash text NOT NULL,
 PRIMARY KEY(tenant_id,agent,source_id,chunk_no),
 FOREIGN KEY(tenant_id,agent,project_id,source_id) REFERENCES cnb_source(tenant_id,agent,project_id,id) ON DELETE CASCADE
);
CREATE INDEX cnb_source_chunk_search ON cnb_source_chunk USING gin(to_tsvector('simple',search_text));
ALTER TABLE cnb_fact ADD COLUMN line_end integer CHECK(line_end>=line);
ALTER TABLE cnb_chat_turn ADD COLUMN citations jsonb NOT NULL DEFAULT '[]';
CREATE OR REPLACE FUNCTION cnb_redact_chat_on_source_delete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 UPDATE agent_rt.cnb_chat_turn t SET question='',answer='',citations='[]',status='redacted'
 FROM agent_rt.cnb_chat_session s
 WHERE (s.tenant_id,s.agent,s.id)=(t.tenant_id,t.agent,t.session_id)
 AND (s.tenant_id,s.agent,s.project_id)=(OLD.tenant_id,OLD.agent,OLD.project_id);
 UPDATE agent_rt.cnb_chat_session SET title='Cuộc trò chuyện đã ẩn'
 WHERE (tenant_id,agent,project_id)=(OLD.tenant_id,OLD.agent,OLD.project_id);
 RETURN OLD;
END;
$$;
