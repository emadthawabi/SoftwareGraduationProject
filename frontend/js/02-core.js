'use strict';
/* ===== helpers ===== */
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
/* isolated left-to-right (U+2066 … U+2069), so ₪ stays on the same side inside Arabic text */
const money=n=>'\u2066₪'+Number(n||0).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2})+'\u2069';  // the API sends "1500.00"
/* the one sign for an empty value */
const dash='<span class="muted">—</span>';
const moneyOr=n=>n===null||n===undefined||n===''?dash:money(n);
const num=n=>Number(n||0);
/* the office time zone: "today" and session times do not depend on the computer's zone */
const OFFICE_TZ='Asia/Hebron';
const _tzFmt=new Intl.DateTimeFormat('en-GB',{timeZone:OFFICE_TZ,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
function tzParts(date){const o={};for(const p of _tzFmt.formatToParts(date))o[p.type]=p.value;return {y:o.year,m:o.month,d:o.day,h:o.hour==='24'?'00':o.hour,mi:o.minute}}
const today=()=>{const p=tzParts(new Date());return `${p.y}-${p.m}-${p.d}`};
const localDate=iso=>{if(!iso)return '';const p=tzParts(new Date(iso));return `${p.y}-${p.m}-${p.d}`};
const localTime=iso=>{if(!iso)return '';const p=tzParts(new Date(iso));return `${p.h}:${p.mi}`};
const dtTime=iso=>iso?`${dt(localDate(iso))} <bdi class="num">${localTime(iso)}</bdi>`:dash;
/* office wall time -> UTC ISO string (for scheduled_at) */
function toIso(date,time){const [y,mo,d]=date.split('-').map(Number),[h,mi]=(time||'00:00').split(':').map(Number);
 const want=Date.UTC(y,mo-1,d,h,mi);let ts=want;
 for(let i=0;i<2;i++){const p=tzParts(new Date(ts));ts+=want-Date.UTC(+p.y,+p.m-1,+p.d,+p.h,+p.mi)}
 return new Date(ts).toISOString()}
const daysTo=d=>Math.round((new Date(d+'T00:00:00')-new Date(today()+'T00:00:00'))/864e5);
const daysText=n=>n===1?'يوم واحد':n===2?'يومين':n%100>=3&&n%100<=10?`${n} أيام`:n%100>10?`${n} يوماً`:`${n} يوم`;
const rel=d=>{if(!d)return'';const n=daysTo(d);return n===0?'اليوم':n===1?'غداً':n===-1?'أمس':n>0?'بعد '+daysText(n):'منذ '+daysText(-n)};
/* shows a YYYY-MM-DD date as DD/MM/YYYY (forms and the API keep YYYY-MM-DD) */
const fmtDate=d=>/^\d{4}-\d{2}-\d{2}$/.test(d||'')?`${d.slice(8,10)}/${d.slice(5,7)}/${d.slice(0,4)}`:(d||'');
const dt=d=>d?`<bdi class="num">${esc(fmtDate(d))}</bdi>`:dash;
/* a due date: a badge only when it is late or at most 3 days away */
const dueTag=(due,done)=>{if(!due)return'<span class="muted">بلا موعد</span>';if(done)return dt(due);const n=daysTo(due),k=n<0?'bad':n<=3?'warn':'';
 return `<span class="${k?'badge '+k:'due'}">${dt(due)} (${rel(due)})</span>`};
const isLate=(due,done)=>!done&&due&&daysTo(due)<0;
const badge=(t,k='')=>`<span class="badge ${k}">${esc(t)}</span>`;
/* a status: plain text when it is normal, a badge when it has a class in its *_CLS map */
const state=(t,k)=>k?badge(t,k):esc(t);
const ICONS={home:'M3 11l9-8 9 8v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z',briefcase:'M3 7h18v13H3z M9 7V4h6v3 M3 13h18',users:'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M22 21v-2a4 4 0 0 0-3-3.87 M16 3.13a4 4 0 0 1 0 7.75',calendar:'M3 5h18v16H3z M3 10h18 M8 3v4 M16 3v4',receipt:'M5 3h14v18l-3-2-2 2-2-2-2 2-2-2-3 2z M9 8h6 M9 12h6',gavel:'M9 11l3 3L22 4 M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11',folder:'M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',wallet:'M3 7h18v12H3z M3 7l2-3h14l2 3 M16 13h2',plus:'M12 5v14 M5 12h14',search:'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16 M21 21l-4.3-4.3',trash:'M3 6h18 M8 6V4h8v2 M6 6l1 14h10l1-14',x:'M6 6l12 12 M18 6L6 18',menu:'M3 6h18 M3 12h18 M3 18h18',upload:'M12 16V4 M7 9l5-5 5 5 M4 20h16',clip:'M21 12.5l-8.5 8.5a5 5 0 0 1-7-7L14 5.5a3.5 3.5 0 0 1 5 5l-8.5 8.5a2 2 0 0 1-3-3L15 8',check:'M5 12l5 5L20 7',building:'M4 21V5l8-2 8 2v16 M9 21v-4h6v4 M8 9h2 M14 9h2 M8 13h2 M14 13h2',scale:'M12 3v18 M5 7h14 M5 7l-3 7a3 3 0 0 0 6 0z M19 7l-3 7a3 3 0 0 0 6 0z M8 21h8',clock:'M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20 M12 6v6l4 2',edit:'M12 20h9 M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z',};
const icon=(n,s)=>`<svg class="i" aria-hidden="true" focusable="false" viewBox="0 0 24 24" ${s?`style="width:${s}px;height:${s}px"`:''}><path d="${ICONS[n]||''}"/></svg>`;
const fmtSize=n=>n>1048576?(n/1048576).toFixed(1)+' MB':Math.max(1,Math.round(n/1024))+' KB';
/* ===== server API ===== */
let ME=null;          // the logged-in user (MeOut), null when logged out
const isAdmin=()=>ME?.role==='admin';
let META={enums:{}};  // {enums:{EnumName:[{value,label}]}} from /api/meta
const lbl=(name,value)=>META.enums[name]?.find(x=>x.value===value)?.label??value;
const opts=name=>(META.enums[name]||[]).map(x=>[x.value,x.label]);
async function loadMeta(){
 try{const m=await api('GET','/api/meta');META=m?.enums?m:{enums:{}}}
 catch(e){if(e.handled)throw e;META={enums:{}};console.warn('تعذّر تحميل /api/meta',e)}
}
/* handled=true means the login or change-password screen is already shown */
class ApiError extends Error{constructor(status,detail){super(typeof detail==='string'?detail:'HTTP '+status);this.status=status;this.detail=detail;this.handled=false}}
const ERR_DETAIL={'Invalid email or password':'البريد الإلكتروني أو كلمة المرور غير صحيحة','Current password is incorrect':'كلمة المرور الحالية غير صحيحة','New password must be different':'كلمة المرور الجديدة يجب أن تختلف عن الحالية','Not authenticated':'يجب تسجيل الدخول','Password change required':'يجب تغيير كلمة المرور','Admin only':'هذا الإجراء لمدير المكتب فقط','Allowed files: PDF, images, Word, Excel and text':'نوع الملف غير مسموح. المسموح: PDF والصور وWord وExcel والنصوص.','File is empty':'الملف فارغ. اختر ملفاً آخر.',
 'Use change password for your own account':'لا يمكن تعيين كلمة مرور مؤقتة لحسابك. استخدم «تغيير كلمة المرور» من قائمة حسابك.',
 'You cannot activate yourself':'لا يمكنك تفعيل حسابك بنفسك. اطلب ذلك من مدير آخر.',
 'The office needs at least one active admin':'يجب أن يبقى للمكتب مدير فعّال واحد على الأقل. عيّن مديراً آخر أولاً ثم أعد المحاولة.',
 'Too many attempts, try again later':'محاولات كثيرة. انتظر بضع دقائق ثم أعد المحاولة.',
 'This file has invoices or payments: archive it instead':'على هذا الملف فواتير أو دفعات فلا يمكن حذفه. أرشف الملف بدلاً من ذلك.',
 'This client has invoices or receipts':'لهذا العميل فواتير أو مقبوضات فلا يمكن حذفه أو إزالته من الملف. تبقى بياناته محفوظة معها.',
 'Request too large':'البيانات المرسلة أكبر من الحد المسموح. اختر ملفاً أصغر أو قصّر النص ثم أعد المحاولة.',
 'Text contains characters that are not allowed':'في النص رموز غير مسموحة. امسحها أو اكتب النص من جديد ثم أعد المحاولة.',
 'Some of the values are not valid':'بعض القيم غير صالحة. راجع الحقول ثم أعد المحاولة.',
 'Request from another site was refused':'رُفض الطلب لأنه لم يأتِ من عنوان البرنامج. افتح البرنامج من عنوانه المعتاد ثم أعد المحاولة.',
 'The file content does not match its type':'محتوى الملف لا يطابق نوعه. تأكد من الملف أو احفظه من جديد ثم ارفعه.',
 'The office has no storage space left':'امتلأت مساحة التخزين المخصصة للمكتب. تواصل مع مسؤول النظام لزيادتها.',
 'The server is out of storage space':'لا توجد مساحة تخزين كافية على الخادم. تواصل مع مسؤول النظام.',
 'Someone else was changing this, try again':'كان مستخدم آخر يعدّل البيانات نفسها في اللحظة ذاتها. أعد المحاولة.',
 'The office is read-only':'حساب المكتب للقراءة فقط الآن: يمكنك عرض الملفات وتنزيلها، ولا يمكن حفظ التغييرات. للتجديد يتواصل مدير المكتب مع إدارة النظام.',
 'Internal server error':'حدث خطأ في الخادم. أعد المحاولة بعد قليل.'};
const ERR_STATUS={0:'تعذّر الاتصال بالخادم. تحقق من الاتصال ثم أعد المحاولة.',401:'يجب تسجيل الدخول',403:'هذا الإجراء غير متاح لحسابك. اطلبه من مدير المكتب.',404:'العنصر غير موجود، ربما حُذف. حدّث الصفحة.',409:'البيانات تتعارض مع بيانات موجودة. راجعها ثم أعد المحاولة.',413:'البيانات المرسلة أكبر من الحد المسموح. اختر ملفاً أصغر أو قصّر النص ثم أعد المحاولة.',415:'نوع الملف غير مسموح. المسموح: PDF والصور وWord وExcel والنصوص.',422:'البيانات المدخلة غير صحيحة. راجع الحقول ثم أعد المحاولة.',429:'محاولات كثيرة. انتظر بضع دقائق ثم أعد المحاولة.',500:'حدث خطأ في الخادم. أعد المحاولة بعد قليل.',507:'لا توجد مساحة تخزين كافية على الخادم. تواصل مع مسؤول النظام.'};
const ERR_PATTERNS=[[/^File is larger than (\d+) MB$/,m=>`الملف أكبر من ${m[1]} ميغابايت. اختر ملفاً أصغر.`]];
/* the Arabic label of a field in the open form, else its API name */
const fieldLabel=n=>$(`#overlay [name="${n}"]`)?.closest?.('.fld')?.querySelector?.('span')?.textContent?.replace(' *','')||n;
/* form field names that differ from the API's names */
const FIELD_ALIAS={scheduled_at:'date'};
/* the form field an error location points to: ["body","amount"] -> "amount" ("" when it names no field) */
function fieldName(loc,form){
 const last=loc?.[loc.length-1];
 if(typeof last!=='string'||loc.length<2)return '';
 const at=loc.indexOf('lines');
 if(at>=0){  // invoice lines: the API counts only the filled rows
  const rows=$$('[name$="_description"]',form||document).filter(x=>x.value.trim());
  return rows[loc[at+1]]?.name.replace('description',last)||last}
 return FIELD_ALIAS[last]||last;
}
function textOf(detail){
 if(ERR_DETAIL[detail])return ERR_DETAIL[detail];
 for(const [pattern,make] of ERR_PATTERNS){const m=detail.match(pattern);if(m)return make(m)}
 return detail;
}
function invalidText(list){  // FastAPI validation errors: [{loc,msg,type}]
 const names=[...new Set(list.map(x=>fieldName(x.loc,_form)).filter(Boolean))].map(fieldLabel);
 return names.length?`راجع هذه الحقول: ${names.join('، ')}`:ERR_STATUS[422];
}
function errorText(e){
 const d=e?.detail;
 if(typeof d==='string'&&d)return textOf(d);
 if(Array.isArray(d)&&d.length)return invalidText(d);
 return ERR_STATUS[e?.status]||(e?.status>=500?ERR_STATUS[500]:'حدث خطأ غير متوقع. أعد المحاولة.');
}
/* an error that is written under its fields is not repeated in a message */
function fail(e){if(e?.handled)return;console.error(e);
 if(Array.isArray(e?.detail)&&_form?.isConnected&&showFieldErrors(_form,e.detail))return;
 toast(errorText(e),'error')}
/* ----- messages under the fields ----- */
const PASSWORD_MIN=10;
const PASSWORD_RULE=`كلمة المرور غير مقبولة: ${PASSWORD_MIN} أحرف على الأقل، وليست شائعة، ولا تطابق اسمك أو بريدك`;
let _form=null;  // the form submitted last
const FIELD_ERRORS={missing:'هذا الحقل مطلوب',string_too_short:'القيمة قصيرة جداً',string_too_long:'النص أطول من المسموح',
 greater_than:'يجب أن تكون القيمة أكبر',greater_than_equal:'القيمة أصغر من المسموح',less_than_equal:'القيمة أكبر من المسموح'};
function showFieldError(form,name,text){
 const el=name&&form?.querySelector?.(`[name="${name}"]`),box=el?.closest?.('.fld');
 if(!box)return null;
 clearFieldError(el);
 const msg=document.createElement('small');msg.className='field-error';msg.id='err-'+name;msg.setAttribute('role','alert');msg.textContent=text;
 box.appendChild(msg);el.setAttribute('aria-invalid','true');el.setAttribute('aria-describedby',msg.id);
 return el;
}
function clearFieldError(el){
 if(!el?.getAttribute?.('aria-invalid'))return;
 el.removeAttribute('aria-invalid');el.removeAttribute('aria-describedby');
 el.closest('.fld')?.querySelector('.field-error')?.remove();
}
/* the API's 422 list [{loc,msg,type}] -> a message under each field it names; true when all of them were shown */
function showFieldErrors(form,list){
 let first=null,all=true;
 for(const x of list){const name=fieldName(x.loc,form),el=name&&form.querySelector?.(`[name="${name}"]`);
  const text=el&&!el.value?FIELD_ERRORS.missing:name==='new_password'||name==='temporary_password'?PASSWORD_RULE:FIELD_ERRORS[x.type]||'قيمة غير صحيحة';
  const shown=showFieldError(form,name,text);first=first||shown;all=all&&!!shown}
 first?.focus();
 return all;
}
function withQuery(path,query){
 const q=new URLSearchParams();
 for(const [k,v] of Object.entries(query||{}))if(v!==null&&v!==undefined&&v!=='')q.append(k,v);
 const s=q.toString();return s?path+'?'+s:path;
}
/* an id taken from the page must never be able to turn a call into a call to another address */
const BAD_PATH=/\.\.|\/\/|\\|%2e|%2f|%5c|[?#\x00-\x1f]/i;
async function send(method,path,{query,body,form}={}){
 if(BAD_PATH.test(path))throw new ApiError(404);
 const o={method,credentials:'same-origin',headers:{}};
 if(form)o.body=form;  // the browser sets the Content-Type of a FormData itself
 else if(body!==undefined){o.headers['Content-Type']='application/json';o.body=JSON.stringify(body)}
 try{return await fetch(withQuery(path,query),o)}catch{throw new ApiError(0)}
}
/* only the API's JSON answers are read: a downloaded file must never pass for data */
async function readJson(res){
 if(res.status===204||!/^application\/json\s*(;|$)/i.test(res.headers.get('content-type')||''))return null;
 try{return await res.json()}catch{return null}
}
/* one page, one user: names and lists stay in memory, so another user means starting again */
let _userId=null;  // kept after the login expires
const channel=typeof BroadcastChannel==='function'?new BroadcastChannel('office-login'):null;  // tells the other tabs
function setUser(me){
 if(_userId&&me.id!==_userId){location.reload();return false}
 if(!_userId)channel?.postMessage({user:me.id});
 _userId=me.id;ME=me;return true;
}
if(channel)channel.onmessage=e=>{if(_userId&&e.data.user!==_userId)location.reload()};
async function renewLogin(){
 // another tab may have renewed the cookies while this one waited for its turn
 const now=await send('GET','/api/auth/me');
 if(now.ok)return setUser(await readJson(now));
 const res=await send('POST','/api/auth/refresh');
 // 409 "Refresh already done": the other request's cookies are on their way
 if(res.status===409){await new Promise(done=>setTimeout(done,300));return true}
 return res.ok&&setUser(await readJson(res));
}
let _refreshing=null;  // one refresh shared by all calls that got 401 together
function refreshLogin(){
 const locks=typeof navigator==='undefined'?null:navigator.locks;  // one refresh at a time over all tabs
 if(!_refreshing)_refreshing=(locks?locks.request('refresh-login',renewLogin):renewLogin())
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
 // it became read-only while the page was open: show the notice and take the buttons away
 if(e.detail==='The office is read-only'&&ME&&!ME.read_only){ME.read_only=true;refreshShell()}
 throw e;
}
/* ===== ui state & routing ===== */
const ui={tab:{},f:{cases:{q:'',status:'',stage:'',lawyer:'',type:''},clients:{q:''},sessions:{when:'upcoming',status:''},exec:{status:'',q:''},office:{q:'',kind:'',lawyer:'',status:'open'}}};
const PAGES={},LIST={},ACT={},FORM={},CHG={},INP={},TABS_DEFAULT={case:'overview',exec:'procedures',office:'overview',client:'cases'};
const UUID_RE=/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
/* the pages that open one record: what they show when the link has no valid id */
const DETAIL={case:['القضية غير موجودة','cases','العودة للقضايا'],client:['العميل غير موجود','clients','العودة للعملاء'],
 invoice:['الفاتورة غير موجودة','invoices','العودة للفواتير'],receipt:['المقبوض غير موجود','receipts','العودة للمقبوضات'],
 exec:['الملف التنفيذي غير موجود','exec','العودة للقضايا التنفيذية'],office:['ملف المكتب غير موجود','office','العودة لملفات المكتب']};
/* the id stays a string (UUIDs contain dashes). Anyone can write a link, so only a UUID is passed on; bad = something else */
function route(){const h=(location.hash||'').replace(/^#/,'')||'dashboard';const i=h.indexOf('-'),name=i<0?h:h.slice(0,i),id=i<0?'':h.slice(i+1);
 const r=PAGES[name]?name:'dashboard',good=UUID_RE.test(id);return {r,id:good?id:null,bad:!!id&&!good&&!!DETAIL[r]}}
function go(h){if(location.hash==='#'+h)renderPage();else location.hash=h}
let _lastKey='',pendingTab=null;
const errorCard=e=>card('',empty(`${esc(errorText(e))}<div><button class="btn" data-act="retryPage">إعادة المحاولة</button></div>`));
let _renderSeq=0;  // grows on every render, so a late answer for an old page is ignored
/* finds the focused control again after the page is redrawn: by its form and name, or by its data attributes */
function focusPath(el){
 if(!el||!$('#page').contains?.(el))return '';
 const attrs=x=>Object.entries(x.dataset).map(([k,v])=>`[data-${k.replace(/[A-Z]/g,c=>'-'+c.toLowerCase())}="${CSS.escape(v)}"]`).join('');
 const form=el.closest('form[data-form]');
 if(form)return `form${attrs(form)} ${el.name?`[name="${CSS.escape(el.name)}"]`:attrs(el)||'button:not([type=button])'}`;
 return attrs(el);
}
function focusAgain(path){if(!path||overlayOpen())return;
 const el=$('#page '+path);if(el)return el.focus({preventScroll:true});
 $('#page').setAttribute('tabindex','-1');$('#page').focus({preventScroll:true})}  // it was deleted
/* a page function returns HTML, or a Promise of HTML (pages that call the API).
   A new page shows its skeleton first; the same page keeps its content until the new one is ready. */
function renderPage(){
 const page=$('#page');
 if(!ME||!page)return Promise.resolve();
 const {r,id,bad}=route(),key=r+'-'+(bad?'bad':id),fresh=key!==_lastKey||!page.innerHTML;
 if(key!==_lastKey){ui.tab[r]=(pendingTab&&pendingTab.r===r)?pendingTab.v:(TABS_DEFAULT[r]||'');pendingTab=null;_lastKey=key;ROWS.clear()}
 const seq=++_renderSeq,y=window.scrollY,keepScroll=window.__keepScroll!==false;
 window.__renderError=null;
 const write=html=>{if(seq!==_renderSeq)return;
  const path=fresh?'':focusPath(document.activeElement);
  page.innerHTML=html;page.removeAttribute('aria-busy');a11y(page);
  if(keepScroll)window.scrollTo(0,fresh?y:window.scrollY);
  focusAgain(path)};
 const showError=e=>{if(seq!==_renderSeq||e?.handled)return;window.__renderError=e;console.error(e);write(errorCard(e))};
 let out;
 try{out=bad?notFound(...DETAIL[r]):PAGES[r](id)}catch(e){syncNav(r);showError(e);return Promise.resolve()}
 syncNav(r);
 if(typeof out?.then!=='function'){write(out);return Promise.resolve()}
 if(fresh){page.removeAttribute('aria-busy');page.innerHTML=skeleton(r,id)}else page.setAttribute('aria-busy','true');
 return out.then(write).catch(showError);
}
/* loading: the real components with grey blocks as content, so nothing moves when the data arrives */
const sk=w=>`<span class="sk" style="width:${w}px"></span>`;
const skTable=(cols,rows)=>table(Array.from({length:cols},(_,i)=>({h:sk(60),f:()=>i?sk(80):`<div>${sk(180)}</div><div>${sk(120)}</div>`})),Array(rows).fill(0));
const skRows=n=>`<div class="rows">${`<div><div class="grow"><div>${sk(180)}</div><div>${sk(120)}</div></div></div>`.repeat(n)}</div>`;
const skTabs=n=>`<div class="tabs">${`<span class="tab">${sk(60)}</span>`.repeat(n)}</div>`;
/* [figures in the strip, 1 = they have a small third line, tabs under it] */
const SK={invoices:[3],exec:[4],expenses:[3,1],case:[5,0,10],client:[3,1,6],invoice:[7],receipt:[3],execFile:[5],officeFile:[0,0,7]};
function skeleton(r,id){
 const [n,small,tabs]=SK[id&&(r==='exec'||r==='office')?r+'File':r]||[];
 const figures=(count,big)=>count?strip(Array(count).fill({l:sk(80),v:sk(90),s:small||r==='dashboard'?sk(90):''}),big):'';
 let html;
 if(r==='dashboard')html=head({title:l_title(r)})+figures(5,true)+
  `<div class="grid g23"><div class="stack">${card(sk(110),skRows(6),{pad:false})}</div><div class="stack">${card(sk(110),skRows(3),{pad:false})}</div></div>`;
 else if(id)html=head({parent:[l_title(NAVMAP[r]||r),NAVMAP[r]||r],title:sk(260),sub:[sk(220)]})+figures(n)+(tabs?skTabs(tabs):'')+card(sk(110),skRows(5),{pad:false});
 else html=head({title:l_title(r)})+figures(n,true)+`<section class="card"><div class="toolbar"><div class="sk-field"></div></div>${skTable(5,7)}</section>`;
 return `<div class="sr" role="status">جارٍ التحميل</div><div aria-hidden="true">${html}</div>`;
}
/* ===== shared UI pieces ===== */
/* parent: [text, route] of the list this page belongs to; sub: short facts, each in its own span */
const head=({parent,title,sub=[],actions=''})=>{const facts=sub.filter(Boolean);
 return `<div class="pagehead"><div class="grow">${parent?`<a class="parent" data-go="${esc(parent[1])}">${esc(parent[0])}</a>`:''}<h1>${title}</h1>${facts.length?`<div class="sub">${facts.map(x=>`<span>${x}</span>`).join('')}</div>`:''}</div><div class="actions">${actions}</div></div>`};
const card=(title,body,{actions='',pad=true}={})=>`<section class="card">${title?`<div class="ch"><h2>${title}</h2><div class="row">${actions}</div></div>`:''}${pad?`<div class="cb">${body}</div>`:body}</section>`;
/* one fact or total: label, value, optional small line; cls 'bad' / 'warn' only when the label says why */
const stat=({l,v,s='',cls='',go:g=''})=>`<${g?'button':'div'} class="stat ${cls}" ${g?`data-go="${esc(g)}"`:''}><div class="l">${l}</div><div class="v">${v}</div>${s?`<div class="s">${s}</div>`:''}</${g?'button':'div'}>`;
/* big: totals above a list; otherwise the main facts of a file */
const strip=(items,big)=>`<div class="strip ${big?'big':''}">${items.map(stat).join('')}</div>`;
const empty=t=>`<div class="empty">${t}</div>`;
const tabsBar=(k,items,cur)=>`<div class="tabs">${items.map(([v,l,c])=>`<button class="tab ${cur===v?'active':''}" aria-pressed="${cur===v}" data-act="tab" data-k="${k}" data-v="${v}">${l}${c!=null?` <span class="count">${c}</span>`:''}</button>`).join('')}</div>`;
const seg=(act,items,cur,extra='')=>`<div class="seg">${items.map(([v,l])=>`<button class="${cur===v?'active':''}" aria-pressed="${cur===v}" data-act="${act}" data-v="${v}" ${extra}>${l}</button>`).join('')}</div>`;
/* go(row): the page a row opens ('' = none); group(row): a heading row before the first row of each group.
   A column with cls 'n' holds numbers. */
const table=(cols,rows,{go:g,group,rowCls,emptyText='لا توجد بيانات'}={})=>{
 if(!rows.length)return empty(emptyText);
 let last;
 const row=r=>{const to=g?.(r),t=group?.(r),h=t&&t!==last?`<tr class="group"><th colspan="${cols.length}" scope="rowgroup">${t}</th></tr>`:'';last=t;
  return `${h}<tr class="${rowCls?.(r)||''}" ${to?`data-go="${esc(to)}"`:''}>${cols.map(c=>`<td class="${c.cls||''}">${c.f(r)}</td>`).join('')}</tr>`};
 return `<div class="tablewrap"><table class="t"><thead><tr>${cols.map(c=>`<th class="${c.cls||''}">${c.h}</th>`).join('')}</tr></thead><tbody>${rows.map(row).join('')}</tbody></table></div>`};
const rowBtns=(editAct,delAct,id,extra='')=>`<div class="rowact">${extra}${editAct?`<button class="btn ghost icon" title="تعديل" aria-label="تعديل" data-act="${editAct}" data-id="${esc(id)}">${icon('edit',16)}</button>`:''}${delAct?`<button class="btn ghost icon" title="حذف" aria-label="حذف" data-act="${delAct}" data-id="${esc(id)}">${icon('trash',16)}</button>`:''}</div>`;
const dl=items=>`<dl class="dl">${items.map(([l,v,full])=>`<div class="${full?'full':''}"><dt>${l}</dt><dd>${v===''||v==null?dash:v}</dd></div>`).join('')}</dl>`;
/* form fields */
function fld(f,v={}){const val=v[f.k]??(typeof f.def==='function'?f.def():f.def)??'';let ctl;const off=f.off?.(v),req=(f.req?'required':'')+(off?' disabled':'');
 if(f.type==='select'){let o=typeof f.opts==='function'?f.opts():f.opts;
  // keep a saved value that is no longer offered (e.g. a deactivated lawyer), so saving does not clear it
  if(val!==''&&val!=null&&!o.some(([a])=>String(a)===String(val)))o=[...o,[val,'(غير متاح حالياً)']];
  ctl=`<select name="${f.k}" ${req} ${f.chg?`data-change="${f.chg}"`:''}>${o.map(([a,b])=>`<option value="${esc(a)}" ${String(a)===String(val)?'selected':''}>${esc(b)}</option>`).join('')}</select>`}
 else if(f.type==='textarea')ctl=`<textarea name="${f.k}" placeholder="${esc(f.ph||'')}">${esc(val)}</textarea>`;
 else if(f.type==='file')ctl=`<span class="filepick"><span class="btn sm filebtn">${icon('upload',14)} اختيار ملف<input name="${f.k}" type="file" aria-label="${esc(f.l)}" ${f.accept?`accept="${esc(f.accept)}"`:''} ${req}></span><span class="filename">لم يُختر ملف</span></span>`;
 else ctl=`<input name="${f.k}" type="${f.type||'text'}" value="${esc(val)}" ${f.ac?`autocomplete="${f.ac}"`:''} placeholder="${esc(f.ph||'')}" ${req} ${f.type==='number'?'min="0" step="any"':''}>`;
 const box=`class="fld ${f.full?'full':''} ${f.wide?'wide':''}" ${off?'hidden':''}`,label=`<span>${f.l}${f.req?' *':''}</span>${ctl}`;
 // the show button stays outside the <label>, so it is not part of the field's name
 if(f.type==='password')return `<div ${box}><label>${label}</label><button type="button" class="btn ghost reveal" data-act="showPassword" aria-pressed="false">إظهار</button></div>`;
 return `<label ${box}>${label}</label>`}
ACT.showPassword=(d,btn)=>{const input=btn.closest('.fld').querySelector('input'),show=input.type==='password';
 input.type=show?'text':'password';btn.textContent=show?'إخفاء':'إظهار';btn.setAttribute('aria-pressed',show)};
/* native date inputs follow the browser's language: the DD/MM/YYYY form is written beside them */
const echoDate=input=>{const el=input.nextElementSibling;if(el?.classList.contains('echo'))el.textContent=fmtDate(input.value)};
function addEcho(input){
 if(input.nextElementSibling?.classList.contains('echo'))return;
 const el=document.createElement('bdi');el.className='echo';el.setAttribute('aria-hidden','true');
 input.after(el);echoDate(input)}
/* a short form under a list. Its button is never the page's primary one */
const inl=(form,fields,attrs='',btn='إضافة')=>`<form class="inline-form" data-form="${form}" ${attrs}>${fields.map(f=>fld(f)).join('')}<button class="btn">${icon('plus',16)} ${btn}</button></form>`;
/* the page buttons that change nothing; a read-only office keeps only these */
const LOOKING=new Set(['tab','retryPage','viewFile','clearFilters','moreRows','sessWhen','invPay','execFilter','ofKind','ofLawyer',
 'auditPage','auditRecord','auditClearRecord']);
/* keyboard and screen-reader attributes, added after HTML is written into the page */
function a11y(root){
 if(!root?.querySelectorAll)return;
 const set=(sel,fn)=>$$(sel,root).forEach(fn);
 if(ME?.read_only&&root!==$('#overlay')){  // the API refuses every change: do not offer any
  set('[data-act]',x=>{if(LOOKING.has(x.dataset.act))return;if(x.type==='checkbox')x.disabled=true;else x.remove()});
  set('form,.filebtn',x=>x.remove())}
 set('a[data-go]',a=>a.setAttribute('href','#'+a.dataset.go));
 set('a[data-act]:not([href])',a=>{a.setAttribute('tabindex','0');a.setAttribute('role','button')});
 set('[data-go]:not(a):not(button)',x=>{x.setAttribute('tabindex','0');if(x.tagName!=='TR'&&!x.querySelector('button'))x.setAttribute('role','link')});
 set('button[title]:not([aria-label])',b=>b.setAttribute('aria-label',b.title));
 set('input[type=search]:not([aria-label])',x=>x.setAttribute('aria-label',x.placeholder));
 set('input[type=date]',addEcho);
 set('input[type=checkbox]:not([aria-label])',c=>{if(c.closest('label'))return;
  const name=(c.closest('.check')?.querySelector('.cell-title')||c.closest('tr')?.cells?.[1])?.textContent.trim();
  if(name)c.setAttribute('aria-label',name)});
}
/* overlay: drawer / dialog */
let _opener=null;    // gets the focus back when the overlay closes
let _dirty=false;    // something was typed in the open drawer
let _asking=false;   // the "discard changes?" box is open
const overlayOpen=()=>$('#overlay').classList.contains('show');
function returnTarget(el){return el?.closest?.('.menu-pop')?el.closest('.menu').querySelector('button'):el}
function showOverlay(html){
 if(!overlayOpen())_opener=returnTarget(document.activeElement);
 _dirty=false;_asking=false;closeMenus();
 $('#overlay').innerHTML=html;$('#overlay').classList.add('show');$('#app').inert=true;
 a11y($('#overlay'));
}
/* btn names what the drawer does; note is a warning the user must see before that */
const cancelText=btn=>btn.startsWith('إلغاء')?'رجوع':'إلغاء';  // "cancel" beside "cancel the invoice" is unclear
function openDrawer(title,form,fields,vals,attrs='',{btn='حفظ التعديلات',cls='primary',note=''}={}){
 // the same drawer drawn again (its fields changed): keep the "changed" mark and the focused field
 const again=overlayOpen()&&$('#overlay form')?.dataset?.form===form;
 const dirty=again&&_dirty,focused=again?document.activeElement?.name:'';
 showOverlay(`<div class="scrim" data-act="closeOverlay"></div><aside class="drawer" role="dialog" aria-modal="true" aria-labelledby="ov-title"><div class="dh"><h2 id="ov-title">${esc(title)}</h2><button class="btn ghost icon" aria-label="إغلاق" data-act="closeOverlay">${icon('x')}</button></div><form data-form="${form}" ${attrs}><div class="dbody">${note?`<div class="callout warn">${esc(note)}</div>`:''}<div class="form-grid">${fields.map(f=>fld(f,vals)).join('')}</div></div><div class="dfoot"><button class="btn ${cls}">${esc(btn)}</button><button type="button" class="btn" data-act="closeOverlay">${cancelText(btn)}</button></div></form></aside>`);
 _dirty=dirty;
 const first='#overlay .dbody input:not([type=hidden]),#overlay .dbody select,#overlay .dbody textarea';
 (focused&&$(`#overlay [name="${focused}"]`)||$(first))?.focus();
}
function openDialog(html,cls=''){
 showOverlay(`<div class="scrim" data-act="closeOverlay"></div><div class="dialog ${cls}" role="dialog" aria-modal="true" aria-labelledby="ov-title">${html.replace('<h2>','<h2 id="ov-title">')}</div>`);
 $('#overlay .dialog .dfoot [data-act=closeOverlay]')?.focus();  // the safe choice: cancel / close
}
/* a form that cannot be filled in yet: say what is missing and open that form instead */
function needFirst(title,text,acts){openDialog(`<h2>${esc(title)}</h2><p>${esc(text)}</p><div class="dfoot">${acts.map(([act,l],i)=>`<button class="btn ${i?'':'primary'}" data-act="${act}">${icon('plus',16)} ${esc(l)}</button>`).join('')}<button class="btn" data-act="closeOverlay">إلغاء</button></div>`)}
function confirmDlg(msg,fn,{title='تأكيد الحذف',btn='حذف',cls='danger'}={}){window.__confirm=fn;openDialog(`<h2>${esc(title)}</h2><p>${esc(msg)}</p><div class="dfoot"><button class="btn ${cls}" data-act="confirmYes">${esc(btn)}</button><button class="btn" data-act="closeOverlay">${cancelText(btn)}</button></div>`)}
/* closes without asking: after a save, a confirmation or a logout */
function closeOverlay(){
 const was=overlayOpen();
 $('#overlay').classList.remove('show');$('#overlay').innerHTML='';$('#app').inert=false;
 _dirty=false;_asking=false;
 if(was)for(const old of $$('#toasts .error'))old.remove();  // it was about the form that is now closed
 if(was&&_opener?.isConnected)_opener.focus();
 _opener=null;
}
/* the user asks to close (scrim, ×, إلغاء, Escape, Back): ask first if something was typed */
function dismissOverlay(){
 if(!overlayOpen())return;
 if(_asking)return keepEditing();
 if(_dirty)return askDiscard();
 closeOverlay();
}
/* the question takes the place of the save buttons: no dialog on top of the drawer */
function askDiscard(){
 const foot=$('#overlay .dfoot'),box=document.createElement('div');
 _asking=true;
 box.className='dfoot discard';
 box.innerHTML='<p role="alert">لم تُحفظ البيانات التي أدخلتها.</p><button type="button" class="btn danger" data-act="discardYes">تجاهل التغييرات</button><button type="button" class="btn" data-act="discardNo">متابعة التعديل</button>';
 box.back=document.activeElement;foot.hidden=true;foot.after(box);
 box.querySelector('[data-act=discardNo]')?.focus();
}
function keepEditing(){
 const box=$('#overlay .discard'),drawer=$('#overlay .drawer');
 _asking=false;$('#overlay .dfoot').hidden=false;
 const back=box?.back;box?.remove();
 if(back?.isConnected&&drawer.contains(back))back.focus();else drawer.querySelector('input,select,textarea')?.focus();
}
/* Tab and Shift+Tab stay inside the drawer or dialog */
function trapTab(e){
 if(!overlayOpen())return;
 const items=$$('a[href],button,input,select,textarea,iframe,[tabindex="0"]',$('#overlay'))
  .filter(x=>!x.disabled&&x.type!=='hidden'&&x.getClientRects().length);
 if(!items.length)return;
 const first=items[0],last=items[items.length-1],cur=document.activeElement;
 const out=!items.includes(cur);
 if(e.shiftKey&&(cur===first||out)){e.preventDefault();last.focus()}
 else if(!e.shiftKey&&(cur===last||out)){e.preventDefault();first.focus()}
}
/* toasts: an error stays until it is closed; a success is shown only when the page does not show the result */
$('#toasts')?.setAttribute('aria-live','polite');
function toast(m,kind='error'){
 for(const old of $$('#toasts .toast'))if(old.firstChild.textContent===m)old.remove();  // the same message twice
 const t=document.createElement('div');t.className='toast '+kind;
 const text=document.createElement('span');text.textContent=m;t.appendChild(text);
 if(kind==='error'){t.setAttribute('role','alert');
  const x=document.createElement('button');x.type='button';x.innerHTML=icon('x',16);x.setAttribute('aria-label','إغلاق');
  x.addEventListener('click',()=>t.remove());t.appendChild(x)}
 else setTimeout(()=>t.remove(),4000);
 $('#toasts').appendChild(t);
}
/* the result is already on the page: tell only screen readers */
const say=m=>{$('#say').textContent=m};
/* a new row made from the "new" menu: a toast unless the open list shows it */
const listShows=page=>{const {r,id}=route();return r===page&&!id&&!filtersSet(page)};
const created=(m,page)=>listShows(page)?say(m):toast(m,'success');
function refresh(){return renderPage()}
/* a list that the filters emptied offers to clear them (FILTER_DEFAULTS is set at the end of 07-admin) */
const filtersSet=page=>Object.entries(FILTER_DEFAULTS[page]).some(([k,v])=>ui.f[page][k]!==v);
const emptyList=(text,page)=>filtersSet(page)?`${text}<div><button class="btn sm" data-act="clearFilters" data-p="${page}">مسح عوامل التصفية</button></div>`:text;
ACT.clearFilters=d=>{Object.assign(ui.f[d.p],FILTER_DEFAULTS[d.p]);refresh()};
/* ===== forms and pages that use the API ===== */
const clean=v=>Object.fromEntries(Object.entries(v).filter(([,x])=>!(x instanceof File)).map(([k,x])=>[k,typeof x==='string'&&x.trim()===''?null:x]));
/* while a form is being sent: its button is disabled and spins */
function busy(f,on){const b=f?.querySelector?.('button:not([type=button])');if(!b)return;
 b.disabled=on;b.classList.toggle('loading',on);b.setAttribute('aria-busy',on);
 if(!on&&b.isConnected&&document.activeElement===document.body)b.focus()}
const debounce=(fn,ms)=>{let t;return (...a)=>{clearTimeout(t);t=setTimeout(()=>fn(...a),ms)}};
const isMissing=e=>e?.status===404||e?.status===422;
const notFound=(title,back,label)=>head({title})+card('',empty(`ربما حُذف، أو أن الرابط غير صحيح.<div><button class="btn" data-go="${back}">${label}</button></div>`));
/* rows of the current page by id: the edit drawers read from here */
const ROWS=new Map();
const keep=(...a)=>{for(const x of a.flat())if(x&&x.id)ROWS.set(String(x.id),x);return a.length===1?a[0]:a};
/* long lists: PAGE_ROWS at a time, and a button for the next ones. A changed filter starts from the first
   rows again; a refresh loads as many as were shown. rows.more = there are others */
const PAGE_ROWS=100,_pages={};
async function pageRows(page,path,query){
 const key=JSON.stringify([path,query]),p=_pages[page]?.key===key?_pages[page]:(_pages[page]={key,n:1});
 const parts=await Promise.all(Array.from({length:p.n},(_,i)=>api('GET',path,{query:{...query,limit:PAGE_ROWS,offset:i*PAGE_ROWS}})));
 // a row added meanwhile moves the others by one: do not show one twice
 const seen=new Set(),rows=keep(parts.flat().filter(x=>!seen.has(x.id)&&seen.add(x.id)));
 rows.more=parts[parts.length-1].length===PAGE_ROWS;
 return rows}
const moreRows=(page,rows)=>rows.more?`<div class="toolbar between"><span class="muted">المعروض: ${rows.length}</span><button class="btn sm" data-act="moreRows" data-p="${page}">عرض المزيد</button></div>`:'';
ACT.moreRows=(d,btn)=>{_pages[d.p].n++;btn.disabled=true;btn.classList.add('loading');return refreshList()};
/* everything, for selects and for the tabs of one client: 200 is the most the API gives at once */
async function allRows(path,query={}){
 const rows=[];
 for(;;){const part=await api('GET',path,{query:{...query,limit:200,offset:rows.length}});rows.push(...part);if(part.length<200)return rows}}
/* LIST[r]() returns HTML or a Promise of HTML; only the latest answer is shown */
let _listSeq=0;
async function refreshList(){const {r}=route();if(!$('#list')||!LIST[r])return;const seq=++_listSeq;
 try{const html=await LIST[r]();if(seq===_listSeq&&$('#list')){$('#list').innerHTML=html;a11y($('#list'))}}catch(e){if(seq===_listSeq)fail(e)}}
const refreshListSoon=debounce(refreshList,300);
/* caches: cleared only by dropCache; a failed load is not cached */
const CACHE={};
const cached=(key,load)=>CACHE[key]?Promise.resolve(CACHE[key]):load().then(x=>(CACHE[key]=x));
const dropCache=(...keys)=>keys.forEach(k=>delete CACHE[k]);
const loadClients=()=>cached('clients',()=>allRows('/api/clients'));
const clientOpts=blank=>(blank?[['',blank]]:[]).concat((CACHE.clients||[]).map(c=>[c.id,c.name]));
/* "new client" in the forms that need one, so an office without clients can start with any of them */
const NEW='new';
const noNewClient=v=>(v.client_id??(CACHE.clients?.length?'':NEW))!==NEW;
const clientFields=(l,{chg='pickClient',wide}={})=>[{k:'client_id',l,type:'select',opts:()=>[['','اختر'],[NEW,'+ عميل جديد'],...clientOpts()],req:1,chg,wide,def:()=>CACHE.clients?.length?'':NEW},
 {k:'new_client',l:'اسم العميل الجديد',req:1,off:noNewClient,wide},{k:'new_client_type',l:'نوع العميل الجديد',type:'select',opts:()=>opts('ClientType'),off:noNewClient,wide}];
function pickClient(select){const on=select.value===NEW,f=select.form;
 for(const k of ['new_client','new_client_type']){f.elements[k].disabled=!on;f.elements[k].closest('.fld').hidden=!on}
 if(on)f.elements.new_client.focus()}
CHG.pickClient=(d,el)=>pickClient(el);
/* the id for the API; adds the new client first. The form then holds that client, so sending it again
   after an error does not add a second one */
async function clientFor(v,f){
 if(v.client_id!==NEW)return v.client_id;
 const c=await api('POST','/api/clients',{body:{name:v.new_client.trim(),type:v.new_client_type||'individual'}});
 dropCache('clients');
 const s=f.elements.client_id;s.add(new Option(c.name,c.id));s.value=c.id;pickClient(s);
 return c.id}
const loadLists=kind=>cached('list:'+kind,()=>api('GET','/api/lists',{query:{kind}}));
const listOpts=kind=>[['','بدون تصنيف']].concat((CACHE['list:'+kind]||[]).map(x=>[x.id,x.name]));
const optsBlank=(name,blank='غير محدد')=>[['',blank]].concat(opts(name));
const pick=(o,keys)=>Object.fromEntries(keys.filter(k=>k in o).map(k=>[k,o[k]]));
/* active users (lawyers and admins) for selects */
const loadDirectory=()=>cached('directory',()=>api('GET','/api/users/directory'));
const userOpts=(blank='غير محدد')=>[['',blank]].concat((CACHE.directory||[]).map(u=>[u.id,u.name]));
const userName=id=>id?((CACHE.directory||[]).find(u=>u.id===id)?.name||'—'):'—';
const loadCaseOpts=()=>cached('cases',()=>allRows('/api/cases'));
const caseOpts=blank=>(blank?[['',blank]]:[]).concat((CACHE.cases||[]).map(c=>[c.id,`${c.title} (${c.internal_no})`]));
/* statuses that are not normal; the others are plain text (see state) */
const STATUS_CLS={on_hold:'warn'},PAY_CLS={partial:'warn',unpaid:'warn'};
const statusBadge=s=>state(lbl('MatterStatus',s),STATUS_CLS[s]);
const payBadge=s=>state(lbl('PaymentStatus',s),PAY_CLS[s]);
const invoiceBadge=i=>i.status==='issued'?payBadge(i.payment_status):badge(lbl('InvoiceStatus',i.status),i.status==='cancelled'?'':'warn');
const archivedBadge=x=>x?.archived_at?badge('مؤرشف'):'';
const MATTER_ROUTE={case:'case-',enforcement:'exec-',office:'office-'};
const matterGo=(type,id)=>MATTER_ROUTE[type]?MATTER_ROUTE[type]+id:'dashboard';
/* delegated events */
document.addEventListener('click',e=>{
 // a click outside a drop-down or the search closes it
 if(!e.target.closest('.menu'))closeMenus();if(!e.target.closest('.gsearch'))closeResults();
 const a=e.target.closest('[data-act]');
 if(a){const fn=ACT[a.dataset.act];if(fn){if(a.tagName!=='INPUT')e.preventDefault();e.stopPropagation();fn(a.dataset,a,e)}return}
 const g=e.target.closest('[data-go]');if(g){if(g.tagName==='A')e.preventDefault();closeMenus();if(g.dataset.tab){const r0=g.dataset.go.split('-')[0];pendingTab={r:r0,v:g.dataset.tab};ui.tab[r0]=g.dataset.tab}go(g.dataset.go)}});
document.addEventListener('submit',e=>{const f=e.target.closest('form[data-form]');if(!f)return;e.preventDefault();_form=f;const fn=FORM[f.dataset.form];if(fn){fn(Object.fromEntries(new FormData(f).entries()),f.dataset,f)}});
document.addEventListener('change',e=>{const a=e.target.closest('[data-change]');if(a&&CHG[a.dataset.change])CHG[a.dataset.change](a.dataset,a,e)});
document.addEventListener('input',e=>{const a=e.target.closest('[data-input]');if(a&&INP[a.dataset.input])INP[a.dataset.input](a.dataset,a,e)});
/* clickable things that a keyboard cannot activate by itself (see a11y) */
const KEY_CLICKABLE='[data-go]:not(a):not(button),a[data-act]:not([href])';
document.addEventListener('keydown',e=>{
 if(e.key==='Escape')return overlayOpen()?dismissOverlay():closeFloating();
 if(e.key==='Tab')return trapTab(e);
 if((e.key==='Enter'||e.key===' ')&&e.target.matches?.(KEY_CLICKABLE)){e.preventDefault();if(!e.repeat)e.target.click()}
});
/* typing marks the open drawer as changed; typing in a field also removes its error */
for(const type of ['input','change'])document.addEventListener(type,e=>{
 if(e.target?.closest?.('#overlay .drawer'))_dirty=true;
 if(e.target?.type==='date')echoDate(e.target);
 const name=e.target?.closest?.('.filepick')?.querySelector('.filename');
 if(name)name.textContent=e.target.files[0]?.name||'لم يُختر ملف';
 clearFieldError(e.target)});
window.addEventListener('hashchange',()=>{if(!_asking)dismissOverlay()});  // never leave a drawer over another page
ACT.closeOverlay=dismissOverlay;ACT.discardNo=()=>keepEditing();ACT.discardYes=()=>closeOverlay();ACT.confirmYes=()=>{const f=window.__confirm;closeOverlay();f&&f()};
/* the pressed tab or segment is marked at once, before its data arrives */
const press=btn=>{for(const b of btn.parentElement?.children||[]){const on=b===btn;b.classList.toggle('active',on);b.setAttribute('aria-pressed',on)}};
ACT.tab=(d,btn)=>{ui.tab[d.k]=d.v;press(btn);refresh()};
ACT.retryPage=()=>refresh();
/* ===== attachments ===== */
const fileUrl=(id,inline)=>`/api/attachments/${encodeURIComponent(id)}/file${inline?'?inline=true':''}`;
const isImage=m=>/^image\/(jpeg|png|webp)$/.test(m||'');
const isPreviewable=m=>isImage(m)||m==='application/pdf';
function upload(path,file,fields={}){const form=new FormData();form.append('file',file);
 for(const [k,v] of Object.entries(fields))if(v)form.append(k,v);return api('POST',path,{form})}
/* takes an API attachment */
const fileChip=(a,delAct)=>{const pic=isImage(a.mime_type)?`<img class="thumb" src="${fileUrl(a.id,true)}" alt="">`:icon('clip',16);
 return `<span class="file">${pic}<a data-act="viewFile" data-fid="${esc(a.id)}">${esc(a.name)}</a><span class="size">${fmtSize(a.size_bytes||0)}</span>${delAct?`<button class="btn ghost" title="حذف" aria-label="حذف ${esc(a.name)}" data-act="${delAct}" data-fid="${esc(a.id)}">${icon('trash',16)}</button>`:''}</span>`};
const attLink=(id,label='عرض الملف')=>id?`<a data-act="viewFile" data-fid="${esc(id)}">${icon('clip',16)} ${esc(label)}</a>`:'';
/* only attachment files may be framed, and only by our own pages (see attachments.py) */
function showAttachment(a){const url=fileUrl(a.id,true),shown=isPreviewable(a.mime_type);
 const body=isImage(a.mime_type)?`<div class="preview"><img src="${url}" alt=""></div>`:shown?`<div class="preview"><iframe src="${url}" title="${esc(a.name)}"></iframe></div>`:'<p>لا يمكن عرض هذا النوع هنا. نزّل الملف لفتحه.</p>';
 const open=shown?`<a class="btn" href="${url}" target="_blank" rel="noopener">فتح في نافذة جديدة</a>`:'';
 openDialog(`<h2>${esc(a.name)}</h2>${body}<div class="dfoot"><a class="btn primary" href="${fileUrl(a.id)}" download>تنزيل</a>${open}<button class="btn" data-act="closeOverlay">إغلاق</button></div>`,shown?'wide':'')}
/* the GET also renews an expired login before <img> or the new window loads the file */
ACT.viewFile=async d=>{
 try{showAttachment(await api('GET',`/api/attachments/${d.fid}`))}catch(e){fail(e)}};
const attRow=a=>`<div class="row"><div class="grow">${fileChip(a,'delAtt')}</div><span class="muted">${a.category_name?esc(a.category_name)+'، ':''}أُرفق ${dt(localDate(a.created_at))}${a.uploaded_by_name?'، '+esc(a.uploaded_by_name):''}</span><button class="btn ghost icon" title="تعديل" aria-label="تعديل ${esc(a.name)}" data-act="editAtt" data-id="${esc(a.id)}">${icon('edit',16)}</button></div>`;
const filesCard=(title,path,rows,emptyText)=>card(title,rows.length?`<div class="list">${rows.map(attRow).join('')}</div>`:empty(emptyText),{actions:`<label class="btn sm filebtn">${icon('upload',14)} إرفاق ملفات<input type="file" multiple data-change="uploadFiles" data-path="${esc(path)}"></label>`});
CHG.uploadFiles=async(d,el)=>{let n=0;
 const box=el.closest?.('.filebtn');
 const working=on=>{el.disabled=on;box?.classList.toggle('loading',on);box?.setAttribute('aria-busy',on)};
 working(true);
 for(const file of [...el.files]){try{await upload(d.path,file);n++}catch(e){fail(e)}}
 el.value='';working(false);if(n){say('تم رفع الملفات');refresh()}};
ACT.delAtt=d=>confirmDlg('حذف هذا المرفق؟ سيُزال من كل مكان مرتبط به.',async()=>{
 try{await api('DELETE',`/api/attachments/${d.fid}`);say('تم حذف المرفق');refresh()}catch(e){fail(e)}});
ACT.editAtt=async d=>{
 try{await loadLists('attachment_category')}catch(e){return fail(e)}
 openDrawer('تعديل المرفق','saveAtt',[{k:'name',l:'اسم الملف',req:1,full:1},{k:'category_id',l:'التصنيف',type:'select',opts:()=>listOpts('attachment_category'),full:1}],ROWS.get(d.id),`data-id="${esc(d.id)}"`)};
FORM.saveAtt=async(v,d,f)=>{busy(f,true);
 try{await api('PATCH',`/api/attachments/${d.id}`,{body:{name:v.name,category_id:v.category_id||null}});say('تم حفظ المرفق');closeOverlay();refresh()}
 catch(e){fail(e)}
 busy(f,false)};
const closeMenus=()=>$$('.menu-pop').forEach(m=>{m.hidden=true;m.closest?.('.menu')?.querySelector('button')?.setAttribute('aria-expanded','false')});
