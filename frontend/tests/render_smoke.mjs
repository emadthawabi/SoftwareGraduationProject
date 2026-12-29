// Render smoke test: runs the frontend scripts in Node with a tiny fake DOM, logs in to a
// running backend and checks that every route renders. Uses only Node built-ins.
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';

const FRONTEND = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const TIMEOUT_MS = 15000;
const BAD_WORDS = [/\bundefined\b/, /\bNaN\b/, /\[object Object\]/, /Invalid Date/];

const { values: args } = parseArgs({ options: {
  base: { type: 'string' }, email: { type: 'string' }, password: { type: 'string' },
  routes: { type: 'string' }, 'routes-file': { type: 'string' },
  frontend: { type: 'string', default: FRONTEND },   // only for testing this script itself
  snapshots: { type: 'string' },                     // folder for one static HTML file per route
} });
const routes = args['routes-file']
  ? JSON.parse(fs.readFileSync(args['routes-file'], 'utf8'))
  : (args.routes || '#dashboard').split(',').map(r => r.trim()).filter(Boolean);
// a route is "#hash" or {route, expect, absent, nav_expect, nav_absent}: texts the page / sidebar must (not) show
const items = routes.map(r => typeof r === 'string' ? { route: r } : r);
if (!args.base || !args.email || !args.password) {
  console.error('usage: render_smoke.mjs --base URL --email E --password P [--routes a,b | --routes-file f.json] [--snapshots DIR]');
  process.exit(2);
}
const base = args.base.replace(/\/$/, '');

/* ----- errors raised anywhere in the page ----- */
let errors = [];
const describe = e => (e && e.stack ? e.stack.split('\n').slice(0, 4).join(' | ') : String(e));
process.on('unhandledRejection', e => errors.push('unhandled rejection: ' + describe(e)));
process.on('uncaughtException', e => errors.push('uncaught exception: ' + describe(e)));

/* ----- fetch with a small cookie jar ----- */
const jar = new Map();   // name -> {value, path}
let pending = 0;

function cookieMatches(cookiePath, urlPath) {
  return urlPath === cookiePath || urlPath.startsWith(cookiePath.replace(/\/?$/, '/'));
}

function storeCookie(line) {
  const [pair, ...attrs] = line.split(';').map(s => s.trim());
  const name = pair.slice(0, pair.indexOf('='));
  const value = pair.slice(pair.indexOf('=') + 1);
  const attr = key => attrs.find(a => a.toLowerCase().startsWith(key + '='))?.split('=')[1];
  if (value === '' || value === '""' || attr('max-age') === '0') jar.delete(name);
  else jar.set(name, { value, path: attr('path') || '/' });
}

/* ----- security checks: a log of the calls, canned answers, hostile ids ----- */
const requests = [];          // "METHOD /path?query", as the page asked for them
let fake = null;              // {"/api/path": json} answered without the server
const HOSTILE = '"><x-inj>';  // added to every id the API sends; no page may let it become an element
let hostile = false;
const poison = v => Array.isArray(v) ? v.map(poison) : v && typeof v === 'object'
  ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, /(^id|_id)$/.test(k) && typeof x === 'string' ? x + HOSTILE : poison(x)]))
  : v;
const json = (data, status) => new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } });

async function pageFetch(input, init = {}) {
  const url = new URL(input, base + '/');
  requests.push(`${init.method || 'GET'} ${url.pathname}${url.search}`);
  if (fake && url.pathname in fake) return json(fake[url.pathname], 200);
  if (hostile) {  // the server must still get the real id
    const strip = s => decodeURIComponent(s).replaceAll(HOSTILE, '');
    url.pathname = url.pathname.split('/').map(p => encodeURIComponent(strip(p))).join('/');
    for (const [k, v] of [...url.searchParams]) url.searchParams.set(k, v.replaceAll(HOSTILE, ''));
  }
  const headers = new Headers(init.headers);
  const cookies = [...jar].filter(([, c]) => cookieMatches(c.path, url.pathname)).map(([n, c]) => `${n}=${c.value}`);
  if (cookies.length) headers.set('Cookie', cookies.join('; '));
  pending++;
  try {
    const response = await fetch(url, { ...init, headers });
    response.headers.getSetCookie().forEach(storeCookie);
    if (response.status >= 500) errors.push(`server error ${response.status} from ${url.pathname}`);
    // no page may call an endpoint its user is not allowed to use
    if (response.status === 403) errors.push(`forbidden ${response.status} from ${url.pathname}`);
    if (hostile && /^application\/json/.test(response.headers.get('content-type') || '')) {
      return json(poison(await response.json()), response.status);
    }
    return response;
  } finally {
    pending--;
  }
}

/* ----- fake DOM ----- */
const elements = new Map();   // selector -> element
const listeners = {};         // window and document listeners, by event type
const addListener = (type, fn) => (listeners[type] ||= []).push(fn);
const removeListener = (type, fn) => { listeners[type] = (listeners[type] || []).filter(f => f !== fn); };

function fakeElement() {
  const attributes = {};
  const classes = new Set();
  return {
    innerHTML: '', textContent: '', value: '', hidden: false, style: {}, dataset: {},
    classList: {
      add: (...c) => c.forEach(x => classes.add(x)),
      remove: (...c) => c.forEach(x => classes.delete(x)),
      toggle: (c, on = !classes.has(c)) => { if (on) classes.add(c); else classes.delete(c); return on; },
      contains: c => classes.has(c),
    },
    setAttribute: (k, v) => { attributes[k] = String(v); },
    getAttribute: k => attributes[k] ?? null,
    removeAttribute: k => { delete attributes[k]; },
    appendChild: child => child, append() {}, prepend() {}, remove() {},
    addEventListener() {}, removeEventListener() {},
    focus() {}, blur() {}, click() {}, scrollIntoView() {},
    closest: () => null,
    querySelector: s => document.querySelector(s),
    querySelectorAll: () => [],
  };
}

const document = {
  title: '',
  body: fakeElement(),
  documentElement: fakeElement(),
  querySelector(selector) {
    if (!elements.has(selector)) elements.set(selector, fakeElement());
    return elements.get(selector);
  },
  querySelectorAll: () => [],
  getElementById: id => document.querySelector('#' + id),
  createElement: fakeElement,
  addEventListener: addListener,
  removeEventListener: removeListener,
};

/* ----- window / location / history ----- */
let hash = '';
const history = [];

function setHash(value) {
  const next = value && !String(value).startsWith('#') ? '#' + value : String(value);
  if (next === hash) return;
  history.push(hash);
  hash = next;
  // Like a browser: the event arrives after the current code finishes.
  setTimeout(() => (listeners.hashchange || []).forEach(fn => fn({ type: 'hashchange' })), 0);
}

const location = {
  get hash() { return hash; },
  set hash(value) { setHash(value); },
  get href() { return base + '/' + hash; },
  origin: base, pathname: '/', search: '',
  reload() { reloads++; },
};
let reloads = 0;

const context = vm.createContext({
  document, location,
  history: { back: () => setHash(history.pop() || ''), pushState() {}, replaceState() {} },
  fetch: pageFetch,
  addEventListener: addListener,
  removeEventListener: removeListener,
  console, setTimeout, clearTimeout, setInterval, clearInterval, queueMicrotask, structuredClone,
  URL, URLSearchParams, FormData, Blob, File, Headers, Response, Request, AbortController, TextEncoder,
  scrollY: 0, scrollTo() {}, innerWidth: 1280, reloadCount: () => reloads, requestLog: requests,
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  // records what the page tells its other tabs
  BroadcastChannel: class { posted = []; postMessage(m) { this.posted.push(m); } },
  requestAnimationFrame: cb => setTimeout(cb, 0),
});
// Math, JSON, Date, Promise and Intl already exist inside every vm context.
vm.runInContext('var window = globalThis, self = globalThis;', context);

/* ----- running the page ----- */
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

function withTimeout(promise, what) {
  let timer;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(`timeout waiting for ${what}`)), TIMEOUT_MS);
  });
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
}

// Wait until no request is running, so late renders and errors are counted.
async function settle() {
  const end = Date.now() + TIMEOUT_MS;
  do { await sleep(20); } while (pending > 0 && Date.now() < end);
  await sleep(20);
}

async function login() {
  const response = await pageFetch('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email: args.email, password: args.password }),
  });
  if (!response.ok) throw new Error(`login failed with status ${response.status}`);
}

function loadScripts() {
  const html = fs.readFileSync(path.join(args.frontend, 'index.html'), 'utf8');
  for (const [, src] of html.matchAll(/<script\b[^>]*\bsrc=["']([^"']+)["']/g)) {
    const file = path.join(args.frontend, src);
    try {
      vm.runInContext(fs.readFileSync(file, 'utf8'), context, { filename: file });
    } catch (e) {
      errors.push(`${src}: ${describe(e)}`);
    }
  }
}

// every data-act / form / change / input in the HTML needs a function that handles it
const HANDLERS = { act: 'ACT', form: 'FORM', change: 'CHG', input: 'INP' };
function missingHandlers(html) {
  const missing = new Set();
  for (const [, kind, name] of html.matchAll(/\bdata-(act|form|change|input)="([^"]*)"/g)) {
    if (typeof vm.runInContext(HANDLERS[kind], context)[name] !== 'function') missing.add(`data-${kind}="${name}"`);
  }
  return [...missing];
}

const isLogin = item => item.route === 'login';   // the login screen, not a "#hash" route
const loginOnly = items.every(isLogin);

async function boot() {
  if (!loginOnly) await login();
  loadScripts();
  const ready = vm.runInContext('window.appReady', context);
  if (typeof ready?.then !== 'function') errors.push('window.appReady is not a Promise');
  else await withTimeout(ready, 'window.appReady');
  await settle();
  if (loginOnly) return;
  if (document.querySelector('#app').innerHTML.includes('data-form="login"')) {
    errors.push('the login form is still shown after boot');
    return;
  }
  // the shell holds the "new" menu and the search box
  missingHandlers(document.querySelector('#app').innerHTML).forEach(x => errors.push('shell: no handler for ' + x));
}

// What a user can read: the text between tags, plus input values, placeholders and tooltips.
function visibleText(html) {
  const attributes = [...html.matchAll(/\b(?:value|placeholder|title)="([^"]*)"/g)].map(m => m[1]);
  return [html.replace(/<[^>]*>/g, ' '), ...attributes].join(' ');
}

function problemsIn(html, item) {
  const renderError = vm.runInContext('window.__renderError', context);
  const problems = [...errors];
  if (renderError) problems.push('render error: ' + describe(renderError));
  if (!html.trim()) problems.push('#page is empty');
  const text = visibleText(html);
  const nav = visibleText(document.querySelector('#nav').innerHTML);
  for (const x of item.expect || []) if (!text.includes(x)) problems.push(`missing text "${x}"`);
  for (const x of item.absent || []) if (text.includes(x)) problems.push(`unexpected text "${x}"`);
  for (const x of item.nav_expect || []) if (!nav.includes(x)) problems.push(`missing in sidebar "${x}"`);
  for (const x of item.nav_absent || []) if (nav.includes(x)) problems.push(`unexpected in sidebar "${x}"`);
  missingHandlers(html).forEach(x => problems.push('no handler for ' + x));
  for (const word of BAD_WORDS) {
    const found = text.match(word);
    if (found) {
      const near = text.slice(Math.max(0, found.index - 40), found.index + 40).replace(/\s+/g, ' ');
      problems.push(`"${found[0]}" in the page near: ${near}`);
    }
  }
  return problems;
}

async function renderRoute(item) {
  const { route } = item;
  errors = [];
  fake = item.fake || null;
  hostile = !!item.hostile;
  const from = requests.length;
  const page = document.querySelector('#page');
  page.innerHTML = '';
  vm.runInContext('window.__renderError = undefined', context);
  try {
    // "#route@tab" opens the page on that tab
    const at = route.indexOf('@');
    const hashPart = at < 0 ? route : route.slice(0, at), tab = at < 0 ? '' : route.slice(at + 1);
    vm.runInContext('pendingTab=null', context);
    if (tab) {
      const r = hashPart.replace(/^#/, '').split('-')[0];
      vm.runInContext(`ui.tab[${JSON.stringify(r)}]=${JSON.stringify(tab)};pendingTab=${JSON.stringify({ r, v: tab })};`, context);
    }
    location.hash = hashPart;
    await withTimeout(vm.runInContext('renderPage()', context), 'renderPage()');
    await settle();
  } catch (e) {
    errors.push(describe(e));
  }
  // "run": code run in the page after it is drawn; it resolves to a list of problems (or nothing)
  let found = [];
  if (item.run) {
    try {
      found = await withTimeout(vm.runInContext(`(async()=>{${item.run}})()`, context), 'run') || [];
      await settle();
    } catch (e) {
      errors.push(describe(e));
    }
  }
  const shown = ['#page', '#overlay', '#gresults', '#list', '#nav', '#app']
    .map(s => document.querySelector(s).innerHTML).join(' ');
  const made = requests.slice(from);
  const problems = [...problemsIn(page.innerHTML, item), ...found];
  for (const x of item.html_absent || []) if (shown.includes(x)) problems.push(`unexpected HTML "${x}"`);
  for (const x of item.no_requests || []) {
    const hit = made.find(r => r.includes(x));
    if (hit) problems.push(`unexpected request ${hit}`);
  }
  hostile = false;
  fake = null;
  return { problems, size: Buffer.byteLength(page.innerHTML) };
}

/* ----- static snapshots of what was rendered (for screenshots) ----- */
function snapshotName(route) {
  return route.replace(/#/g, '').replace(/@/g, '__').replace(/[^A-Za-z0-9_-]/g, '-').slice(0, 80);
}

// The fake DOM keeps one element per selector, so the shell, the sidebar and the page are put back together here.
function writeSnapshot(route) {
  let app = document.querySelector('#app').innerHTML;
  if (route !== 'login') {
    // function replacements: a "$" in the page must stay as it is
    app = app.replace('<nav id="nav"></nav>', () => `<nav id="nav">${document.querySelector('#nav').innerHTML}</nav>`)
      .replace('<main id="page"></main>', () => `<main id="page">${document.querySelector('#page').innerHTML}</main>`);
  }
  app = app.replace(/<script\b[\s\S]*?<\/script\s*>/gi, '');
  const css = pathToFileURL(path.resolve(args.frontend, 'css/style.css')).href;
  fs.mkdirSync(args.snapshots, { recursive: true });
  fs.writeFileSync(path.join(args.snapshots, snapshotName(route) + '.html'),
    `<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><link rel="stylesheet" href="${css}"></head>`
    + `<body><div class="app" id="app">${app}</div></body></html>`);
}

// Logs the page out (on the screen only) and checks what is left in #app.
async function renderLogin(item) {
  errors = [];
  try {
    vm.runInContext('window.__renderError = undefined; showLogin()', context);
    await settle();
  } catch (e) {
    errors.push(describe(e));
  }
  const html = document.querySelector('#app').innerHTML;
  return { problems: problemsIn(html, item), size: Buffer.byteLength(html) };
}

async function main() {
  const failed = [];
  const fail = (route, problems) => {
    failed.push(route);
    console.log(`FAIL ${route}  ${problems.join('; ')}`);
  };
  try {
    await boot();
  } catch (e) {
    errors.push(describe(e));
  }
  if (errors.length) {
    fail('boot', errors);   // no point rendering routes if the app did not start
  } else {
    // the login screen replaces the app, so it goes last
    for (const item of [...items.filter(i => !isLogin(i)), ...items.filter(isLogin)]) {
      const { route } = item;
      const { problems, size } = await (isLogin(item) ? renderLogin(item) : renderRoute(item));
      if (problems.length) fail(route, problems);
      else {
        console.log(`OK  ${route}  ${(size / 1024).toFixed(1)} kB`);
        if (args.snapshots) writeSnapshot(route);
      }
    }
  }
  console.log(JSON.stringify({ routes: items.length, failed }));
  // Exit explicitly (the page may have timers running), after the output is flushed.
  process.stdout.write('', () => process.exit(failed.length ? 1 : 0));
}

main();
