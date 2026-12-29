'use strict';
/* ===== app shell: login screens, sidebar, topbar, global search, quick-add ===== */
let SCREEN='';  // 'login' or 'password' while that screen replaces the app
const authScreen=(title,body)=>`<div class="auth"><section class="card"><div class="cb"><div class="brand"><div class="logo">${icon('scale',20)}</div><div>${title}</div></div>${body}</div></section></div>`;
function showAuth(screen,title,body){SCREEN=screen;_renderSeq++;closeOverlay();$('#app').innerHTML=authScreen(title,body)}
const LOGIN_FIELDS=[{k:'email',l:'البريد الإلكتروني',type:'email',req:1,ac:'username'},{k:'password',l:'كلمة المرور',type:'password',req:1,ac:'current-password'}];
const PASSWORD_FIELDS=[{k:'current_password',l:'كلمة المرور الحالية',type:'password',ac:'current-password',req:1,full:1},{k:'new_password',l:'كلمة المرور الجديدة (10 أحرف على الأقل)',type:'password',ac:'new-password',req:1,full:1},{k:'repeat',l:'تأكيد كلمة المرور الجديدة',type:'password',ac:'new-password',req:1,full:1}];
function showLogin(message=''){
 ME=null;
 if(SCREEN==='login')return;  // several calls can fail at once: keep what the user typed
 showAuth('login','المكتب القانوني',`<form data-form="login">${LOGIN_FIELDS.map(f=>fld(f)).join('')}<button class="btn primary">تسجيل الدخول</button></form>${message?`<div class="callout warn">${esc(message)}</div>`:''}`);
}
function showChangePassword(){
 if(SCREEN==='password')return;
 showAuth('password','تغيير كلمة المرور',`<p class="muted">يجب تغيير كلمة المرور قبل المتابعة.</p><form data-form="changePassword">${PASSWORD_FIELDS.map(f=>fld(f)).join('')}<button class="btn primary">تغيير كلمة المرور</button></form><button class="btn ghost" data-act="logout">تسجيل الخروج</button>`);
}
FORM.login=async(v,d,f)=>{busy(f,true);
 try{if(setUser(await api('POST','/api/auth/login',{body:{email:v.email,password:v.password}})))await startApp()}
 catch(e){fail(e)}
 finally{busy(f,false)}
};
/* shows a local check under its field; as a toast only when the form has no such field */
const rejectField=(f,name,text)=>{const el=showFieldError(f,name,text);if(el)el.focus();else toast(text)};
FORM.changePassword=async(v,d,f)=>{
 if(v.new_password.length<PASSWORD_MIN)return rejectField(f,'new_password',`كلمة المرور الجديدة ${PASSWORD_MIN} أحرف على الأقل`);
 if(v.new_password!==v.repeat)return rejectField(f,'repeat','كلمتا المرور غير متطابقتين');
 const forced=SCREEN==='password';
 busy(f,true);
 try{setUser(await api('POST','/api/auth/change-password',{body:{current_password:v.current_password,new_password:v.new_password}}))}catch(e){return fail(e)}
 finally{busy(f,false)}
 toast('تم تغيير كلمة المرور','success');
 if(forced)await startApp();else closeOverlay();
};
ACT.openPassword=()=>{closeMenus();openDrawer('تغيير كلمة المرور','changePassword',PASSWORD_FIELDS,{},'',{btn:'تغيير كلمة المرور'})};
/* the reload drops everything this user loaded */
ACT.logout=async()=>{try{await api('POST','/api/auth/logout')}catch(e){return fail(e)}
 channel?.postMessage({user:null});showLogin();location.reload()};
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
/* only when it changes what the user can do, or will within a week */
function officeNotice(){
 const {office_status:st,office_ends_on:end,read_only}=ME,days=end?daysTo(end):null,trial=st==='trial';
 const after='يمكنك عرض ملفاتك وتنزيلها، ولا يمكنك الإضافة أو التعديل.';
 let text='';
 if(read_only)text=`${end&&days<0?(trial?'انتهت التجربة':'انتهى الاشتراك')+` في ${fmtDate(end)}. `:'حساب المكتب للقراءة فقط. '}${after}`;
 else if(days!==null&&days<=7)text=`آخر يوم في ${trial?'التجربة':'الاشتراك'}: ${fmtDate(end)} (${days===0?'اليوم':days===1?'غداً':'بعد '+daysText(days)}). بعده ${after}`;
 return text?`<div class="officenotice"><div class="callout warn" role="note">${esc(text)}</div></div>`:''}
function buildShell(){
 SCREEN='';
 document.title=officeName();
 $('#app').innerHTML=`<a class="skip" href="#page" data-act="skipToPage">تخطَّ إلى المحتوى</a><aside class="sidebar" id="sidebar"><div class="brand"><div class="logo">${icon('scale',20)}</div><div>${esc(officeName())}</div></div><nav id="nav"></nav></aside><div class="navscrim" data-act="closeNav"></div>
 <div class="main"><header class="topbar"><button class="btn icon menu-btn" aria-label="القائمة" aria-expanded="false" data-act="toggleNav">${icon('menu')}</button>
 <div class="gsearch">${icon('search')}<input id="gs" type="search" aria-label="بحث سريع" placeholder="ابحث عن قضية أو عميل أو رقم دعوى أو ملف" autocomplete="off" data-input="gsearch"><div class="gresults" id="gresults" aria-live="polite" hidden></div></div>
 <div class="grow"></div><div class="menu"><button class="btn" aria-label="${esc(ME.name)}" aria-expanded="false" data-act="toggleUser">${icon('users',16)} <span class="uname">${esc(ME.name)}</span></button><div class="menu-pop" id="usermenu" hidden>
 <button data-act="openPassword">تغيير كلمة المرور</button><button data-act="logout">تسجيل الخروج</button></div></div><div class="menu" ${ME.read_only?'hidden':''}><button class="btn" aria-expanded="false" data-act="toggleNew">${icon('plus',16)} جديد</button><div class="menu-pop" id="newmenu" hidden>
 ${NEW_MENU.filter(x=>!x[3]||isAdmin()).map(([a,l,i])=>`<button data-act="${a}">${icon(i,16)} ${l}</button>`).join('')}</div></div></header>
 ${officeNotice()}<main id="page"></main></div>`;
}
/* rebuilds the sidebar and top bar after ME changes (own name, office name), then the page */
function refreshShell(){buildShell();return renderPage()}
let NAV_COUNTS={};
const loadCounts=()=>api('GET','/api/nav-counts').then(c=>(NAV_COUNTS=c||{})).catch(e=>{if(!e?.handled)console.warn('nav counts',e);return NAV_COUNTS});
function drawNav(r){
 if(!$('#nav'))return;  // the login screen replaced the app
 const cur=NAVMAP[r]||r;
 $('#nav').innerHTML=NAV.filter(g=>!g.admin||isAdmin()).map(g=>`${g.g?`<div class="navgroup">${g.g}</div>`:''}${g.items.map(([k,l,i,c])=>`<button class="navitem ${k===cur?'active':''}" ${k===cur?'aria-current="page"':''} data-go="${k}">${icon(i)}<span>${l}</span>${c&&NAV_COUNTS[c]!=null?`<span class="count">${NAV_COUNTS[c]}</span>`:''}</button>`).join('')}`).join('');
 const t=l_title(cur);document.title=(t?t+' - ':'')+officeName()}
function syncNav(r){closeNav();drawNav(r);loadCounts().then(()=>{if(route().r===r)drawNav(r)})}
const l_title=k=>NAV.flatMap(g=>g.items).find(i=>i[0]===k)?.[1]||'';
/* the side menu of a phone screen */
ACT.toggleNav=(d,btn)=>{const open=$('#sidebar').classList.toggle('open');btn?.setAttribute('aria-expanded',open);
 if(open)$('.navitem.active')?.focus()};
function closeNav(){$('#sidebar')?.classList.remove('open');$('.menu-btn')?.setAttribute('aria-expanded','false')}
ACT.closeNav=()=>{closeNav();$('.menu-btn')?.focus()};
/* the hash is the router, so the skip link moves the focus itself */
ACT.skipToPage=()=>{const page=$('#page');page.setAttribute('tabindex','-1');page.focus()};
const toggleMenu=id=>{const m=$(id),open=m.hidden;closeMenus();m.hidden=!open;m.closest?.('.menu')?.querySelector('button')?.setAttribute('aria-expanded',open)};
ACT.toggleNew=()=>toggleMenu('#newmenu');
ACT.toggleUser=()=>toggleMenu('#usermenu');
const SEARCH_GO={case:r=>'case-'+r.id,client:r=>'client-'+r.id,enforcement:r=>'exec-'+r.id,office:r=>'office-'+r.id,
 invoice:r=>'invoice-'+r.id};
const searchItem=r=>`<div class="ritem" data-go="${esc(SEARCH_GO[r.type](r))}"><span class="rtype">${esc(r.type==='office'&&r.kind?lbl('OfficeFileKind',r.kind):lbl('SearchType',r.type))}</span><div><div class="bold">${esc(r.title)}${r.archived?' '+badge('مؤرشف'):''}</div><div class="muted">${esc(r.subtitle||'')}</div></div></div>`;
let _gsSeq=0;
async function gsearchNow(q){
 if($('#gs').value.trim()!==q)return;  // the text changed while we waited
 const seq=++_gsSeq,box=$('#gresults');let rows;
 try{rows=await api('GET','/api/search',{query:{q,per_type:5}})}catch(e){if(seq===_gsSeq)fail(e);return}
 if(seq!==_gsSeq)return;
 box.innerHTML=rows.map(searchItem).join('')||'<div class="empty">لا توجد نتائج. جرّب كلمة أخرى.</div>';
 a11y(box);box.hidden=false}
const gsearchSoon=debounce(gsearchNow,250);
INP.gsearch=(d,el)=>{const q=el.value.trim();if(q.length<2){_gsSeq++;$('#gresults').hidden=true;return}gsearchSoon(q)};
function closeResults(){_gsSeq++;const box=$('#gresults');if(box)box.hidden=true}
document.addEventListener('click',e=>{if(e.target.closest('#gresults [data-go]')){$('#gs').value='';closeResults()}});
/* arrows move through the search results; Enter opens one (in the box: the first) */
document.addEventListener('keydown',e=>{
 if(!e.target.closest?.('.gsearch'))return;
 const box=$('#gresults'),items=$$('.ritem',box),at=items.indexOf(e.target);
 if(e.key==='ArrowDown'&&items.length&&$('#gs').value.trim().length>=2){e.preventDefault();box.hidden=false;items[Math.min(at+1,items.length-1)].focus()}
 else if(e.key==='ArrowUp'&&at>=0){e.preventDefault();(items[at-1]||$('#gs')).focus()}
 else if(e.key==='Enter'&&e.target.id==='gs'&&!box.hidden&&items[0]){e.preventDefault();items[0].click()}
});
/* Escape without a drawer: close the open drop-down, side menu or search results */
function closeFloating(){
 const menu=$$('.menu-pop').find(x=>!x.hidden),box=$('#gresults');
 if(menu){const toggle=menu.closest('.menu').querySelector('button');closeMenus();toggle.focus()}
 else if($('#sidebar')?.classList.contains('open'))ACT.closeNav();
 else if(box&&!box.hidden){closeResults();$('#gs').focus()}
}
window.addEventListener('hashchange',()=>{closeNav();closeMenus();closeResults()});
