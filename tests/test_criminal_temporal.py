import copy
import os
import unittest
import uuid
from datetime import date
from pathlib import Path

from legal_rag.criminal_2026_text import EFFECTIVE, TEXT, operative
from legal_rag.reconcile_criminal import build
from legal_rag.source_policy import current_text_allowed, within_validity


class CriminalTemporalTests(unittest.TestCase):
    def test_validity_is_inclusive_at_start_exclusive_at_end(self):
        before, boundary = date(2027, 1, 17), date(2027, 1, 18)
        old = {"text": "Old provision", "valid_until": EFFECTIVE}
        new = {"text": "New provision", "valid_from": EFFECTIVE}
        self.assertTrue(current_text_allowed(old, before))
        self.assertFalse(current_text_allowed(old, boundary))
        self.assertFalse(current_text_allowed(new, before))
        self.assertTrue(current_text_allowed(new, boundary))
        self.assertTrue(within_validity({"text": "Unbounded"}, boundary))

    def test_explicit_operations_preserve_baseline_and_separate_bis(self):
        legs = [{"maqam_id": 20, "article_count": 486}, {"maqam_id": 2165, "article_count": 0}]
        units = [{"unit_id": f"maqam:20:art:{n}", "article_no": n,
                  "legislation": legs[0], "kind": "article", "text": "Retained source wording",
                  "flags": [], "order": n, "part": None, "chapter": None,
                  "verification": "verified_html"} for n in range(1, 487)]
        by_no = {u["article_no"]: u for u in units}
        by_no[72]["text"] = "1- Original first paragraph\n2- Original second paragraph"
        by_no[229]["text"] = "1- First\n2- Second\n3- Third\n4- Fourth"
        by_no[319]["text"] = "1- Retained paragraph\n2- Replaced paragraph"
        by_no[372]["text"] = "Before بهيئة مغايرة after"
        baseline = copy.deepcopy(units)
        pre, _ = build(units, legs, "a" * 64)
        post, _ = build(units, legs, "a" * 64, future=True)
        self.assertEqual(units, baseline)
        self.assertEqual([u["text"] for u in pre[:486]], [u["text"] for u in units])
        later = {u["unit_id"]: u for u in post}
        self.assertEqual(later["maqam:20:art:313"]["text"], by_no[313]["text"])
        self.assertEqual(later["maqam:20:art:313:bis"]["text"], operative(12))
        self.assertTrue(later["maqam:20:art:72"]["text"].startswith("1- Original first paragraph"))
        self.assertEqual(later["maqam:20:art:319"]["text"].splitlines()[0], "1- Retained paragraph")
        self.assertEqual(later["maqam:20:art:372"]["text"], "Before  after")
        for n in [245, 247, 306]:
            u = later[f"maqam:20:art:{n}"]
            self.assertEqual(u["historical_text"], by_no[n]["text"])
            self.assertFalse(current_text_allowed(u, date(2027, 1, 18)))
        self.assertEqual(len(TEXT), 19)
        for n in TEXT:
            self.assertFalse(current_text_allowed(later[f"maqam:2165:art:{n}"], date(2027, 1, 18)))


@unittest.skipUnless(os.getenv("LEGAL_RAG_TEST_DATABASE") == "1", "Requires opt-in PostgreSQL")
class TemporalStorageTests(unittest.TestCase):
    def test_expiry_removes_vector_links_without_deleting_cached_vectors(self):
        from psycopg import sql

        from legal_rag.db import connect

        migrations = Path(__file__).resolve().parents[1] / "database/migrations"
        vector = "[" + ",".join(["1"] + ["0"] * 1535) + "]"
        with connect() as conn:
            try:
                namespace = "test_temporal_" + uuid.uuid4().hex
                conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(namespace)))
                conn.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(sql.Identifier(namespace)))
                conn.execute("CREATE TABLE legislation (maqam_id integer, domain text, superseded_by integer, jurisdiction text)")
                conn.execute("CREATE TABLE units (unit_id text, maqam_id integer, searchable boolean)")
                conn.execute("CREATE TABLE chunks (chunk_id text, unit_id text, input_hash text, embedding_ready boolean)")
                conn.execute((migrations / "006_embedding_storage.sql").read_text(encoding="utf-8"))
                conn.execute((migrations / "008_temporal_validity.sql").read_text(encoding="utf-8"))
                conn.execute("INSERT INTO legislation VALUES (20,'criminal_procedure',NULL,'unknown')")
                conn.execute("INSERT INTO units(unit_id,maqam_id,searchable) VALUES ('old',20,TRUE)")
                conn.execute("INSERT INTO chunks VALUES ('chunk','old',%s,TRUE)", ("a" * 64,))
                conn.execute("INSERT INTO embedding_cache(provider,model,input_hash,token_count,embedding) VALUES ('google','gemini-embedding-001',%s,10,%s::vector)", ("a" * 64, vector))
                self.assertEqual(conn.execute("SELECT count(*) FROM chunk_embeddings").fetchone()[0], 1)
                conn.execute("UPDATE units SET valid_until=(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Hebron')::date")
                self.assertEqual(conn.execute("SELECT count(*) FROM current_units").fetchone()[0], 0)
                self.assertEqual(conn.execute("SELECT count(*) FROM chunk_embeddings").fetchone()[0], 0)
                self.assertEqual(conn.execute("SELECT count(*) FROM embedding_cache").fetchone()[0], 1)
                conn.execute("UPDATE units SET valid_until=NULL, valid_from=(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Hebron')::date+1")
                self.assertEqual(conn.execute("SELECT count(*) FROM current_units").fetchone()[0], 0)
                conn.execute("UPDATE units SET valid_from=(CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Hebron')::date")
                self.assertEqual(conn.execute("SELECT count(*) FROM current_units").fetchone()[0], 1)
            finally:
                conn.rollback()
