"""Opt-in suffix migration check, isolated and rolled back."""

import os
import unittest
import uuid
from pathlib import Path


@unittest.skipUnless(os.getenv("LEGAL_RAG_TEST_DATABASE") == "1", "Requires opt-in PostgreSQL")
class SuffixStorageTests(unittest.TestCase):
    def test_ordinary_and_bis_articles_coexist_and_duplicate_suffix_is_rejected(self):
        import psycopg
        from psycopg import sql

        from legal_rag.db import connect

        with connect() as conn:
            try:
                namespace = "test_suffix_" + uuid.uuid4().hex
                conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(namespace)))
                conn.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(sql.Identifier(namespace)))
                conn.execute("CREATE TABLE units (unit_id text PRIMARY KEY, maqam_id integer, article_no integer, kind text)")
                conn.execute("CREATE UNIQUE INDEX units_article_no_uq ON units(maqam_id,article_no) WHERE kind='article'")
                migration = Path(__file__).resolve().parents[1] / "database/migrations/007_article_suffix_and_provenance.sql"
                conn.execute(migration.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO units(unit_id,maqam_id,article_no,kind) VALUES ('ordinary',4,16,'article')")
                conn.execute("INSERT INTO units(unit_id,maqam_id,article_no,kind,article_suffix) VALUES ('inserted',4,16,'article','مكرر')")
                self.assertEqual(conn.execute("SELECT count(*) FROM units").fetchone()[0], 2)
                with self.assertRaises(psycopg.IntegrityError):
                    with conn.transaction():
                        conn.execute("INSERT INTO units(unit_id,maqam_id,article_no,kind,article_suffix) VALUES ('duplicate',4,16,'article','مكرر')")
            finally:
                conn.rollback()
