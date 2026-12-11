-- Minimal scope metadata, never imported text. Rechecked before delivering private project discussions.
ALTER TABLE cnb_owner_dm_reply ADD COLUMN project_refs jsonb NOT NULL DEFAULT '[]'::jsonb;
-- Legacy prepared/history turns have no complete scope provenance. Preserve them, but do not reuse or send.
ALTER TABLE cnb_owner_dm_reply ADD COLUMN scope_checked boolean NOT NULL DEFAULT false;
