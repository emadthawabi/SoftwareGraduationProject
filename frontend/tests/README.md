# Frontend render smoke test
`render_smoke.mjs` loads the scripts of `index.html` in Node with a fake DOM, logs in and renders each route.
It needs only Node (no npm packages, no browser). It does not test clicks, forms or styling.

By hand, with the backend running:
`node frontend/tests/render_smoke.mjs --base http://127.0.0.1:8000 --email E --password P --routes '#dashboard,#cases'`

A route may end with `@tab` to open the page on that tab, e.g. `#client-ID@files`.

A route in a `--routes-file` JSON list may also be an object:
`{"route":"#users","expect":[...],"absent":[...],"nav_expect":[...],"nav_absent":[...]}`.
`expect` / `absent` are texts the page must / must not show; `nav_expect` / `nav_absent` the same for the sidebar.

A route also fails when any request answers 403 (no page may call what its user is not allowed to), or when a
`data-act`, `data-form`, `data-change` or `data-input` in the page has no handler. The same handler check runs
on the sidebar and top bar (the "جديد" menu).

On the test database: `cd backend && .venv/bin/python -m pytest -q tests/test_frontend_smoke.py`
It renders every page as an admin, then again as a lawyer, who must see «غير مسموح» on the admin pages.
