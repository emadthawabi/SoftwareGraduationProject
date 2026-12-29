'use strict';
/* The owner pages (/owner/). They use js/02-core.js for drawing, forms and requests, but their login is
   another one: /api/platform with its own cookie. They show offices by name, state and totals only. */

/* ===== login ===== */
if(channel)channel.onmessage=null;       // messages between tabs of the office system are not for this page
renewLogin=async()=>false;               // this login is not renewed: after it ends, log in again
Object.assign(ERR_DETAIL,{'Invalid email, password or code':'البريد الإلكتروني أو كلمة المرور أو الرمز غير صحيح. قد يكون الرمز انتهى: انتظر الرمز التالي.',
 'This request was already answered':'سبق الرد على هذا الطلب. حدّث الصفحة.','A trial needs its last day':'حدّد آخر يوم في التجربة.',
 'Email already in use':'هذا البريد مستخدم في المنصة. اطلب من المكتب بريداً آخر.','Not found':'العنصر غير موجود. حدّث الصفحة.'});
const P='/api/platform';
const bdi=x=>x?`<bdi class="num">${esc(x)}</bdi>`:dash;
const when=iso=>iso?`${dt(localDate(iso))} <span class="muted">${localTime(iso)}</span>`:dash;
const LOGIN_FIELDS=[{k:'email',l:'البريد الإلكتروني',type:'email',req:1,ac:'username'},{k:'password',l:'كلمة المرور',type:'password',req:1,ac:'current-password'},
 {k:'code',l:'الرمز من تطبيق الهاتف (6 أرقام)',req:1,ac:'one-time-code'}];
function showLogin(){
 ME=null;_renderSeq++;closeOverlay();document.title='إدارة المنصة';
 $('#app').innerHTML=`<div class="auth"><section class="card"><div class="cb"><div class="brand"><div class="logo">${icon('scale',20)}</div><div>إدارة المنصة</div></div><form data-form="login">${LOGIN_FIELDS.map(f=>fld(f)).join('')}<button class="btn primary">تسجيل الدخول</button></form></div></section></div>`;
 $('[name=code]').inputMode='numeric';$('[name=email]').focus()}
FORM.login=async(v,d,f)=>{busy(f,true);
 try{
  // sent without api(): there a 401 means that the login ended
  const res=await send('POST',P+'/login',{body:{email:v.email,password:v.password,code:v.code.replace(/\s/g,'')}}),data=await readJson(res);
  if(!res.ok)throw new ApiError(res.status,data?.detail);
  ME=data;start()}
 catch(e){fail(e);f.elements.code.value='';f.elements.code.focus()}
 finally{busy(f,false)}};
ACT.logout=async()=>{try{await api('POST',P+'/logout')}catch(e){return fail(e)}location.reload()};
/* ===== shell ===== */
const NAV=[['dashboard','طلبات التجربة','users'],['offices','المكاتب','building'],['log','سجل المنصة','clock']];
/* the loading outlines of 02-core need these names; its "dashboard" is another page */
const NAVMAP={office:'offices'},l_title=r=>NAV.find(n=>n[0]===(r==='requests'?'dashboard':r))?.[1]||'';
SK.officeFile=[5];
const outline=skeleton;
skeleton=(r,id)=>outline(r==='dashboard'?'requests':r,id);
const closeResults=()=>{};
function closeNav(){$('#sidebar')?.classList.remove('open');$('.menu-btn')?.setAttribute('aria-expanded','false')}
function closeFloating(){closeMenus();closeNav()}
ACT.toggleNav=(d,btn)=>btn.setAttribute('aria-expanded',$('#sidebar').classList.toggle('open'));
ACT.closeNav=closeNav;
ACT.skipToPage=()=>{const page=$('#page');page.setAttribute('tabindex','-1');page.focus()};
function syncNav(r){closeNav();const cur=r==='office'?'offices':r;
 $('#nav').innerHTML=NAV.map(([k,l,i])=>`<button class="navitem ${k===cur?'active':''}" ${k===cur?'aria-current="page"':''} data-go="${k}">${icon(i)}<span>${l}</span></button>`).join('');
 document.title=NAV.find(n=>n[0]===cur)[1]+' - إدارة المنصة'}
function start(){
 $('#app').innerHTML=`<a class="skip" href="#page" data-act="skipToPage">تخطَّ إلى المحتوى</a><aside class="sidebar" id="sidebar"><div class="brand"><div class="logo">${icon('scale',20)}</div><div>إدارة المنصة</div></div><nav id="nav"></nav></aside><div class="navscrim" data-act="closeNav"></div>
 <div class="main"><header class="topbar"><button class="btn icon menu-btn" aria-label="القائمة" aria-expanded="false" data-act="toggleNav">${icon('menu')}</button><div class="grow"></div><span class="muted">${esc(ME.name)}</span><button class="btn" data-act="logout">تسجيل الخروج</button></header><main id="page"></main></div>`;
 return renderPage()}
/* ===== office state ===== */
const STATES={trial:'تجربة',active:'فعّال',read_only:'قراءة فقط',suspended:'موقوف'};
const STATE_NOTE={trial:'يعمل المكتب كاملاً حتى آخر يوم، ثم يصبح للقراءة فقط.',active:'يعمل المكتب كاملاً. إن حددت آخر يوم، يصبح بعده للقراءة فقط.',
 read_only:'يستطيع المكتب عرض ملفاته وتنزيلها، ولا يستطيع الإضافة أو التعديل.',suspended:'لا يستطيع أحد من المكتب الدخول، ولا رؤية مواعيد الجلسات.'};
/* a trial or subscription that ended is read-only whatever its state says */
const officeState=o=>o.status==='suspended'?badge(STATES.suspended,'bad'):o.status==='read_only'?badge(STATES.read_only,'warn')
 :o.read_only?badge(o.status==='trial'?'انتهت التجربة':'انتهى الاشتراك','warn'):esc(STATES[o.status]);
const endTag=o=>!o.ends_on?dash:o.read_only||o.status==='suspended'?dt(o.ends_on):dueTag(o.ends_on);
const plusDays=n=>{const d=new Date(today()+'T12:00:00');d.setDate(d.getDate()+n);return d.toISOString().slice(0,10)};
/* readable and easy to type: no 0/O or 1/l */
function newPassword(){const set='abcdefghjkmnpqrstuvwxyz23456789',n=crypto.getRandomValues(new Uint32Array(12));
 return [...n].map(x=>set[x%set.length]).join('').replace(/(.{4})(?=.)/g,'$1-')}
/* ===== trial requests ===== */
const REQ_TABS=[['new','جديدة'],['accepted','مقبولة'],['rejected','مرفوضة']];
const REQUEST_COLS=st=>[{h:'المكتب',f:r=>`<div class="cell-title">${esc(r.office_name)}</div><div class="muted">${esc(r.city)}، المستخدمون: ${bdi(r.team_size)}</div>`},
 {h:'صاحب الطلب',f:r=>`<div>${esc(r.name)}</div><div class="muted">${bdi(r.phone)}</div><div class="muted">${bdi(r.email)}</div>`},
 {h:'تاريخ الطلب',f:r=>when(r.created_at),cls:'hide-m'},
 st==='new'?{h:'',f:r=>`<div class="rowact" style="flex-wrap:wrap"><button class="btn sm" data-act="accept" data-id="${esc(r.id)}">قبول وإنشاء المكتب</button><button class="btn sm danger" data-act="reject" data-id="${esc(r.id)}">رفض</button></div>`}
 :{h:'تاريخ الرد',f:r=>when(r.decided_at)+(r.note?`<div class="muted">${esc(r.note)}</div>`:'')}];
ui.requests='new';
PAGES.dashboard=async()=>{const st=ui.requests,rows=keep(await api('GET',P+'/requests',{query:{status:st,limit:200}}));
 return head({title:'طلبات التجربة'})+`<section class="card"><div class="toolbar">${seg('reqTab',REQ_TABS,st)}</div>${table(REQUEST_COLS(st),rows,
  {go:r=>r.office_id?'office-'+r.office_id:'',emptyText:st==='new'?'لا توجد طلبات جديدة':'لا توجد طلبات'})}</section>`};
ACT.reqTab=d=>{ui.requests=d.v;refresh()};
const officeFields=()=>[{k:'office_name',l:'اسم المكتب',req:1,full:1},{k:'admin_name',l:'اسم مدير المكتب',req:1},{k:'phone',l:'الهاتف',type:'tel'},
 {k:'admin_email',l:'بريد المدير (اسم الدخول)',type:'email',req:1,full:1,ac:'off'},{k:'temporary_password',l:'كلمة مرور مؤقتة',req:1,full:1,ac:'off',def:newPassword()},
 {k:'status',l:'الحالة',type:'select',opts:()=>[['trial',STATES.trial],['active',STATES.active]]},{k:'ends_on',l:'آخر يوم',type:'date',def:plusDays(14)}];
ACT.accept=d=>{const r=ROWS.get(d.id);
 openDrawer('إنشاء مكتب جديد','newOffice',officeFields(),{office_name:r.office_name,admin_name:r.name,admin_email:r.email,phone:r.phone},`data-id="${esc(r.id)}"`,{btn:'إنشاء المكتب'})};
ACT.newOffice=()=>openDrawer('إنشاء مكتب جديد','newOffice',officeFields(),{},'',{btn:'إنشاء المكتب'});
FORM.newOffice=async(v,d,f)=>{busy(f,true);
 try{const body=clean(v),o=await api('POST',d.id?`${P}/requests/${d.id}/accept`:P+'/offices',{body});
  closeOverlay();await refresh();showAccess(o,body)}
 catch(e){fail(e)}
 finally{busy(f,false)}};
/* the only time the password is shown */
function showAccess(o,b){const lines=[`العنوان: ${location.origin}/`,`البريد الإلكتروني: ${b.admin_email}`,`كلمة المرور المؤقتة: ${b.temporary_password}`];
 openDialog(`<h2>أُنشئ المكتب «${esc(o.name)}»</h2><p>أرسل بيانات الدخول إلى مدير المكتب الآن، فلن تظهر كلمة المرور مرة أخرى. سيُطلب منه تغييرها عند أول دخول.</p>
 <div class="callout gap-above" id="access">${lines.map(x=>`<div>${esc(x)}</div>`).join('')}</div><div class="dfoot"><button class="btn primary" data-act="copyAccess">نسخ بيانات الدخول</button><button class="btn" data-act="closeOverlay">إغلاق</button></div>`)}
ACT.copyAccess=async(d,btn)=>{const text=[...$$('#access div')].map(x=>x.textContent).join('\n');
 try{await navigator.clipboard.writeText(text);btn.textContent='تم النسخ'}
 catch{const r=document.createRange();r.selectNodeContents($('#access'));getSelection().removeAllRanges();getSelection().addRange(r);toast('حُدّد النص. اضغط Ctrl+C لنسخه.')}};
ACT.reject=d=>openDrawer(`رفض طلب ${ROWS.get(d.id).office_name}`,'reject',[{k:'note',l:'السبب (لك فقط، لا يُرسل)',type:'textarea',full:1}],{},`data-id="${esc(d.id)}"`,{btn:'رفض الطلب',cls:'danger'});
FORM.reject=async(v,d,f)=>{busy(f,true);
 try{await api('POST',`${P}/requests/${d.id}/reject`,{body:clean(v)});say('رُفض الطلب');closeOverlay();refresh()}
 catch(e){fail(e)}
 finally{busy(f,false)}};
/* ===== offices ===== */
const OFFICE_COLS=[{h:'المكتب',f:o=>`<div class="cell-title">${esc(o.name)}</div><div class="muted">${o.phone?bdi(o.phone):''}</div>`},{h:'الحالة',f:officeState},{h:'آخر يوم',f:endTag},
 {h:'المستخدمون',cls:'n',f:o=>o.users},{h:'التخزين',cls:'n',f:o=>`<bdi>${o.storage_bytes?fmtSize(o.storage_bytes):'0 KB'}</bdi>`},{h:'آخر دخول',f:o=>o.last_login_at?dt(localDate(o.last_login_at)):'<span class="muted">لم يدخل أحد</span>',cls:'hide-m'}];
PAGES.offices=async()=>{const rows=await api('GET',P+'/offices');
 return head({title:'المكاتب',actions:`<button class="btn primary" data-act="newOffice">${icon('plus',16)} مكتب جديد</button>`})+
  `<section class="card">${table(OFFICE_COLS,rows,{go:o=>'office-'+o.id,emptyText:'لا توجد مكاتب بعد'})}</section>`};
DETAIL.office=['المكتب غير موجود','offices','العودة للمكاتب'];
PAGES.office=async id=>{let o;
 try{o=await api('GET',`${P}/offices/${id}`)}catch(e){if(isMissing(e))return notFound(...DETAIL.office);throw e}
 keep(o);const r=o.request;
 return head({parent:['المكاتب','offices'],title:esc(o.name),actions:`<button class="btn" data-act="officeState" data-id="${esc(o.id)}">${icon('edit',16)} تغيير الحالة</button>`})+
  strip([{l:'الحالة',v:officeState(o)},{l:'آخر يوم',v:endTag(o)},{l:'المستخدمون الفعّالون',v:o.users},{l:'التخزين',v:`<bdi>${o.storage_bytes?fmtSize(o.storage_bytes):'0 KB'}</bdi>`},{l:'آخر دخول',v:o.last_login_at?dt(localDate(o.last_login_at)):'لم يدخل أحد'}])+
  `<div class="grid g23"><div class="stack">${card('ما فعلته المنصة',logTable(o.log,false),{pad:false})}</div><div class="stack">${card('التواصل',dl(r?[['صاحب الطلب',esc(r.name)],['الهاتف',bdi(r.phone)],['البريد الإلكتروني',bdi(r.email)],['المدينة',esc(r.city)],['تاريخ الطلب',dt(localDate(r.created_at))]]
   :[['الهاتف',bdi(o.phone)],['تاريخ الإنشاء',dt(localDate(o.created_at))]]))}</div></div>`};
const stateFields=()=>[{k:'status',l:'الحالة',type:'select',opts:()=>Object.entries(STATES),full:1,chg:'stateNote'},{k:'ends_on',l:'آخر يوم (اختياري)',type:'date',full:1}];
const drawState=(id,v)=>openDrawer('تغيير حالة المكتب','officeState',stateFields(),v,`data-id="${esc(id)}"`,{btn:v.status==='suspended'?'إيقاف المكتب':'حفظ الحالة',cls:v.status==='suspended'?'danger':'primary',note:STATE_NOTE[v.status]});
ACT.officeState=d=>drawState(d.id,ROWS.get(d.id));
CHG.stateNote=(d,el)=>{const f=el.closest('form');drawState(f.dataset.id,Object.fromEntries(new FormData(f)));_dirty=true};
FORM.officeState=async(v,d,f)=>{busy(f,true);
 try{await api('PATCH',`${P}/offices/${d.id}`,{body:clean(v)});say('حُفظت الحالة');closeOverlay();refresh()}
 catch(e){fail(e)}
 finally{busy(f,false)}};
/* ===== log ===== */
const ACTIONS={login_success:'دخول',login_failure:'محاولة دخول فاشلة',office_created:'إنشاء مكتب',office_changed:'تغيير حالة مكتب',request_rejected:'رفض طلب'};
const stateText=s=>`${STATES[s.status]||s.status}${s.ends_on?` حتى ${fmtDate(s.ends_on)}`:''}`;
function logDetails(x){const d=x.details||{};
 if(d.before&&d.after)return `من ${esc(stateText(d.before))} إلى ${esc(stateText(d.after))}`;
 if(x.action==='office_created')return esc(stateText(d));
 return d.ip_address?`عنوان IP: ${bdi(d.ip_address)}`:esc(d.office||'')}
const logTable=(rows,offices=true)=>table([{h:'الوقت',f:x=>when(x.at)},{h:'العملية',f:x=>x.action==='login_failure'?badge(ACTIONS[x.action],'warn'):esc(ACTIONS[x.action]||x.action)},
 ...(offices?[{h:'المكتب',f:x=>x.office_name?esc(x.office_name):dash}]:[]),{h:'التفاصيل',f:x=>logDetails(x)||dash},{h:'المستخدم',f:x=>esc(x.owner_name||'—'),cls:'hide-m'}],rows,
 {go:x=>offices&&x.office_id?'office-'+x.office_id:'',emptyText:'لا توجد عمليات مسجلة'});
LIST.log=async()=>{const rows=await pageRows('log',P+'/log',{});return logTable(rows)+moreRows('log',rows)};
PAGES.log=async()=>head({title:'سجل المنصة'})+`<section class="card"><div id="list">${await LIST.log()}</div></section>`;
/* ===== boot ===== */
window.addEventListener('hashchange',()=>{closeFloating();window.__keepScroll=false;renderPage();window.scrollTo(0,0);window.__keepScroll=true});
(async()=>{try{const res=await send('GET',P+'/me');if(res.ok){ME=await readJson(res);return start()}}catch(e){fail(e)}showLogin()})();
