# Frontend render smoke test
`render_smoke.mjs` loads the scripts of `index.html` in Node with a fake DOM, logs in and renders each route.
It needs only Node (no npm packages, no browser). It does not test clicks, forms or styling.

By hand, with the backend running:
`node frontend/tests/render_smoke.mjs --base http://127.0.0.1:8000 --email E --password P --routes '#dashboard,#cases'`

A route may end with `@tab` to open the page on that tab, e.g. `#client-ID@files`.

On the test database: `cd backend && .venv/bin/python -m pytest -q tests/test_frontend_smoke.py`
