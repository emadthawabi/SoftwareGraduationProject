-- Half-open validity intervals: valid_from inclusive, valid_until exclusive.
-- Existing corpora have no bounds and keep their previous behavior.
ALTER TABLE units ADD COLUMN valid_from DATE;
ALTER TABLE units ADD COLUMN valid_until DATE;
ALTER TABLE units ADD CONSTRAINT units_valid_interval
    CHECK (valid_from IS NULL OR valid_until IS NULL OR valid_from < valid_until);

CREATE VIEW current_units AS
SELECT * FROM units
WHERE (valid_from IS NULL OR valid_from <= (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Hebron')::date)
  AND (valid_until IS NULL OR valid_until > (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Hebron')::date);

CREATE OR REPLACE VIEW chunk_embeddings AS
SELECT c.chunk_id, c.unit_id, l.domain, e.id AS embedding_id,
       e.provider, e.model, e.dimensions, e.task_type, e.normalization,
       e.request_version, e.input_hash, e.token_count, e.embedding, e.created_at
FROM chunks c
JOIN current_units u ON u.unit_id = c.unit_id
JOIN legislation l ON l.maqam_id = u.maqam_id
JOIN embedding_cache e ON e.input_hash = c.input_hash
WHERE c.embedding_ready AND u.searchable
  AND l.superseded_by IS NULL
  AND l.jurisdiction IS DISTINCT FROM 'repealed';
