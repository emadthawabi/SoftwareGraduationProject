'use strict';
/* ===== helpers ===== */
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money=n=>'₪'+Number(n||0).toLocaleString('en-US',{maximumFractionDigits:2});  // the API sends "1500.00"
const moneyOr=n=>n===null||n===undefined||n===''?'<span class="faint">—</span>':money(n);
const num=n=>Number(n||0);
/* the office time zone: "today" and session times do not depend on the computer's zone */
const OFFICE_TZ='Asia/Hebron';
const _tzFmt=new Intl.DateTimeFormat('en-GB',{timeZone:OFFICE_TZ,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
function tzParts(date){const o={};for(const p of _tzFmt.formatToParts(date))o[p.type]=p.value;return {y:o.year,m:o.month,d:o.day,h:o.hour==='24'?'00':o.hour,mi:o.minute}}
const today=()=>{const p=tzParts(new Date());return `${p.y}-${p.m}-${p.d}`};
const localDate=iso=>{if(!iso)return '';const p=tzParts(new Date(iso));return `${p.y}-${p.m}-${p.d}`};
const localTime=iso=>{if(!iso)return '';const p=tzParts(new Date(iso));return `${p.h}:${p.mi}`};
const dtTime=iso=>iso?`${dt(localDate(iso))} <bdi class="num">${localTime(iso)}</bdi>`:'—';
/* office wall time -> UTC ISO string (for scheduled_at) */
function toIso(date,time){const [y,mo,d]=date.split('-').map(Number),[h,mi]=(time||'00:00').split(':').map(Number);
 const want=Date.UTC(y,mo-1,d,h,mi);let ts=want;
 for(let i=0;i<2;i++){const p=tzParts(new Date(ts));ts+=want-Date.UTC(+p.y,+p.m-1,+p.d,+p.h,+p.mi)}
 return new Date(ts).toISOString()}
const daysTo=d=>Math.round((new Date(d+'T00:00:00')-new Date(today()+'T00:00:00'))/864e5);
const rel=d=>{if(!d)return'';const n=daysTo(d);return n===0?'اليوم':n===1?'غداً':n===-1?'أمس':n>0?`بعد ${n} يوم`:`منذ ${-n} يوم`};
const dt=d=>d?`<bdi class="num">${esc(d)}</bdi>`:'—';
const dueTag=(due,done)=>{if(!due)return'<span class="muted">بلا موعد</span>';if(done)return dt(due);const n=daysTo(due);return `<span class="badge ${n<0?'bad':n<=3?'warn':''}">${dt(due)} · ${rel(due)}</span>`};
const isLate=(due,done)=>!done&&due&&daysTo(due)<0;
let _id=5000;const nid=()=>++_id;
const byId=(arr,id)=>arr.find(x=>String(x.id)===String(id));
const removeId=(arr,id)=>{const i=arr.findIndex(x=>String(x.id)===String(id));if(i>=0)arr.splice(i,1)};
const C=id=>byId(db.cases,id),CL=id=>byId(db.clients,id);
const clientName=id=>CL(id)?.name||'—';
const sum=(a,f)=>a.reduce((s,x)=>s+(f?f(x):x),0);
const badge=(t,k='')=>`<span class="badge ${k}">${esc(t)}</span>`;
const ICONS={home:'M3 11l9-8 9 8v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z',briefcase:'M3 7h18v13H3z M9 7V4h6v3 M3 13h18',users:'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M22 21v-2a4 4 0 0 0-3-3.87 M16 3.13a4 4 0 0 1 0 7.75',calendar:'M3 5h18v16H3z M3 10h18 M8 3v4 M16 3v4',receipt:'M5 3h14v18l-3-2-2 2-2-2-2 2-2-2-3 2z M9 8h6 M9 12h6',gavel:'M9 11l3 3L22 4 M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11',folder:'M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',wallet:'M3 7h18v12H3z M3 7l2-3h14l2 3 M16 13h2',pen:'M12 20h9 M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z',link:'M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7 M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7',plus:'M12 5v14 M5 12h14',search:'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16 M21 21l-4.3-4.3',trash:'M3 6h18 M8 6V4h8v2 M6 6l1 14h10l1-14',x:'M6 6l12 12 M18 6L6 18',chevron:'M15 18l-6-6 6-6',menu:'M3 6h18 M3 12h18 M3 18h18',upload:'M12 16V4 M7 9l5-5 5 5 M4 20h16',clip:'M21 12.5l-8.5 8.5a5 5 0 0 1-7-7L14 5.5a3.5 3.5 0 0 1 5 5l-8.5 8.5a2 2 0 0 1-3-3L15 8',check:'M5 12l5 5L20 7',alert:'M12 9v4 M12 17h.01 M10.3 3.9L2 18a2 2 0 0 0 1.7 3h16.6A2 2 0 0 0 22 18L13.7 3.9a2 2 0 0 0-3.4 0z',building:'M4 21V5l8-2 8 2v16 M9 21v-4h6v4 M8 9h2 M14 9h2 M8 13h2 M14 13h2',map:'M9 3L3 5v16l6-2 6 2 6-2V3l-6 2z M9 3v16 M15 5v16',scale:'M12 3v18 M5 7h14 M5 7l-3 7a3 3 0 0 0 6 0z M19 7l-3 7a3 3 0 0 0 6 0z M8 21h8',clock:'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20 M12 6v6l4 2',edit:'M12 20h9 M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z',inbox:'M22 12h-6l-2 3h-4l-2-3H2 M5.5 5h13l3.5 7v7a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-7z'};
const icon=(n,s)=>`<svg class="i" viewBox="0 0 24 24" ${s?`style="width:${s}px;height:${s}px"`:''}><path d="${ICONS[n]||''}"/></svg>`;
const fmtSize=n=>n>1048576?(n/1048576).toFixed(1)+' MB':Math.max(1,Math.round(n/1024))+' KB';
/* ===== server API ===== */
let ME=null;          // the logged-in user (MeOut), null when logged out
let META={enums:{}};  // {enums:{EnumName:[{value,label}]}} from /api/meta
const lbl=(name,value)=>META.enums[name]?.find(x=>x.value===value)?.label??value;
const opts=name=>(META.enums[name]||[]).map(x=>[x.value,x.label]);
async function loadMeta(){
 try{const m=await api('GET','/api/meta');META=m?.enums?m:{enums:{}}}
 catch(e){if(e.handled)throw e;META={enums:{}};console.warn('تعذّر تحميل /api/meta',e)}
}
/* handled=true means the login or change-password screen is already shown */
class ApiError extends Error{constructor(status,detail){super(typeof detail==='string'?detail:'HTTP '+status);this.status=status;this.detail=detail;this.handled=false}}
const ERR_DETAIL={'Invalid email or password':'البريد الإلكتروني أو كلمة المرور غير صحيحة','Current password is incorrect':'كلمة المرور الحالية غير صحيحة','New password must be different':'كلمة المرور الجديدة يجب أن تختلف عن الحالية','Not authenticated':'يجب تسجيل الدخول','Password change required':'يجب تغيير كلمة المرور','Admin only':'هذا الإجراء لمدير المكتب فقط','Allowed files: PDF, images, Word, Excel and text':'نوع الملف غير مسموح','File is empty':'الملف فارغ'};
const ERR_STATUS={0:'تعذّر الاتصال بالخادم',401:'يجب تسجيل الدخول',403:'غير مسموح',404:'غير موجود',409:'تعارض مع بيانات موجودة',413:'الملف أكبر من الحد المسموح',415:'نوع الملف غير مسموح',422:'البيانات المدخلة غير صحيحة',500:'حدث خطأ في الخادم'};
const ERR_PATTERNS=[[/^File is larger than (\d+) MB$/,m=>`الملف أكبر من ${m[1]} ميغابايت`]];
/* the Arabic label of a field in the open form, else its API name */
const fieldLabel=n=>$(`#overlay [name="${n}"]`)?.closest?.('.fld')?.querySelector?.('span')?.textContent?.replace(' *','')||n;
function textOf(detail){
 if(ERR_DETAIL[detail])return ERR_DETAIL[detail];
 for(const [pattern,make] of ERR_PATTERNS){const m=detail.match(pattern);if(m)return make(m)}
 return detail;
}
function invalidText(list){  // FastAPI validation errors: [{loc,msg,type}]
 const names=[...new Set(list.map(x=>x.loc?.[x.loc.length-1]).filter(n=>typeof n==='string'))].map(fieldLabel);
 return ERR_STATUS[422]+(names.length?` (${names.join('، ')})`:'');
}
function errorText(e){
 const d=e?.detail;
 if(typeof d==='string'&&d)return textOf(d);
 if(Array.isArray(d)&&d.length)return invalidText(d);
 return ERR_STATUS[e?.status]||(e?.status>=500?ERR_STATUS[500]:'حدث خطأ غير متوقع');
}
function fail(e){if(e?.handled)return;console.error(e);toast(errorText(e))}
function withQuery(path,query){
 const q=new URLSearchParams();
 for(const [k,v] of Object.entries(query||{}))if(v!==null&&v!==undefined&&v!=='')q.append(k,v);
 const s=q.toString();return s?path+'?'+s:path;
}
async function send(method,path,{query,body,form}={}){
 const o={method,credentials:'same-origin',headers:{}};
 if(form)o.body=form;  // the browser sets the Content-Type of a FormData itself
 else if(body!==undefined){o.headers['Content-Type']='application/json';o.body=JSON.stringify(body)}
 try{return await fetch(withQuery(path,query),o)}catch{throw new ApiError(0)}
}
async function readJson(res){if(res.status===204)return null;try{return await res.json()}catch{return null}}
let _refreshing=null;  // one refresh shared by all calls that got 401 together
function refreshLogin(){
 if(!_refreshing)_refreshing=send('POST','/api/auth/refresh')
  .then(async res=>{if(res.ok)ME=await readJson(res);return res.ok})
  .finally(()=>{_refreshing=null});
 return _refreshing;
}
async function api(method,path,options={}){
 let res=await send(method,path,options);
 if(res.status===401&&path!=='/api/auth/login'&&path!=='/api/auth/refresh'){
  if(await refreshLogin())res=await send(method,path,options);
  if(res.status===401){showLogin();const e=new ApiError(401,'Not authenticated');e.handled=true;throw e}
 }
 const data=await readJson(res);
 if(res.ok)return data;
 const e=new ApiError(res.status,data?.detail);
 if(res.status===403&&e.detail==='Password change required'){e.handled=true;showChangePassword()}
 throw e;
}
/* ===== ui state & routing ===== */
const ui={tab:{},f:{cases:{q:'',status:'',stage:'',lawyer:'',type:''},clients:{q:''},sessions:{when:'upcoming',status:''},invoices:{status:''},exec:{status:'',q:''},office:{q:'',kind:'',lawyer:'',status:'open'},expenses:{tab:'office'}},nav:false};
const PAGES={},LIST={},ACT={},FORM={},CHG={},INP={},TABS_DEFAULT={case:'overview',exec:'procedures',office:'overview',client:'cases'};
function route(){const h=(location.hash||'').replace(/^#/,'')||'dashboard';const i=h.indexOf('-'),r=i<0?h:h.slice(0,i),id=i<0?'':h.slice(i+1);return {r:PAGES[r]?r:'dashboard',id:id||null}}  // id stays a string (UUIDs contain dashes)
function go(h){if(location.hash==='#'+h)renderPage();else location.hash=h}
let _lastKey='',pendingTab=null;
const CONNECTED=new Set();  // route names whose page uses the API; the others show demo data
const demoNote=r=>CONNECTED.has(r)?'':'<div class="callout info demo-note">بيانات تجريبية — هذه الصفحة لم تُربط بالخادم بعد</div>';
const errorCard=e=>card('',empty(`${esc(errorText(e))}<div><button class="btn" data-act="retryPage">إعادة المحاولة</button></div>`,'alert'));
let _renderSeq=0;  // grows on every render, so a late answer for an old page is ignored
/* a page function returns HTML, or a Promise of HTML (pages that call the API) */
function renderPage(){
 if(!ME||!$('#page'))return Promise.resolve();
 const {r,id}=route();const key=r+'-'+id;
 if(key!==_lastKey){ui.tab[r]=(pendingTab&&pendingTab.r===r)?pendingTab.v:(TABS_DEFAULT[r]||'');pendingTab=null;_lastKey=key}
 const seq=++_renderSeq,y=window.scrollY,keepScroll=window.__keepScroll!==false;
 window.__renderError=null;
 const write=html=>{if(seq!==_renderSeq)return;$('#page').innerHTML=html;if(keepScroll)window.scrollTo(0,y)};
 const show=html=>write(demoNote(r)+html);
 const showError=e=>{if(seq!==_renderSeq||e?.handled)return;window.__renderError=e;console.error(e);write(errorCard(e))};
 let out;
 ROWS.clear();
 try{out=PAGES[r](id)}catch(e){syncNav(r);showError(e);return Promise.resolve()}
 syncNav(r);
 if(typeof out?.then!=='function'){show(out);return Promise.resolve()}
 $('#page').innerHTML=card('',empty('جارٍ التحميل…','clock'));
 return out.then(show).catch(showError);
}
/* ===== shared UI pieces ===== */
const head=({crumbs=[],title,sub='',actions=''})=>`<div class="pagehead"><div>${crumbs.length?`<div class="crumbs">${crumbs.map(c=>c.go?`<a data-go="${c.go}">${esc(c.t)}</a>`:`<span>${esc(c.t)}</span>`).join(' <span class="faint">/</span> ')}</div>`:''}<h1>${title}</h1>${sub?`<div class="sub">${sub}</div>`:''}</div><div class="actions">${actions}</div></div>`;
const card=(title,body,{actions='',pad=true}={})=>`<section class="card">${title?`<div class="ch"><h3>${title}</h3><div class="row gap-s">${actions}</div></div>`:''}${pad?`<div class="cb">${body}</div>`:body}</section>`;
const stat=({l,v,s='',cls='',go:g=''})=>`<${g?'button':'div'} class="stat ${cls}" ${g?`data-go="${g}"`:''}><div class="l">${l}</div><div class="v">${v}</div>${s?`<div class="s">${s}</div>`:''}</${g?'button':'div'}>`;
const empty=(t,ic='inbox')=>`<div class="empty">${icon(ic)}<div>${t}</div></div>`;
const tabsBar=(k,items,cur)=>`<div class="tabs">${items.map(([v,l,c])=>`<button class="tab ${cur===v?'active':''}" data-act="tab" data-k="${k}" data-v="${v}">${l}${c!=null?`<span class="count">${c}</span>`:''}</button>`).join('')}</div>`;
const seg=(act,items,cur,extra='')=>`<div class="seg">${items.map(([v,l])=>`<button class="${cur===v?'active':''}" data-act="${act}" data-v="${v}" ${extra}>${l}</button>`).join('')}</div>`;
const table=(cols,rows,{go:g,emptyText='لا توجد بيانات'}={})=>rows.length?`<div class="tablewrap"><table class="t"><thead><tr>${cols.map(c=>`<th class="${c.cls||''}">${c.h}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr ${g?`data-go="${g(r)}"`:''}>${cols.map(c=>`<td class="${c.cls||''}">${c.f(r)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:empty(emptyText);
const rowBtns=(editAct,delAct,id,extra='')=>`<div class="rowact">${extra}${editAct?`<button class="btn ghost icon" title="تعديل" data-act="${editAct}" data-id="${id}">${icon('edit',16)}</button>`:''}${delAct?`<button class="btn ghost icon" title="حذف" data-act="${delAct}" data-id="${id}">${icon('trash',16)}</button>`:''}</div>`;
const progress=p=>`<div class="progress"><i style="width:${Math.max(0,Math.min(100,p))}%"></i></div>`;
const dl=items=>`<dl class="dl">${items.map(([l,v,full])=>`<div class="${full?'full':''}"><dt>${l}</dt><dd>${v===''||v==null?'<span class="faint">—</span>':v}</dd></div>`).join('')}</dl>`;
/* form fields */
function fld(f,v={}){const val=v[f.k]??f.def??'';let ctl;const req=f.req?'required':'';
 if(f.type==='select'){let o=typeof f.opts==='function'?f.opts():f.opts;
  // keep a saved value that is no longer offered (e.g. a deactivated lawyer), so saving does not clear it
  if(val!==''&&val!=null&&!o.some(([a])=>String(a)===String(val)))o=[...o,[val,'(غير متاح حالياً)']];
  ctl=`<select name="${f.k}" ${req} ${f.chg?`data-change="${f.chg}"`:''}>${o.map(([a,b])=>`<option value="${esc(a)}" ${String(a)===String(val)?'selected':''}>${esc(b)}</option>`).join('')}</select>`}
 else if(f.type==='textarea')ctl=`<textarea name="${f.k}" placeholder="${esc(f.ph||'')}">${esc(val)}</textarea>`;
 else ctl=`<input name="${f.k}" type="${f.type||'text'}" ${f.type==='file'?'':`value="${esc(val)}"`} ${f.accept?`accept="${esc(f.accept)}"`:''} placeholder="${esc(f.ph||'')}" ${req} ${f.type==='number'?'min="0" step="any"':''}>`;
 return `<label class="fld ${f.full?'full':''} ${f.wide?'wide':''}"><span>${f.l}${f.req?' *':''}</span>${ctl}</label>`}
const inl=(form,fields,attrs='',btn='إضافة')=>`<form class="inline-form" data-form="${form}" ${attrs}>${fields.map(f=>fld(f)).join('')}<button class="btn primary">${icon('plus',16)} ${btn}</button></form>`;
/* overlay: drawer / dialog / toast */
function openDrawer(title,form,fields,vals,attrs=''){$('#overlay').innerHTML=`<div class="scrim" data-act="closeOverlay"></div><aside class="drawer"><div class="dh"><h2>${esc(title)}</h2><button class="btn ghost icon" data-act="closeOverlay">${icon('x')}</button></div><form data-form="${form}" ${attrs}><div class="dbody"><div class="form-grid">${fields.map(f=>fld(f,vals)).join('')}</div></div><div class="dfoot"><button class="btn primary">حفظ</button><button type="button" class="btn" data-act="closeOverlay">إلغاء</button></div></form></aside>`;$('#overlay').classList.add('show');setTimeout(()=>$('#overlay input:not([type=hidden]),#overlay select')?.focus(),50)}
function openDialog(html){$('#overlay').innerHTML=`<div class="scrim" data-act="closeOverlay"></div><div class="dialog">${html}</div>`;$('#overlay').classList.add('show')}
function confirmDlg(msg,fn,{title='تأكيد الحذف',btn='حذف',cls='danger'}={}){window.__confirm=fn;openDialog(`<h2>${esc(title)}</h2><p class="muted">${esc(msg)}</p><div class="dfoot"><button class="btn ${cls}" data-act="confirmYes">${esc(btn)}</button><button class="btn" data-act="closeOverlay">إلغاء</button></div>`)}
function closeOverlay(){$('#overlay').classList.remove('show');$('#overlay').innerHTML=''}
function toast(m){const t=document.createElement('div');t.className='toast';t.textContent=m;$('#toasts').appendChild(t);setTimeout(()=>t.remove(),2600)}
function preview(f){openDialog(`<h2>${esc(f.name)}</h2>${f.type?.startsWith('image/')?`<img src="${f.url}" alt="">`:'<div class="callout info">تم إرفاق الملف، ولا تتوفر معاينة لهذا النوع داخل الصفحة. في النظام الفعلي يمكن فتحه وتنزيله.</div>'}<div class="dfoot"><button class="btn" data-act="closeOverlay">إغلاق</button></div>`)}
const mkFile=f=>{const o={id:nid(),name:f.name,size:f.size,type:f.type||'',url:URL.createObjectURL(f),date:today()};window.__files=window.__files||{};window.__files[o.id]=o;return o};
function refresh(){return renderPage()}
/* ===== forms and pages that use the API ===== */
const clean=v=>Object.fromEntries(Object.entries(v).filter(([,x])=>!(x instanceof File)).map(([k,x])=>[k,typeof x==='string'&&x.trim()===''?null:x]));
const busy=(f,on)=>{const b=f?.querySelector?.('button:not([type=button])');if(b)b.disabled=on};
const debounce=(fn,ms)=>{let t;return (...a)=>{clearTimeout(t);t=setTimeout(()=>fn(...a),ms)}};
const isMissing=e=>e?.status===404||e?.status===422;
const notFound=(title,back,label)=>head({title,actions:`<button class="btn" data-go="${back}">${label}</button>`});
/* rows of the current page by id: the edit drawers read from here */
const ROWS=new Map();
const keep=(...a)=>{for(const x of a.flat())if(x&&x.id)ROWS.set(String(x.id),x);return a.length===1?a[0]:a};
/* LIST[r]() returns HTML or a Promise of HTML; only the latest answer is shown */
let _listSeq=0;
async function refreshList(){const {r}=route();if(!$('#list')||!LIST[r])return;const seq=++_listSeq;
 try{const html=await LIST[r]();if(seq===_listSeq&&$('#list'))$('#list').innerHTML=html}catch(e){if(seq===_listSeq)fail(e)}}
const refreshListSoon=debounce(refreshList,300);
/* caches: cleared only by dropCache; a failed load is not cached */
const CACHE={};
const cached=(key,load)=>CACHE[key]?Promise.resolve(CACHE[key]):load().then(x=>(CACHE[key]=x));
const dropCache=(...keys)=>keys.forEach(k=>delete CACHE[k]);
const loadClients=()=>cached('clients',()=>api('GET','/api/clients',{query:{limit:200}}));
const clientOpts=blank=>(blank?[['',typeof blank==='string'?blank:'—']]:[]).concat((CACHE.clients||[]).map(c=>[c.id,c.name]));
const loadLists=kind=>cached('list:'+kind,()=>api('GET','/api/lists',{query:{kind}}));
const listOpts=kind=>[['','— بدون تصنيف —']].concat((CACHE['list:'+kind]||[]).map(x=>[x.id,x.name]));
const optsBlank=(name,blank='—')=>[['',blank]].concat(opts(name));
const pick=(o,keys)=>Object.fromEntries(keys.filter(k=>k in o).map(k=>[k,o[k]]));
/* active users (lawyers and admins) for selects */
const loadDirectory=()=>cached('directory',()=>api('GET','/api/users/directory'));
const userOpts=(blank='—')=>[['',blank]].concat((CACHE.directory||[]).map(u=>[u.id,u.name]));
const userName=id=>id?((CACHE.directory||[]).find(u=>u.id===id)?.name||'—'):'—';
const loadCaseOpts=()=>cached('cases',()=>api('GET','/api/cases',{query:{limit:200}}));
const caseOpts=blank=>(blank?[['',typeof blank==='string'?blank:'—']]:[]).concat((CACHE.cases||[]).map(c=>[c.id,`${c.title} (${c.internal_no})`]));
/* status badges and file routes */
const STATUS_CLS={open:'info',on_hold:'warn',closed:'neutral'},PAY_CLS={paid:'ok',partial:'warn',unpaid:'bad'};
const statusBadge=s=>badge(lbl('MatterStatus',s),STATUS_CLS[s]||'');
const payBadge=s=>badge(lbl('PaymentStatus',s),PAY_CLS[s]||'');
const invoiceBadge=i=>i.status==='issued'?payBadge(i.payment_status):badge(lbl('InvoiceStatus',i.status),i.status==='cancelled'?'neutral':'warn');
const archivedBadge=x=>x?.archived_at?badge('مؤرشف','neutral'):'';
const MATTER_ROUTE={case:'case-',enforcement:'exec-',office:'office-'};
const matterGo=(type,id)=>MATTER_ROUTE[type]?MATTER_ROUTE[type]+id:'dashboard';
/* delegated events */
document.addEventListener('click',e=>{
 const a=e.target.closest('[data-act]');
 if(a){const fn=ACT[a.dataset.act];if(fn){if(a.tagName!=='INPUT')e.preventDefault();e.stopPropagation();fn(a.dataset,a,e)}return}
 const g=e.target.closest('[data-go]');if(g){closeMenus();if(g.dataset.tab){const r0=g.dataset.go.split('-')[0];pendingTab={r:r0,v:g.dataset.tab};ui.tab[r0]=g.dataset.tab}go(g.dataset.go);return}
 if(!e.target.closest('.menu'))closeMenus();if(!e.target.closest('.gsearch'))$('#gresults')&&($('#gresults').hidden=true)});
document.addEventListener('submit',e=>{const f=e.target.closest('form[data-form]');if(!f)return;e.preventDefault();const fn=FORM[f.dataset.form];if(fn){fn(Object.fromEntries(new FormData(f).entries()),f.dataset,f)}});
document.addEventListener('change',e=>{const a=e.target.closest('[data-change]');if(a&&CHG[a.dataset.change])CHG[a.dataset.change](a.dataset,a,e)});
document.addEventListener('input',e=>{const a=e.target.closest('[data-input]');if(a&&INP[a.dataset.input])INP[a.dataset.input](a.dataset,a,e)});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeOverlay()});
ACT.closeOverlay=closeOverlay;ACT.confirmYes=()=>{const f=window.__confirm;closeOverlay();f&&f()};
ACT.tab=d=>{ui.tab[d.k]=d.v;refresh()};
ACT.back=()=>history.back();
ACT.retryPage=()=>refresh();
/* ===== attachments ===== */
const fileUrl=(id,inline)=>`/api/attachments/${id}/file${inline?'?inline=true':''}`;
const isImage=m=>/^image\/(jpeg|png|webp)$/.test(m||'');
const isPreviewable=m=>isImage(m)||m==='application/pdf';
function upload(path,file,fields={}){const form=new FormData();form.append('file',file);
 for(const [k,v] of Object.entries(fields))if(v)form.append(k,v);return api('POST',path,{form})}
/* takes an API attachment; also the old mkFile objects (url/type/size) of the demo pages */
const fileChip=(a,delAct,attrs='')=>{const mime=a.mime_type??a.type??'',size=a.size_bytes??a.size??0,src=a.url||fileUrl(a.id,true);
 const pic=isImage(mime)||(a.url&&mime.startsWith('image/'))?`<img class="thumb" style="width:22px;height:22px" src="${src}" alt="">`:icon('clip',14);
 const del=delAct?`<button title="حذف" data-act="${delAct}" data-fid="${a.id}" ${attrs}>×</button>`:'';
 return `<span class="chip">${pic}<a data-act="viewFile" data-fid="${a.id}" ${attrs}>${esc(a.name)}</a><span class="faint">${fmtSize(size)}</span>${del}</span>`};
const attLink=(id,label='عرض الملف')=>id?`<a data-act="viewFile" data-fid="${id}">${icon('clip',14)} ${esc(label)}</a>`:'';
/* the server forbids frames (X-Frame-Options), so a PDF opens in a new window instead */
function showAttachment(a){const url=fileUrl(a.id,true);
 const body=isImage(a.mime_type)?`<img src="${url}" alt="">`:a.mime_type==='application/pdf'?`<iframe src="${url}" title="${esc(a.name)}" style="width:100%;height:60vh;border:0"></iframe>`:'<div class="callout info">لا تتوفر معاينة لهذا النوع داخل الصفحة. استخدم زر التنزيل.</div>';
 const open=isPreviewable(a.mime_type)?`<a class="btn" href="${url}" target="_blank" rel="noopener">فتح في نافذة جديدة</a>`:'';
 openDialog(`<h2>${esc(a.name)}</h2>${body}<div class="dfoot"><a class="btn primary" href="${fileUrl(a.id)}" download>تنزيل</a>${open}<button class="btn" data-act="closeOverlay">إغلاق</button></div>`)}
/* the GET also renews an expired login before <img> or the new window loads the file */
ACT.viewFile=async d=>{const old=window.__files?.[d.fid];if(old)return preview(old);
 try{showAttachment(await api('GET',`/api/attachments/${d.fid}`))}catch(e){fail(e)}};
const attRow=a=>`<div class="row"><div class="grow">${fileChip(a,'delAtt')}</div>${a.category_name?badge(a.category_name):''}<span class="small muted">أُرفق ${dt(localDate(a.created_at))}${a.uploaded_by_name?' · '+esc(a.uploaded_by_name):''}</span><button class="btn ghost icon" title="تعديل" data-act="editAtt" data-id="${a.id}">${icon('edit',16)}</button></div>`;
const filesCard=(title,path,rows,emptyText)=>card(title,rows.length?`<div class="list">${rows.map(attRow).join('')}</div>`:empty(emptyText,'clip'),{actions:`<label class="btn primary sm filebtn">${icon('upload',14)} إرفاق ملفات<input type="file" multiple data-change="uploadFiles" data-path="${path}"></label>`});
CHG.uploadFiles=async(d,el)=>{let n=0;
 for(const file of [...el.files]){try{await upload(d.path,file);n++}catch(e){fail(e)}}
 el.value='';if(n){toast(`تم رفع ${n} ملف`);refresh()}};
ACT.delAtt=d=>confirmDlg('حذف هذا المرفق؟ سيُزال من كل مكان مرتبط به.',async()=>{
 try{await api('DELETE',`/api/attachments/${d.fid}`);toast('تم حذف المرفق');refresh()}catch(e){fail(e)}});
ACT.editAtt=async d=>{
 try{await loadLists('attachment_category')}catch(e){return fail(e)}
 openDrawer('تعديل المرفق','saveAtt',[{k:'name',l:'اسم الملف',req:1,full:1},{k:'category_id',l:'التصنيف',type:'select',opts:()=>listOpts('attachment_category'),full:1}],ROWS.get(d.id),`data-id="${d.id}"`)};
FORM.saveAtt=async(v,d,f)=>{busy(f,true);
 try{await api('PATCH',`/api/attachments/${d.id}`,{body:{name:v.name,category_id:v.category_id||null}});toast('تم حفظ المرفق');closeOverlay();refresh()}
 catch(e){fail(e)}
 busy(f,false)};
const regFiles=a=>{window.__files=window.__files||{};a.forEach(f=>window.__files[f.id]=f)};
const closeMenus=()=>$$('.menu-pop').forEach(m=>m.hidden=true);
