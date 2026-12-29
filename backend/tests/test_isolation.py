"""Office A tries to reach office B through every API route: see isolation_check.py."""
import subprocess
import sys
from pathlib import Path


def test_no_route_reaches_another_office():
    # Its own process and database: it copies the SQLite file back after every change.
    script = Path(__file__).with_name("isolation_check.py")
    result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=300)
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-2000:]
