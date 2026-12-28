-- spec 012 FR-2 — priorities become P0 (highest) … P4: 0 -> P1, 1 -> P2, 2 -> P3,
-- more -> P4, in the documents and in the query column, which becomes text.
ALTER TABLE lcc.aggregates DROP COLUMN IF EXISTS priority;

UPDATE lcc.aggregates
   SET data = jsonb_set(data, '{priority}',
                        to_jsonb('P' || LEAST((data->>'priority')::integer + 1, 4)::text))
 WHERE collection IN ('epics', 'stories', 'tasks')
   AND jsonb_typeof(data->'priority') = 'number';

ALTER TABLE lcc.aggregates
    ADD COLUMN IF NOT EXISTS priority TEXT GENERATED ALWAYS AS (
        CASE WHEN collection IN ('initiatives', 'epics', 'stories', 'tasks')
             THEN data->>'priority' END) STORED;
