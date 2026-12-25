# Legal Office Management – Frontend

Arabic (RTL) single-page frontend for a law-office management system.
Plain HTML + CSS + vanilla JavaScript. **No framework, no build step, no dependencies.**

## Run
The backend serves this folder from the same address as the API (so the login cookies work):
`cd backend && .venv/bin/uvicorn app.main:app --reload`, then open http://127.0.0.1:8000 and log in.
Opening `index.html` directly no longer works: every page needs the API and a logged-in user.
Pages that are not connected yet still show demo data from `js/01-data.js`, with a notice at the top.

## Structure
```
index.html
css/style.css                         Layout + grayscale design tokens
js/01-data.js                         Demo data (`db`) and constants (lawyers, statuses, stages)
js/02-core.js                         Helpers, router, shared UI pieces (tables, forms, drawer, toast), event delegation
js/03-shell.js                        Sidebar, top bar, global search, "New" menu
js/04-dashboard-cases.js              Shared file-page pieces, Dashboard, Cases list + detail, demo form schemas
js/05-sessions-clients-finance.js     Sessions, Clients (+detail), Invoices, Expenses
js/06-enforcement-office-files.js     Enforcement cases (+detail), Office files: general / companies / lands (+detail)
js/07-main.js                         Boot
```

## Pages (hash routes)
`#dashboard` `#cases` `#case-ID` `#sessions` `#clients` `#client-ID` `#invoices`
`#exec` `#exec-ID` `#office` `#office-ID` `#expenses`

## How it works
- **Routing:** `location.hash` -> `PAGES[name](id)` returns an HTML string -> rendered into `#page`.
- **Events:** one delegated listener per event type. Elements declare behaviour with data attributes:
  `data-go="case-1"` navigate, `data-act="name"` -> `ACT[name]`, `data-form="name"` -> `FORM[name]`,
  `data-change`/`data-input` -> `CHG`/`INP`. No inline JavaScript in templates.
- **Forms:** schemas in `SCH` (04-dashboard-cases.js) drive the drawer forms; inline "quick add" forms use `inl()`.
- **Sub-items of a file** (procedures, required items, tasks, expenses, instalments, opponents, judgments, deadlines)
  have one entry each in `ITEM` and share `FORM.itemAdd/itemSave` and `ACT.itemEdit/itemDel/itemToggle`.
  The demo pages still use `FORM.subAdd`, `ACT.subDel`, `ACT.subToggle`.
- **Styling:** layout only, in grayscale (no colors, no shadows). All colors are variables in `:root` at the top of `css/style.css`, so a color scheme can be added later by editing those values.

## Add a page
1. `PAGES.myPage = id => head({title:'...'}) + ...` and (for lists) `LIST.myPage`.
2. Add `ACT`/`FORM` handlers.
3. Add an entry to `NAV` in `03-shell.js`.

## Talking to the API
- `api(method, path, {query, body, form})` in `02-core.js` sends every request (cookies, JSON, uploads).
  An expired login is renewed once automatically; if that fails the login screen is shown.
- Errors become an `ApiError`; `fail(e)` shows its message, `errorText(e)` gives the Arabic text.
- `ME` is the logged-in user (with `office_name`); `META` holds the Arabic labels of every fixed list
  from `GET /api/meta` (`lbl(enum, value)`, `opts(enum)` for selects).
- A page function may return HTML or a Promise of HTML; `renderPage()` shows a loading card and an error
  card with a retry button. Add a page's route name to `CONNECTED` once it uses the API.
- Shared helpers (`02-core.js`): `today()`, `localDate`, `localTime`, `toIso` (office time zone Asia/Hebron);
  `money`, `moneyOr`, `num`; `clean`, `busy` for forms; `keep(rows)` / `ROWS` for edit drawers;
  `isMissing` / `notFound` for detail pages.
- A `LIST.x` function may return HTML or a Promise; `refreshList()` shows only the latest answer.
- Lists for selects are cached (`loadClients`, `loadLists`); call `dropCache` after a change.
- Also shared: `sessionTable`, `procList`, `reqList`, `installmentsCard`, `invoiceTable`, `peopleCards`, `historyCard`;
  `loadDirectory`/`userOpts`/`userName` for lawyers, `loadCaseOpts`/`caseOpts` for case selects.
- Attachments: `filesCard(title, path, rows, emptyText)` gives upload, preview, edit and delete.
- Ids are UUID strings: `route()` keeps everything after the first `-` as the id.
- `tests/render_smoke.mjs` renders pages in Node against a running backend (see `tests/README.md`).

## Known limits of this build
- Pages are being connected to the API one by one; the others still use demo data.
