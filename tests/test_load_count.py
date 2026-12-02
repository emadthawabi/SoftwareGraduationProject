"""Loader counts searchable by named column after provenance fields were added."""

import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from legal_rag.load import load


class LoadCountTests(unittest.TestCase):
    def test_procedure_count_with_mock_database(self):
        path = Path(__file__).resolve().parents[1] / "data/corpus/civil_and_commercial_procedure"
        if not path.exists():
            self.skipTest("Local corpus not supplied")
        with patch("legal_rag.load.connect", return_value=MagicMock()):
            result = load(path, 282)
        self.assertEqual(result["searchable"], 282)
        self.assertEqual(result["units"], 359)
