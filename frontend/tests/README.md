# Frontend render smoke test
`render_smoke.mjs` loads the scripts of `index.html` in Node with a fake DOM, logs in and renders each route.
It needs only Node (no npm packages, no browser). It does not test clicks, forms or styling.

By hand, with the backend running:
`node frontend/tests/render_smoke.mjs --base http://127.0.0.1:8000 --email E --password P --routes '#dashboard,#cases'`

A route may end with `@tab` to open the page on that tab, e.g. `#client-ID@files`.

A route in a `--routes-file` JSON list may also be an object:
`{"route":"#users","expect":[...],"absent":[...],"nav_expect":[...],"nav_absent":[...]}`.
`expect` / `absent` are texts the page must / must not show; `nav_expect` / `nav_absent` the same for the sidebar.

Security checks (see `backend/tests/test_frontend_security.py`): `"hostile":true` adds markup to every id the API
sends, `"fake":{"/api/path":json}` answers a call without the server, `"html_absent"` / `"no_requests"` are texts that
must not appear in the written HTML / the requested addresses, and `"run"` is code run in the page after it is drawn
that resolves to a list of problems.

A route also fails when any request answers 403 (no page may call what its user is not allowed to), or when a
`data-act`, `data-form`, `data-change` or `data-input` in the page has no handler. The same handler check runs
on the sidebar and top bar (the "جديد" menu).

On the test database: `cd backend && .venv/bin/python -m pytest -q tests/test_frontend_smoke.py`
It renders every page as an admin, then again as a lawyer, who must see «غير مسموح» on the admin pages.

Screenshots (needs Firefox): `cd backend && SCREENSHOTS_DIR=/abs/dir .venv/bin/python -m pytest -q -s tests/test_frontend_screens.py`
saves PNGs of the main pages to `/abs/dir/png`. They come from static HTML written by `render_smoke.mjs --snapshots DIR`
(one file per route that renders; the route `login` is the login screen).
