-- spec 007 FR-13, FR-14 — `estimated_time_of_arrival` becomes `eta`, in the
-- documents and as the query column; epics take the source of their initiative.
ALTER TABLE lcc.aggregates DROP COLUMN IF EXISTS estimated_time_of_arrival;

UPDATE lcc.aggregates
   SET data = (data - 'estimated_time_of_arrival')
              || jsonb_build_object('eta', data->'estimated_time_of_arrival')
 WHERE collection IN ('initiatives', 'stories', 'tasks')
   AND data ? 'estimated_time_of_arrival';

UPDATE lcc.aggregates e
   SET data = e.data || jsonb_build_object('source', i.data->'source')
  FROM lcc.aggregates i
 WHERE e.collection = 'epics' AND i.collection = 'initiatives'
   AND i.id = e.data->>'initiative_id' AND i.data ? 'source';

ALTER TABLE lcc.aggregates
    ADD COLUMN IF NOT EXISTS eta DATE GENERATED ALWAYS AS (
        CASE WHEN collection IN ('initiatives', 'epics', 'stories', 'tasks')
              AND data->>'eta' ~ '^\d{4}-\d{2}-\d{2}$'
             THEN make_date(
                 substr(data->>'eta', 1, 4)::integer,
                 substr(data->>'eta', 6, 2)::integer,
                 substr(data->>'eta', 9, 2)::integer) END) STORED;

COMMENT ON COLUMN lcc.aggregates.eta IS 'Estimated time of arrival';
