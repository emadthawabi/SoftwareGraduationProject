-- Preserve inserted provisions and the evidence for consolidated wording.
ALTER TABLE units ADD COLUMN article_suffix TEXT NOT NULL DEFAULT '';
ALTER TABLE units ADD COLUMN article_status TEXT;
ALTER TABLE units ADD COLUMN historical_text TEXT;
ALTER TABLE units ADD COLUMN amendment_provenance JSONB NOT NULL DEFAULT '[]';
DROP INDEX units_article_no_uq;
CREATE UNIQUE INDEX units_article_no_uq ON units (maqam_id, article_no, article_suffix)
    WHERE kind = 'article';
