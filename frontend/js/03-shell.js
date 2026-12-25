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
const NAV=[
 {g:'',items:[['dashboard','لوحة التحكم','home']]},
 {g:'العمل القانوني',items:[['cases','القضايا','briefcase',()=>db.cases.filter(c=>c.status==='ongoing').length],['sessions','الجلسات','calendar',()=>db.sessions.filter(s=>{const n=daysTo(s.date);return n>=0&&n<=7}).length],['exec','القضايا التنفيذية','gavel',()=>db.exec.filter(x=>x.status==='ongoing').length],['office','ملفات المكتب','folder',()=>db.office.filter(x=>x.status==='open').length]]},
 {g:'العملاء والمالية',items:[['clients','العملاء','users',()=>db.clients.length],['invoices','الفواتير','receipt'],['expenses','المصاريف','wallet']]}];
const NAVMAP={case:'cases',client:'clients'};
function buildShell(){
 SCREEN='';
 document.title=ME.office_name||'المكتب القانوني';
 $('#app').innerHTML=`<aside class="sidebar" id="sidebar"><div class="brand"><div class="logo">${icon('scale',20)}</div><div>${esc(ME.office_name||'المكتب القانوني')}<small>نظام إدارة القضايا والعملاء</small></div></div><nav id="nav"></nav></aside>
 <div class="main"><header class="topbar"><button class="btn icon menu-btn" data-act="toggleNav">${icon('menu')}</button>
 <div class="gsearch">${icon('search')}<input id="gs" type="search" placeholder="بحث سريع: قضية، عميل، رقم دعوى، ملف..." autocomplete="off" data-input="gsearch"><div class="gresults" id="gresults" hidden></div></div>
 <div class="grow"></div><div class="menu"><button class="btn" data-act="toggleUser">${icon('users',16)} ${esc(ME.name)}</button><div class="menu-pop" id="usermenu" hidden>
 <button data-act="openPassword">${icon('edit',16)} تغيير كلمة المرور</button><button data-act="logout">${icon('x',16)} تسجيل الخروج</button></div></div><div class="menu"><button class="btn primary" data-act="toggleNew">${icon('plus',16)} جديد</button><div class="menu-pop" id="newmenu" hidden>
 ${[['newCase','قضية','briefcase'],['newSession','جلسة','calendar'],['newClient','عميل','users'],['newInvoice','فاتورة','receipt'],['newExec','ملف تنفيذي','gavel'],['newOffice','ملف مكتب','folder'],['newExpense','مصروف','wallet']].map(([a,l,i])=>`<button data-act="${a}">${icon(i,16)} ${l}</button>`).join('')}</div></div></header>
 <main id="page"></main></div>`;
}
function syncNav(r){const cur=NAVMAP[r]||r;$('#nav').innerHTML=NAV.map(g=>`${g.g?`<div class="navgroup">${g.g}</div>`:''}${g.items.map(([k,l,i,c])=>`<button class="navitem ${k===cur?'active':''}" data-go="${k}">${icon(i)}<span>${l}</span>${c?`<span class="count">${c()}</span>`:''}</button>`).join('')}`).join('');$('#sidebar').classList.remove('open');document.title=l_title(cur)+' · المكتب القانوني'}
const l_title=k=>NAV.flatMap(g=>g.items).find(i=>i[0]===k)?.[1]||'';
ACT.toggleNav=()=>$('#sidebar').classList.toggle('open');
const toggleMenu=id=>{const m=$(id),open=m.hidden;closeMenus();m.hidden=!open};
ACT.toggleNew=()=>toggleMenu('#newmenu');
ACT.toggleUser=()=>toggleMenu('#usermenu');
INP.gsearch=(d,el)=>{const q=el.value.trim().toLowerCase(),box=$('#gresults');if(!q){box.hidden=true;return}
 const m=(...a)=>a.some(x=>String(x??'').toLowerCase().includes(q));const res=[];
 db.cases.filter(c=>m(c.title,c.courtNo,c.officeNo,c.opponent,c.stageNo,clientName(c.clientId))).forEach(c=>res.push(['قضية',c.title,`${c.courtNo} · ${clientName(c.clientId)}`,'case-'+c.id]));
 db.clients.filter(c=>m(c.name,c.phone,c.email)).forEach(c=>res.push(['عميل',c.name,c.phone,'client-'+c.id]));
 db.exec.filter(x=>m(x.execNo,x.debtor,clientName(x.clientId))).forEach(x=>res.push(['تنفيذ',x.execNo,`${clientName(x.clientId)} ضد ${x.debtor}`,'exec-'+x.id]));
 db.office.filter(x=>m(x.title,x.ref,clientName(x.clientId))).forEach(x=>res.push([OFFICE_KINDS[x.kind],x.title,clientName(x.clientId),'office-'+x.id]));
 box.innerHTML=res.slice(0,10).map(r=>`<div class="ritem" data-go="${r[3]}"><span class="rtype">${r[0]}</span><div><div class="bold">${esc(r[1])}</div><div class="small muted">${esc(r[2])}</div></div></div>`).join('')||'<div class="empty">لا توجد نتائج</div>';box.hidden=false};
document.addEventListener('click',e=>{if(e.target.closest('#gresults [data-go]'))$('#gs').value=''});
