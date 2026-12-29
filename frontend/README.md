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
js/02-core.js                         Helpers, router, shared UI pieces (strips, tables, forms, drawer, toast, loading), API calls, attachments, event delegation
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
- **Keyboard and screen readers:** `a11y(root)` (02-core) runs after HTML is written into the page, the list, the
  search results or the overlay: `href` on `data-go` links, `tabindex` on clickable rows, names for checkboxes.
  Enter/Space click them. Call it if you write HTML somewhere else.
- **Overlay:** `openDrawer` / `openDialog` move and trap the focus and give it back on close. `closeOverlay()` closes
  at once (after a save); `dismissOverlay()` (scrim, ×, إلغاء, Escape, Back) asks first if something was typed.
- **Overlay buttons:** `openDrawer(title,form,fields,vals,attrs,{btn,cls,note})`: `btn` names the action (default
  «حفظ التعديلات»), `note` is a warning shown above the fields. The "discard changes?" question replaces the drawer's
  buttons; never open a dialog from a drawer or dialog.
- **Messages:** `fail(e)` writes the API's 422 errors under their fields, and uses an error toast for anything else.
  Error toasts stay until closed. After a save, use `say(m)` (screen readers only) when the page already shows the
  result, `created(m,page)` for a new row that may not be on the open page, and `toast(m,'success')` otherwise.
- **Loading:** a new page shows `skeleton(r,id)` (real components with grey blocks; keep its `SK` table in step with the
  pages). Redrawing the same page keeps the old content and the focused control until the new content is ready.
- **Status:** `state(text,cls)` is plain text, or a badge when `cls` is set. The `*_CLS` maps list only statuses that are
  not normal. Always keep the word: colour is never the only sign.
- **Primary button:** at most one per page (the page head's action) and one per drawer. `inl()` forms, card actions and
  the top bar use the normal button.
- **Numbers:** `money()` always has two decimals; numeric columns get `cls:'n'`. An empty value is `dash`.
- **Small conventions:** delete confirmations name the item; a filtered list's empty text goes through
  `emptyList(text,page)` (adds «مسح عوامل التصفية»); `a11y()` also writes DD/MM/YYYY beside date inputs.
- **Forms:** field schemas (mostly in `SCH`) drive the drawer forms; inline "quick add" forms use `inl()`.
- **Sub-items of a file** (procedures, required items, tasks, expenses, instalments, opponents, judgments, deadlines)
  have one entry each in `ITEM` and share `FORM.itemAdd/itemSave` and `ACT.itemEdit/itemDel/itemToggle`
  (used by cases, enforcement files and office files alike).
- **Styling:** `css/style.css` is ordered tokens → base → layout → components → pages. The warm palette is in `:root`
  at the top (`--accent`, the dark `--side-*` sidebar, soft/strong pairs for warn/bad); change colours there, not in the
  rules. The accent is only for links, the primary button and the active item. Secondary text is `--muted`; there are
  three font sizes (`--fs` 14, `--fs-l` 16, `--fs-xl` 24), none smaller, and an inner corner is the outer one minus the gap. Shadows are only on drawers, dialogs and menus.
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
- Also shared: `strip`/`stat`, `sessionTable`, `procList`, `reqList`, `requiredCard`, `fileProcCard`, `nextTaskCard`, `installmentsCard`, `invoiceTable`, `peopleCards`, `historyCard`, `auditTable`;
  `loadDirectory`/`userOpts`/`userName` for lawyers, `loadCaseOpts`/`caseOpts` for case selects.
- Attachments: `filesCard(title, path, rows, emptyText)` gives upload, preview, edit and delete.
- Ids are UUID strings: `route()` takes everything after the first `-` as the id, and passes it on only if it is a
  UUID (else «غير موجود»). Every id written into HTML goes through `esc()`; `api()` refuses a path with `..`, `//`,
  `?` or a backslash (query values go in `{query}`).
- One page holds one user's data: after a logout, or when another user logs in, the page reloads (`setUser`, and a
  `BroadcastChannel` for the other tabs).
- `tests/render_smoke.mjs` renders pages in Node against a running backend (see `tests/README.md`).

## Forms in an empty or read-only office
- A form that needs a client uses `clientFields()` and `clientFor()`: «عميل جديد» is one of its choices. A form that needs a case or another file calls `needFirst()`.
- A read-only office (`ME.read_only`) keeps only the page buttons in `LOOKING` (02-core.js). A new button that changes nothing must be added there.

## Known limits of this build
- Lists show 100 rows and a «عرض المزيد» button; selects load every row, 200 per request.
- The «غير مسموح» page is only a convenience: the API is what enforces admin rights.

## Other pages
- `owner/`: the owner pages (`/owner/`). They load `js/02-core.js` and nothing else of the office system. Login, cookie and
  API (`/api/platform`) are their own. They must never show data of an office beyond its name, state and totals.
- `site/`: the public pages (`/site/`), plain HTML with their own `site.css`. The system's name and phone number are in
  `site.js`; the name is also in the HTML files. `privacy.html` and `terms.html` are drafts: a lawyer completes them before
  the site is public. The pictures show sample data.
