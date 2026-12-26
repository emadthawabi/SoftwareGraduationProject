'use strict';
/* ===== app shell: login screens, sidebar, topbar, global search, quick-add ===== */
let SCREEN='';  // 'login' or 'password' while that screen replaces the app
const authScreen=(title,body)=>`<div class="auth"><section class="card"><div class="cb"><div class="brand"><div class="logo">${icon('scale',20)}</div><div>${title}<small>نظام إدارة القضايا والعملاء</small></div></div>${body}</div></section></div>`;
function showAuth(screen,title,body){SCREEN=screen;_renderSeq++;closeOverlay();$('#app').innerHTML=authScreen(title,body)}
const LOGIN_FIELDS=[{k:'email',l:'البريد الإلكتروني',type:'email',req:1},{k:'password',l:'كلمة المرور',type:'password',req:1}];
const PASSWORD_FIELDS=[{k:'current_password',l:'كلمة المرور الحالية',type:'password',req:1,full:1},{k:'new_password',l:'كلمة المرور الجديدة (8 أحرف على الأقل)',type:'password',req:1,full:1},{k:'repeat',l:'تأكيد كلمة المرور الجديدة',type:'password',req:1,full:1}];
function showLogin(message=''){
 ME=null;
 if(SCREEN==='login')return;  // several calls can fail at once: keep what the user typed
 showAuth('login','المكتب القانوني',`<form data-form="login">${LOGIN_FIELDS.map(f=>fld(f)).join('')}<button class="btn primary">تسجيل الدخول</button></form>${message?`<div class="callout warn">${esc(message)}</div>`:''}`);
}
function showChangePassword(){
 if(SCREEN==='password')return;
 showAuth('password','تغيير كلمة المرور',`<p class="muted">يجب تغيير كلمة المرور قبل المتابعة.</p><form data-form="changePassword">${PASSWORD_FIELDS.map(f=>fld(f)).join('')}<button class="btn primary">حفظ</button></form><button class="btn ghost" data-act="logout">تسجيل الخروج</button>`);
}
FORM.login=async v=>{
 try{ME=await api('POST','/api/auth/login',{body:{email:v.email,password:v.password}})}catch(e){return fail(e)}
 await startApp();
};
FORM.changePassword=async v=>{
 if(v.new_password.length<8)return toast('كلمة المرور الجديدة 8 أحرف على الأقل');
 if(v.new_password!==v.repeat)return toast('كلمتا المرور غير متطابقتين');
 const forced=SCREEN==='password';
 try{ME=await api('POST','/api/auth/change-password',{body:{current_password:v.current_password,new_password:v.new_password}})}catch(e){return fail(e)}
 toast('تم تغيير كلمة المرور');
 if(forced)await startApp();else closeOverlay();
};
ACT.openPassword=()=>{closeMenus();openDrawer('تغيير كلمة المرور','changePassword',PASSWORD_FIELDS,{})};
ACT.logout=async()=>{try{await api('POST','/api/auth/logout')}catch(e){return fail(e)}showLogin()};
ICONS.cash='M2 6h20v12H2z M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6 M6 12h.01 M18 12h.01';
const NAV=[
 {g:'',items:[['dashboard','لوحة التحكم','home']]},
 {g:'العمل القانوني',items:[['cases','القضايا','briefcase','open_cases'],['sessions','الجلسات','calendar','sessions_next_7_days'],['exec','القضايا التنفيذية','gavel','open_execs'],['office','ملفات المكتب','folder','open_office_files']]},
 {g:'العملاء والمالية',items:[['clients','العملاء','users','clients'],['invoices','الفواتير','receipt'],['receipts','المقبوضات','cash'],['expenses','المصاريف','wallet']]},
 {g:'الإدارة',admin:true,items:[['users','المستخدمون','users'],['settings','إعدادات المكتب','building'],['audit','سجل العمليات','clock'],['lists','القوائم','menu']]}];
const NAVMAP={case:'cases',client:'clients',invoice:'invoices',receipt:'receipts'};
/* the "new" menu; an entry with a 4th item is for admins only */
const NEW_MENU=[['newCase','قضية','briefcase'],['newSession','جلسة','calendar'],['newClient','عميل','users'],['newInvoice','فاتورة','receipt'],
 ['newReceipt','مقبوض','cash'],['newExec','ملف تنفيذي','gavel'],['newOffice','ملف مكتب','folder'],['newExpense','مصروف','wallet'],['newUser','مستخدم','users',1]];
const officeName=()=>ME?.office_name||'المكتب القانوني';
function buildShell(){
 SCREEN='';
 document.title=officeName();
 $('#app').innerHTML=`<aside class="sidebar" id="sidebar"><div class="brand"><div class="logo">${icon('scale',20)}</div><div>${esc(officeName())}<small>نظام إدارة القضايا والعملاء</small></div></div><nav id="nav"></nav></aside>
 <div class="main"><header class="topbar"><button class="btn icon menu-btn" data-act="toggleNav">${icon('menu')}</button>
 <div class="gsearch">${icon('search')}<input id="gs" type="search" placeholder="بحث سريع: قضية، عميل، رقم دعوى، ملف..." autocomplete="off" data-input="gsearch"><div class="gresults" id="gresults" hidden></div></div>
 <div class="grow"></div><div class="menu"><button class="btn" data-act="toggleUser">${icon('users',16)} ${esc(ME.name)}</button><div class="menu-pop" id="usermenu" hidden>
 <button data-act="openPassword">${icon('edit',16)} تغيير كلمة المرور</button><button data-act="logout">${icon('x',16)} تسجيل الخروج</button></div></div><div class="menu"><button class="btn primary" data-act="toggleNew">${icon('plus',16)} جديد</button><div class="menu-pop" id="newmenu" hidden>
 ${NEW_MENU.filter(x=>!x[3]||isAdmin()).map(([a,l,i])=>`<button data-act="${a}">${icon(i,16)} ${l}</button>`).join('')}</div></div></header>
 <main id="page"></main></div>`;
}
/* rebuilds the sidebar and top bar after ME changes (own name, office name), then the page */
function refreshShell(){buildShell();return renderPage()}
let NAV_COUNTS={};
const loadCounts=()=>api('GET','/api/nav-counts').then(c=>(NAV_COUNTS=c||{})).catch(e=>{if(!e?.handled)console.warn('nav counts',e);return NAV_COUNTS});
function drawNav(r){
 if(!$('#nav'))return;  // the login screen replaced the app
 const cur=NAVMAP[r]||r;
 $('#nav').innerHTML=NAV.filter(g=>!g.admin||isAdmin()).map(g=>`${g.g?`<div class="navgroup">${g.g}</div>`:''}${g.items.map(([k,l,i,c])=>`<button class="navitem ${k===cur?'active':''}" data-go="${k}">${icon(i)}<span>${l}</span>${c&&NAV_COUNTS[c]!=null?`<span class="count">${NAV_COUNTS[c]}</span>`:''}</button>`).join('')}`).join('');
 $('#sidebar').classList.remove('open');const t=l_title(cur);document.title=(t?t+' · ':'')+officeName()}
function syncNav(r){drawNav(r);loadCounts().then(()=>{if(route().r===r)drawNav(r)})}
const l_title=k=>NAV.flatMap(g=>g.items).find(i=>i[0]===k)?.[1]||'';
ACT.toggleNav=()=>$('#sidebar').classList.toggle('open');
const toggleMenu=id=>{const m=$(id),open=m.hidden;closeMenus();m.hidden=!open};
ACT.toggleNew=()=>toggleMenu('#newmenu');
ACT.toggleUser=()=>toggleMenu('#usermenu');
const SEARCH_GO={case:r=>'case-'+r.id,client:r=>'client-'+r.id,enforcement:r=>'exec-'+r.id,office:r=>'office-'+r.id,
 invoice:r=>'invoice-'+r.id};
const searchItem=r=>`<div class="ritem" data-go="${SEARCH_GO[r.type](r)}"><span class="rtype">${esc(r.type==='office'&&r.kind?lbl('OfficeFileKind',r.kind):lbl('SearchType',r.type))}</span><div><div class="bold">${esc(r.title)}${r.archived?' '+badge('مؤرشف','neutral'):''}</div><div class="small muted">${esc(r.subtitle||'')}</div></div></div>`;
let _gsSeq=0;
async function gsearchNow(q){
 if($('#gs').value.trim()!==q)return;  // the text changed while we waited
 const seq=++_gsSeq,box=$('#gresults');let rows;
 try{rows=await api('GET','/api/search',{query:{q,per_type:5}})}catch(e){if(seq===_gsSeq)fail(e);return}
 if(seq!==_gsSeq)return;
 box.innerHTML=rows.map(searchItem).join('')||'<div class="empty">لا توجد نتائج</div>';
 box.hidden=false}
const gsearchSoon=debounce(gsearchNow,250);
INP.gsearch=(d,el)=>{const q=el.value.trim();if(q.length<2){_gsSeq++;$('#gresults').hidden=true;return}gsearchSoon(q)};
document.addEventListener('click',e=>{if(e.target.closest('#gresults [data-go]'))$('#gs').value=''});
