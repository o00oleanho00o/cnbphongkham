-- One owner-reviewed follow-up. Orphans stay round two and cannot become ordinary roots.
ALTER TABLE cnb_group_question ADD COLUMN round_number integer NOT NULL DEFAULT 1 CHECK(round_number IN (1,2));
ALTER TABLE cnb_group_question ADD COLUMN parent_question_id text;
ALTER TABLE cnb_group_question ADD COLUMN parent_revision integer;
ALTER TABLE cnb_group_question ADD COLUMN parent_reply_event_id text;
ALTER TABLE cnb_group_question ADD COLUMN parent_reply_hash text;
ALTER TABLE cnb_group_question ADD CONSTRAINT cnb_question_parent
 FOREIGN KEY(tenant_id,agent,parent_question_id) REFERENCES cnb_group_question(tenant_id,agent,id)
 ON DELETE SET NULL(parent_question_id);
CREATE UNIQUE INDEX cnb_question_one_followup ON cnb_group_question(tenant_id,agent,parent_question_id)
 WHERE parent_question_id IS NOT NULL;
ALTER TABLE cnb_group_question ADD CONSTRAINT cnb_question_followup_shape CHECK(
 (round_number=1 AND parent_question_id IS NULL AND parent_revision IS NULL AND parent_reply_event_id IS NULL AND parent_reply_hash IS NULL)
 OR (round_number=2 AND parent_revision IS NOT NULL AND parent_reply_event_id IS NOT NULL AND parent_reply_hash IS NOT NULL AND parent_reply_hash ~ '^[a-f0-9]{64}$')
);
CREATE FUNCTION cnb_followup_retention() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 UPDATE agent_rt.cnb_group_question SET retain_until=least(retain_until,NEW.retain_until)
 WHERE tenant_id=NEW.tenant_id AND agent=NEW.agent AND parent_question_id=NEW.id AND retain_until>NEW.retain_until;
 UPDATE agent_rt.cnb_publication SET retain_until=least(retain_until,NEW.retain_until)
 WHERE tenant_id=NEW.tenant_id AND agent=NEW.agent AND id=NEW.publication_id;
 UPDATE agent_rt.cnb_question_delivery SET retain_until=least(retain_until,NEW.retain_until)
 WHERE tenant_id=NEW.tenant_id AND agent=NEW.agent AND question_id=NEW.id;
 RETURN NEW;
END;
$$;
CREATE TRIGGER cnb_followup_retention_change AFTER UPDATE OF retain_until ON cnb_group_question
 FOR EACH ROW WHEN (NEW.retain_until<OLD.retain_until) EXECUTE FUNCTION cnb_followup_retention();
