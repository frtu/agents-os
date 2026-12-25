-- spec 007 FR-2 — query columns for planning items, computed from `data` so
-- they always agree with the document. Read-only in SQL; NULL for every other
-- collection. Assignee is the display name; tasks keep their title in `name`.
ALTER TABLE lcc.aggregates
    ADD COLUMN IF NOT EXISTS source TEXT GENERATED ALWAYS AS (
        CASE WHEN collection IN ('initiatives', 'epics', 'stories', 'tasks')
             THEN data->>'source' END) STORED,
    ADD COLUMN IF NOT EXISTS title TEXT GENERATED ALWAYS AS (
        CASE WHEN collection IN ('initiatives', 'epics', 'stories', 'tasks')
             THEN COALESCE(data->>'title', data->>'name') END) STORED,
    ADD COLUMN IF NOT EXISTS content TEXT GENERATED ALWAYS AS (
        CASE WHEN collection IN ('initiatives', 'epics', 'stories', 'tasks')
             THEN data->>'description' END) STORED,
    ADD COLUMN IF NOT EXISTS assignee TEXT GENERATED ALWAYS AS (
        CASE WHEN collection IN ('initiatives', 'epics', 'stories', 'tasks')
             THEN data->'assignee'->>'display_name' END) STORED,
    ADD COLUMN IF NOT EXISTS priority INTEGER GENERATED ALWAYS AS (
        CASE WHEN collection IN ('initiatives', 'epics', 'stories', 'tasks')
             THEN (data->>'priority')::integer END) STORED,
    -- make_date, not a cast: text -> date is not immutable.
    ADD COLUMN IF NOT EXISTS estimated_time_of_arrival DATE GENERATED ALWAYS AS (
        CASE WHEN collection IN ('initiatives', 'epics', 'stories', 'tasks')
              AND data->>'estimated_time_of_arrival' ~ '^\d{4}-\d{2}-\d{2}$'
             THEN make_date(
                 substr(data->>'estimated_time_of_arrival', 1, 4)::integer,
                 substr(data->>'estimated_time_of_arrival', 6, 2)::integer,
                 substr(data->>'estimated_time_of_arrival', 9, 2)::integer) END) STORED;
