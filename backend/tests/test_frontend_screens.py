"""Screenshots of the real frontend pages, taken with headless Firefox. Skipped by default.

The app is rendered in Node against the test database, saved as static HTML and photographed.
To run (PNGs go to SCREENSHOTS_DIR/png):

    cd backend && SCREENSHOTS_DIR=/abs/dir TMPDIR=<dir> .venv/bin/python -m pytest -q -p no:warnings tests/test_frontend_screens.py -s
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.conftest import PASSWORD
from tests.test_frontend_smoke import SCRIPT, live_server, seed_admin_data, seed_data

pytestmark = pytest.mark.skipif(
    not (os.environ.get("SCREENSHOTS_DIR") and shutil.which("firefox") and shutil.which("node")),
    reason="set SCREENSHOTS_DIR (needs firefox and node) to take screenshots",
)


def screen_routes(ids):
    case, person, company_file = ids["case"]["id"], ids["person"]["id"], ids["office"]["id"]
    invoice, receipt, execution = ids["invoice"]["id"], ids["cheque"]["id"], ids["exec"]["id"]
    return ["#dashboard", "#cases",
            *[f"#case-{case}@{t}" for t in ("overview", "stages", "finance", "history")],
            "#sessions", "#clients", f"#client-{person}", "#invoices", f"#invoice-{invoice}",
            "#receipts", f"#receipt-{receipt}", "#expenses",
            "#exec", f"#exec-{execution}@payments", f"#exec-{execution}@handovers",
            "#office", f"#office-{company_file}@overview", f"#office-{company_file}@fees",
            "#users", "#settings", "#audit", "#lists", "login"]


def screenshot(page, png, profile, height):
    shutil.rmtree(profile, ignore_errors=True)
    profile.mkdir(parents=True)
    # lets a file:// stylesheet load fonts from a folder next to its own
    (profile / "user.js").write_text('user_pref("security.fileuri.strict_origin_policy", false);\n')
    png.unlink(missing_ok=True)
    result = subprocess.run(
        ["firefox", "--headless", "--profile", str(profile), "--no-remote", f"--window-size=1280,{height}",
         "--screenshot", str(png), page.as_uri()],
        capture_output=True, text=True, timeout=90,
    )
    assert png.is_file() and png.stat().st_size > 5 * 1024, f"no screenshot of {page.name}:\n{result.stderr}"


def test_screenshots(admin_client, tmp_path):
    out = Path(os.environ["SCREENSHOTS_DIR"]).resolve()
    html, png, profile = out / "html", out / "png", out / "profile"
    png.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(html, ignore_errors=True)  # no pages left over from an earlier run

    ids = seed_data(admin_client)
    seed_admin_data(admin_client)
    routes_file = tmp_path / "routes.json"
    routes_file.write_text(json.dumps(screen_routes(ids)), encoding="utf-8")
    with live_server() as base_url:
        result = subprocess.run(
            ["node", str(SCRIPT), "--base", base_url, "--email", "admin@example.com", "--password", PASSWORD,
             "--routes-file", str(routes_file), "--snapshots", str(html)],
            capture_output=True, text=True, encoding="utf-8", timeout=120,
        )
    assert result.returncode == 0, f"render smoke test failed:\n{result.stdout}\n{result.stderr}"

    pages = sorted(html.glob("*.html"))
    assert len(pages) == len(screen_routes(ids))
    for page in pages:
        screenshot(page, png / f"{page.stem}.png", profile, 900)
    # --screenshot cannot capture the full page, so two long pages also get a taller window
    for name in ("dashboard", f"case-{ids['case']['id']}__overview"):
        screenshot(html / f"{name}.html", png / f"{name}-tall.png", profile, 1600)
    shutil.rmtree(profile, ignore_errors=True)
    print(f"\nScreenshots: {png}")
