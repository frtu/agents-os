-- spec 007 FR-12 — id of the row one level up, computed from `data`:
-- task -> story, story -> epic, epic -> initiative. NULL for other rows.
ALTER TABLE lcc.aggregates
    ADD COLUMN IF NOT EXISTS parent_id TEXT GENERATED ALWAYS AS (
        CASE collection
             WHEN 'tasks'   THEN data->>'story_id'
             WHEN 'stories' THEN data->>'epic_id'
             WHEN 'epics'   THEN data->>'initiative_id' END) STORED;
