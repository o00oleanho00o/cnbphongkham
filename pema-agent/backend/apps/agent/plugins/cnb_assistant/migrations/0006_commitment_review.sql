ALTER TABLE cnb_commitment ADD COLUMN source_line integer CHECK(source_line > 0);
ALTER TABLE cnb_commitment ADD COLUMN evidence_hash text;
ALTER TABLE cnb_commitment ADD COLUMN promisor_id text;
ALTER TABLE cnb_commitment ADD COLUMN beneficiary text NOT NULL DEFAULT '';
ALTER TABLE cnb_commitment ADD COLUMN due_confirmed boolean NOT NULL DEFAULT false;
ALTER TABLE cnb_commitment ADD COLUMN recorded_by text NOT NULL DEFAULT '';
ALTER TABLE cnb_commitment ADD CONSTRAINT cnb_commitment_project_key UNIQUE(tenant_id,agent,project_id,id);
ALTER TABLE cnb_commitment ADD CONSTRAINT cnb_commitment_person FOREIGN KEY(tenant_id,agent,promisor_id)
 REFERENCES cnb_person(tenant_id,agent,id);
CREATE UNIQUE INDEX cnb_commitment_evidence_once ON cnb_commitment(tenant_id,agent,project_id,evidence_hash)
 WHERE evidence_hash IS NOT NULL;

CREATE TABLE cnb_commitment_change (
 tenant_id text NOT NULL, agent text NOT NULL, id text NOT NULL, project_id text NOT NULL, commitment_id text NOT NULL,
 revision integer NOT NULL, from_status text NOT NULL, to_status text NOT NULL, actor text NOT NULL, reason text NOT NULL,
 at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(tenant_id,agent,id),
 UNIQUE(tenant_id,agent,commitment_id,revision),
 FOREIGN KEY(tenant_id,agent,project_id,commitment_id) REFERENCES cnb_commitment(tenant_id,agent,project_id,id) ON DELETE CASCADE
);
CREATE TRIGGER cnb_commitment_reports AFTER INSERT OR UPDATE OR DELETE ON cnb_commitment
 FOR EACH ROW EXECUTE FUNCTION cnb_invalidate_reports();
