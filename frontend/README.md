# Legal Office Management – Frontend

Arabic (RTL) single-page frontend for a law-office management system.
Plain HTML + CSS + vanilla JavaScript. **No framework, no build step, no dependencies.**

## Run
The backend serves this folder from the same address as the API (so the login cookies work):
`cd backend && .venv/bin/uvicorn app.main:app --reload`, then open http://127.0.0.1:8000 and log in.
Opening `index.html` directly no longer works: every page needs the API and a logged-in user.

## Structure
```
index.html
css/style.css                         Design tokens (warm palette), layout and components
fonts/                                Bundled IBM Plex Sans Arabic (woff2) and its OFL license
js/02-core.js                         Helpers, router, shared UI pieces (tables, forms, drawer, toast), API calls, attachments, event delegation
js/03-shell.js                        Login screens, sidebar, top bar, global search, "New" menu
js/04-dashboard-cases.js              Shared file-page pieces, Dashboard, Cases list + detail
js/05-sessions-clients-finance.js     Sessions, Clients (+detail), Invoices, Receipts, Expenses
js/06-enforcement-office-files.js     Enforcement files (+detail), Office files: general / companies / lands (+detail)
js/07-admin.js                        Admin pages: users, office settings, audit log, lists
js/08-main.js                         Boot
tests/                                Render smoke test (Node, see tests/README.md)
```

## Pages (hash routes)
`#dashboard` `#cases` `#case-ID` `#sessions` `#clients` `#client-ID` `#invoices` `#invoice-ID`
`#receipts` `#receipt-ID` `#exec` `#exec-ID` `#office` `#office-ID` `#expenses`
`#users` `#settings` `#audit` `#lists`

An unknown route shows the dashboard. `#users`, `#settings`, `#audit` and `#lists` are for admins only:
they are in the الإدارة sidebar group, and anyone else gets a «غير مسموح» page without any API call (`adminOnly`).

## How it works
- **Routing:** `location.hash` -> `PAGES[name](id)` returns an HTML string -> rendered into `#page`.
- **Events:** one delegated listener per event type. Elements declare behaviour with data attributes:
  `data-go="case-1"` navigate, `data-act="name"` -> `ACT[name]`, `data-form="name"` -> `FORM[name]`,
  `data-change`/`data-input` -> `CHG`/`INP`. No inline JavaScript in templates.
- **Forms:** field schemas (mostly in `SCH`) drive the drawer forms; inline "quick add" forms use `inl()`.
- **Sub-items of a file** (procedures, required items, tasks, expenses, instalments, opponents, judgments, deadlines)
  have one entry each in `ITEM` and share `FORM.itemAdd/itemSave` and `ACT.itemEdit/itemDel/itemToggle`
  (used by cases, enforcement files and office files alike).
- **Styling:** `css/style.css` is ordered tokens → base → layout → components → pages. The warm palette is in `:root`
  at the top (`--apricot` … `--accent`, the dark `--side-*` sidebar, soft/strong pairs for ok/warn/bad/info); change
  colours there, not in the rules. `--faint` is for icons only, and text on tinted fills uses `--charcoal`, so small
  text keeps a 4.5:1 contrast. Shadows are only on drawers, dialogs and menus.
- **Font:** IBM Plex Sans Arabic (400–700, `arabic` and `latin` subsets) is bundled in `fonts/` with its license
  (`OFL.txt`). The server's content policy does not allow fonts from other sites, so do not link Google Fonts.

## Add a page
1. `PAGES.myPage = id => head({title:'...'}) + ...` and (for lists) `LIST.myPage`.
2. Add `ACT`/`FORM` handlers.
3. Add an entry to `NAV` in `03-shell.js` (a group with `admin:true` is shown to admins only; wrap such a page in
   `adminOnly(...)`). A new "جديد" menu entry goes in `NEW_MENU` (entries with a 4th item are admin-only);
   its `ACT` handler is called without any data, so it must open its drawer from any page.

## Talking to the API
- `api(method, path, {query, body, form})` in `02-core.js` sends every request (cookies, JSON, uploads).
  An expired login is renewed once automatically; if that fails the login screen is shown.
- Errors become an `ApiError`; `fail(e)` shows its message, `errorText(e)` gives the Arabic text.
- `ME` is the logged-in user (with `office_name`); `META` holds the Arabic labels of every fixed list
  from `GET /api/meta` (`lbl(enum, value)`, `opts(enum)` for selects).
- A page function may return HTML or a Promise of HTML; `renderPage()` shows a loading card and an error
  card with a retry button.
- `isAdmin()` checks the role; call `refreshShell()` after changing `ME` (own name, office name) to redraw
  the sidebar, top bar and page. `META.audit_tables` lists the record types of the audit log.
- Shared helpers (`02-core.js`): `today()`, `localDate`, `localTime`, `toIso` (office time zone Asia/Hebron);
  `money`, `moneyOr`, `num`; `clean`, `busy` for forms; `keep(rows)` / `ROWS` for edit drawers;
  `isMissing` / `notFound` for detail pages.
- A `LIST.x` function may return HTML or a Promise; `refreshList()` shows only the latest answer.
- Lists for selects are cached (`loadClients`, `loadLists`); call `dropCache` after a change.
- Also shared: `sessionTable`, `procList`, `reqList`, `installmentsCard`, `invoiceTable`, `peopleCards`, `historyCard`, `auditTable`;
  `loadDirectory`/`userOpts`/`userName` for lawyers, `loadCaseOpts`/`caseOpts` for case selects.
- Attachments: `filesCard(title, path, rows, emptyText)` gives upload, preview, edit and delete.
- Ids are UUID strings: `route()` keeps everything after the first `-` as the id.
- `tests/render_smoke.mjs` renders pages in Node against a running backend (see `tests/README.md`).

## Known limits of this build
- The audit details show the database field names and raw values.
- User lists and select lists load at most 200 rows.
- The «غير مسموح» page is only a convenience: the API is what enforces admin rights.
