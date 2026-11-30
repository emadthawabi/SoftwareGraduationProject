import os
import tempfile
from pathlib import Path

TEST_DB = Path(tempfile.gettempdir()) / "legal_office_test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["JWT_SECRET"] = "test-secret-not-used-in-production-000000"
