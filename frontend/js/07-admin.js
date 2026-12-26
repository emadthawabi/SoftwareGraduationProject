'use strict';
/* ===== admin pages: users, office settings, audit log, lists (admins only) ===== */
Object.assign(ERR_DETAIL,{'Email already in use':'البريد الإلكتروني مستخدم من قبل',
 'You cannot change your own role':'لا يمكنك تغيير دورك بنفسك','You cannot deactivate yourself':'لا يمكنك إيقاف حسابك بنفسك',
 'User not found':'المستخدم غير موجود','This name is already in the list':'هذا الاسم موجود في القائمة من قبل',
 'List item not found':'العنصر غير موجود في القائمة','Unknown table':'نوع السجل غير معروف',
 'to cannot be before from':'تاريخ النهاية قبل تاريخ البداية'});
Object.assign(ui.f,{users:{q:''},audit:{user:'',action:'',table:'',record:'',from:'',to:'',offset:0}});
/* a lawyer or secretary sees this instead of an admin page; no API call is made */
const forbiddenPage=()=>head({title:'غير مسموح'})+card('',empty('هذه الصفحة لمدير المكتب فقط.','alert'));
const adminOnly=page=>id=>isAdmin()?page(id):forbiddenPage();
const notAdmin=()=>{if(isAdmin())return false;toast(ERR_DETAIL['Admin only']);return true};
const loadUsers=()=>cached('users',()=>api('GET','/api/users',{query:{limit:200}}));
/* ===== users ===== */
const isLocked=u=>!!u.locked_until&&new Date(u.locked_until)>new Date();
const userState=u=>(u.is_active?badge('فعّال','ok'):badge('موقوف','neutral'))+
 (u.must_change_password?' '+badge('بانتظار تغيير كلمة المرور','warn'):'')+(isLocked(u)?' '+badge('مقفل مؤقتاً','bad'):'');
const userBtn=(act,id,label)=>`<button class="btn ghost sm" data-act="${act}" data-id="${id}">${label}</button>`;
/* resetting your own password would end your own login: use "تغيير كلمة المرور" in the user menu instead */
const userButtons=u=>(u.id===ME.id?'':userBtn('resetUserPassword',u.id,'كلمة مرور مؤقتة'))+
 (!u.is_active?userBtn('activateUser',u.id,'تفعيل'):(isLocked(u)?userBtn('activateUser',u.id,'فك القفل'):'')+userBtn('deactivateUser',u.id,'إيقاف'));
const USER_COLS=[
 {h:'المستخدم',f:u=>`<div class="cell-title">${esc(u.name)}${u.id===ME.id?' '+badge('أنت','info'):''}</div><div class="small muted"><bdi>${esc(u.email)}</bdi></div>`},
 {h:'الدور',f:u=>badge(lbl('UserRole',u.role))},
 {h:'الهاتف',f:u=>bdi(u.phone),cls:'hide-m'},
 {h:'رقم الترخيص',f:u=>bdi(u.license_no),cls:'hide-m'},
 {h:'الحالة',f:userState},
 {h:'آخر دخول',f:u=>dtTime(u.last_login_at),cls:'hide-m'},
 {h:'',f:u=>rowBtns('editUser','',u.id,userButtons(u))}];
LIST.users=async()=>{const rows=keep(await api('GET','/api/users',{query:{q:ui.f.users.q,limit:200}}));
 return table(USER_COLS,rows,{emptyText:'لا يوجد مستخدمون مطابقون'})};
PAGES.users=adminOnly(async()=>{const list=await LIST.users();
 return head({title:'المستخدمون',sub:'حسابات الدخول وأدوار فريق المكتب',actions:`<button class="btn primary" data-act="newUser">${icon('plus',16)} مستخدم جديد</button>`})+
 `<section class="card"><div class="toolbar"><input type="search" placeholder="ابحث بالاسم أو البريد الإلكتروني..." value="${esc(ui.f.users.q)}" data-input="filter" data-p="users" data-key="q"></div><div id="list">${list}</div></section>`});
const USER_EDIT_FIELDS=[{k:'name',l:'الاسم',req:1,full:1},{k:'phone',l:'الهاتف',type:'tel'},
 {k:'role',l:'الدور',type:'select',opts:()=>opts('UserRole'),req:1},{k:'license_no',l:'رقم ترخيص المحاماة'}];
SCH.userNew=[USER_EDIT_FIELDS[0],{k:'email',l:'البريد الإلكتروني',type:'email',req:1},...USER_EDIT_FIELDS.slice(1),
 {k:'temporary_password',l:'كلمة مرور مؤقتة (8 أحرف على الأقل)',req:1,full:1}];
SCH.userEdit=USER_EDIT_FIELDS;
const PASSWORD_MIN=8;
ACT.newUser=()=>{if(notAdmin())return;openDrawer('مستخدم جديد','saveUser',SCH.userNew,{role:'lawyer'})};
ACT.editUser=d=>{if(notAdmin())return;openDrawer('تعديل المستخدم','saveUser',SCH.userEdit,ROWS.get(d.id),`data-id="${d.id}"`)};
FORM.saveUser=async(v,d,f)=>{
 if(notAdmin())return;
 if(!d.id&&v.temporary_password.length<PASSWORD_MIN)return toast('كلمة المرور المؤقتة 8 أحرف على الأقل');
 busy(f,true);
 try{
  const schema=d.id?SCH.userEdit:SCH.userNew;
  const u=await api(d.id?'PATCH':'POST',d.id?`/api/users/${d.id}`:'/api/users',{body:pick(clean(v),schema.map(x=>x.k))});
  dropCache('users','directory');closeOverlay();toast(d.id?'تم حفظ المستخدم':'تمت إضافة المستخدم');
  if(u.id===ME.id){ME.name=u.name;refreshShell()}
  else if(!d.id)go('users');  // the "new" menu works from any page
  else refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.resetUserPassword=d=>{if(notAdmin())return;
 openDrawer('كلمة مرور مؤقتة: '+ROWS.get(d.id).name,'saveUserPassword',[{k:'temporary_password',l:'كلمة المرور المؤقتة الجديدة (8 أحرف على الأقل)',req:1,full:1}],{},`data-id="${d.id}"`)};
FORM.saveUserPassword=async(v,d,f)=>{
 if(notAdmin())return;
 if(v.temporary_password.length<PASSWORD_MIN)return toast('كلمة المرور المؤقتة 8 أحرف على الأقل');
 busy(f,true);
 try{
  await api('POST',`/api/users/${d.id}/reset-password`,{body:{temporary_password:v.temporary_password}});
  closeOverlay();toast('تم تعيين كلمة مرور مؤقتة؛ سيُطلب تغييرها عند الدخول');dropCache('users');refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.deactivateUser=d=>{if(notAdmin())return;
 confirmDlg(`إيقاف حساب ${ROWS.get(d.id).name}؟ لن يتمكن من الدخول وتُنهى جلساته المفتوحة.`,async()=>{
  try{await api('POST',`/api/users/${d.id}/deactivate`);dropCache('users','directory');toast('تم إيقاف الحساب');refresh()}catch(e){fail(e)}},
  {title:'تأكيد الإيقاف',btn:'إيقاف',cls:'danger'})};
/* also unlocks an account that was locked after too many wrong passwords */
ACT.activateUser=async d=>{if(notAdmin())return;
 try{await api('POST',`/api/users/${d.id}/activate`);dropCache('users','directory');toast('تم تفعيل الحساب');refresh()}catch(e){fail(e)}};
/* ===== office settings ===== */
PAGES.settings=adminOnly(async()=>{const o=keep(await api('GET','/api/office'));
 const info=card('بيانات المكتب',dl([['اسم المكتب',esc(o.name)],['الهاتف',o.phone?bdi(o.phone):''],['العنوان',esc(o.address||'')],
  ['الحالة',badge(lbl('OfficeStatus',o.status),o.status==='active'?'ok':'warn')],['تاريخ الإنشاء',dt(localDate(o.created_at))]]));
 const lists=card('','<div class="row between"><div>أنواع المصاريف وتصنيفات المرفقات</div><button class="btn sm" data-go="lists">القوائم</button></div>');
 return head({title:'إعدادات المكتب',sub:'بيانات المكتب التي تظهر في النظام',actions:`<button class="btn" data-act="editOfficeDetails" data-id="${o.id}">${icon('edit',16)} تعديل</button>`})+
  `<div class="stack">${info}${lists}</div>`});
SCH.officeDetails=[{k:'name',l:'اسم المكتب',req:1,full:1},{k:'phone',l:'الهاتف',type:'tel'},{k:'address',l:'العنوان',full:1}];
ACT.editOfficeDetails=d=>{if(notAdmin())return;openDrawer('تعديل بيانات المكتب','saveOfficeDetails',SCH.officeDetails,ROWS.get(d.id))};
FORM.saveOfficeDetails=async(v,d,f)=>{
 if(notAdmin())return;
 busy(f,true);
 try{
  const o=await api('PATCH','/api/office',{body:pick(clean(v),['name','phone','address'])});
  ME.office_name=o.name;closeOverlay();toast('تم حفظ بيانات المكتب');refreshShell();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
/* ===== audit log ===== */
const AUDIT_LIMIT=50;
const AUDIT_GO={cases:'case-',execs:'exec-',ofiles:'office-',clients:'client-'};  // records that have a page
const auditTables=()=>[['','كل السجلات'],...(META.audit_tables||[]).map(t=>[t.value,t.label]).sort((a,b)=>a[1].localeCompare(b[1],'ar'))];
const auditSelect=(key,options)=>`<select data-change="auditFilter" data-key="${key}">${options.map(([v,l])=>`<option value="${esc(v)}" ${ui.f.audit[key]===v?'selected':''}>${esc(l)}</option>`).join('')}</select>`;
const auditDate=(key,title)=>`<input type="date" value="${esc(ui.f.audit[key])}" title="${title}" data-change="auditFilter" data-key="${key}">`;
const AUDIT_RECORD_COL={h:'',f:r=>`<div class="rowact">${AUDIT_GO[r.table_name]&&r.action!=='delete'?`<a class="btn ghost sm" data-go="${AUDIT_GO[r.table_name]}${r.record_id}">فتح</a>`:''}<button class="btn ghost sm" title="كل عمليات هذا العنصر" data-act="auditRecord" data-id="${r.record_id}">${icon('clock',14)}</button></div>`};
const recordChip=f=>f.record?'<div class="toolbar"><span class="chip">عمليات عنصر واحد فقط<button title="إلغاء" data-act="auditClearRecord">×</button></span></div>':'';
const auditPager=(f,n)=>`<div class="row between" style="padding:12px 16px"><button class="btn sm" data-act="auditPage" data-v="-1" ${f.offset?'':'disabled'}>السابق</button><span class="small muted">${n?`<bdi class="num">${f.offset+1}–${f.offset+n}</bdi>`:''}</span><button class="btn sm" data-act="auditPage" data-v="1" ${n<AUDIT_LIMIT?'disabled':''}>التالي</button></div>`;
LIST.audit=async()=>{const f=ui.f.audit;
 const rows=await api('GET','/api/audit',{query:{user_id:f.user,action:f.action,table:f.table,record_id:f.record,from:f.from,to:f.to,limit:AUDIT_LIMIT,offset:f.offset}});
 return recordChip(f)+auditTable(rows,[AUDIT_RECORD_COL])+auditPager(f,rows.length)};
PAGES.audit=adminOnly(async()=>{const [users,list]=await Promise.all([loadUsers(),LIST.audit()]);
 // all users, not the directory: a deactivated user's old actions must stay findable
 const toolbar=auditSelect('user',[['','كل المستخدمين'],...users.map(u=>[u.id,u.name])])+
  auditSelect('action',optsBlank('AuditAction','كل العمليات'))+auditSelect('table',auditTables())+
  auditDate('from','من تاريخ')+auditDate('to','إلى تاريخ');
 return head({title:'سجل العمليات',sub:'كل ما جرى في المكتب، الأحدث أولاً: الإضافة والتعديل والحذف وتسجيل الدخول'})+
  `<section class="card"><div class="toolbar">${toolbar}</div><div id="list">${list}</div></section>`});
CHG.auditFilter=(d,el)=>{ui.f.audit[d.key]=el.value;ui.f.audit.offset=0;refreshList()};
ACT.auditRecord=d=>{Object.assign(ui.f.audit,{record:d.id,offset:0});refreshList()};
ACT.auditClearRecord=()=>{Object.assign(ui.f.audit,{record:'',offset:0});refreshList()};
ACT.auditPage=d=>{const f=ui.f.audit;f.offset=Math.max(0,f.offset+Number(d.v)*AUDIT_LIMIT);refreshList()};
/* ===== lists ===== */
const LIST_KINDS=[['expense_category','أنواع المصاريف'],['attachment_category','تصنيفات المرفقات']];  // ListKind values
const listItemRow=x=>`<div class="row"><div class="grow">${esc(x.name)}</div>${rowBtns('renameListItem','delListItem',x.id)}</div>`;
function listCard([kind,title],items){
 const rows=items.filter(x=>x.kind===kind);
 return card(title,`<div class="cb">${rows.length?`<div class="list">${rows.map(listItemRow).join('')}</div>`:empty('لا توجد عناصر بعد')}</div>`+
  inl('addListItem',[{k:'name',l:'اسم جديد',req:1,wide:1}],`data-kind="${kind}"`,'إضافة'),{pad:false});
}
PAGES.lists=adminOnly(async()=>{const items=keep(await api('GET','/api/lists'));
 return head({title:'القوائم',sub:'الخيارات التي تظهر عند تسجيل المصاريف وتصنيف المرفقات'})+`<div class="grid g2">${LIST_KINDS.map(k=>listCard(k,items)).join('')}</div>`});
FORM.addListItem=async(v,d,f)=>{
 if(notAdmin())return;
 busy(f,true);
 try{await api('POST','/api/lists',{body:{kind:d.kind,name:v.name.trim()}});dropCache('list:'+d.kind);toast('تمت الإضافة');refresh()}
 catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.renameListItem=d=>{if(notAdmin())return;const x=ROWS.get(d.id);
 openDrawer('تعديل الاسم','saveListItem',[{k:'name',l:'الاسم',req:1,full:1}],x,`data-id="${x.id}" data-kind="${x.kind}"`)};
FORM.saveListItem=async(v,d,f)=>{
 if(notAdmin())return;
 busy(f,true);
 try{await api('PATCH',`/api/lists/${d.id}`,{body:{name:v.name.trim()}});dropCache('list:'+d.kind);closeOverlay();toast('تم الحفظ');refresh()}
 catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.delListItem=d=>{if(notAdmin())return;const x=ROWS.get(d.id);
 confirmDlg(`حذف «${x.name}» من القائمة؟ لن يظهر في الخيارات بعد الآن.`,async()=>{
  try{await api('DELETE',`/api/lists/${x.id}`);dropCache('list:'+x.kind);toast('تم الحذف');refresh()}catch(e){fail(e)}})};
