'use strict';
/* ===== admin pages: users, office settings, audit log, lists (admins only) ===== */
Object.assign(ERR_DETAIL,{'Email already in use':'البريد الإلكتروني مستخدم من قبل. اكتب بريداً آخر.',
 'You cannot change your own role':'لا يمكنك تغيير دورك بنفسك','You cannot deactivate yourself':'لا يمكنك إيقاف حسابك بنفسك',
 'User not found':'المستخدم غير موجود','This name is already in the list':'الاسم موجود في القائمة من قبل. اكتب اسماً آخر.',
 'List item not found':'العنصر غير موجود في القائمة','Unknown table':'نوع السجل غير معروف',
 'to cannot be before from':'تاريخ النهاية قبل تاريخ البداية'});
Object.assign(ui.f,{users:{q:''},audit:{user:'',action:'',table:'',record:'',from:'',to:'',offset:0}});
/* a lawyer or secretary sees this instead of an admin page; no API call is made */
const forbiddenPage=()=>head({title:'غير مسموح'})+card('',empty('هذه الصفحة لمدير المكتب فقط.'));
const adminOnly=page=>id=>isAdmin()?page(id):forbiddenPage();
const notAdmin=()=>{if(isAdmin())return false;toast(ERR_DETAIL['Admin only'],'error');return true};
const loadUsers=()=>cached('users',()=>allRows('/api/users'));
/* ===== users ===== */
const isLocked=u=>!!u.locked_until&&new Date(u.locked_until)>new Date();
const userState=u=>(u.is_active?'فعّال':badge('موقوف'))+
 (u.must_change_password?' '+badge('بانتظار تغيير كلمة المرور','warn'):'')+(isLocked(u)?' '+badge('مقفل مؤقتاً','bad'):'');
const userBtn=(act,id,label)=>`<button class="btn ghost sm" data-act="${act}" data-id="${esc(id)}">${label}</button>`;
/* resetting your own password would end your own login: use "تغيير كلمة المرور" in the user menu instead */
const userButtons=u=>(u.id===ME.id?'':userBtn('resetUserPassword',u.id,'كلمة مرور مؤقتة'))+
 (!u.is_active?userBtn('activateUser',u.id,'تفعيل'):(isLocked(u)?userBtn('activateUser',u.id,'فك القفل'):'')+userBtn('deactivateUser',u.id,'إيقاف'));
const USER_COLS=[
 {h:'المستخدم',f:u=>`<div class="cell-title">${esc(u.name)}${u.id===ME.id?' (أنت)':''}</div><div class="muted"><bdi>${esc(u.email)}</bdi></div>`},
 {h:'الدور',f:u=>esc(lbl('UserRole',u.role))},
 {h:'الهاتف',f:u=>bdi(u.phone),cls:'hide-m'},
 {h:'رقم الترخيص',f:u=>bdi(u.license_no),cls:'hide-m'},
 {h:'الحالة',f:userState},
 {h:'آخر دخول',f:u=>dtTime(u.last_login_at),cls:'hide-m'},
 {h:'',f:u=>rowBtns('editUser','',u.id,userButtons(u))}];
LIST.users=async()=>{const rows=await pageRows('users','/api/users',{q:ui.f.users.q});
 return table(USER_COLS,rows,{emptyText:emptyList('لا يوجد مستخدمون مطابقون','users')})+moreRows('users',rows)};
PAGES.users=adminOnly(async()=>{const list=await LIST.users();
 return head({title:'المستخدمون',actions:`<button class="btn primary" data-act="newUser">${icon('plus',16)} مستخدم جديد</button>`})+
 `<section class="card"><div class="toolbar"><input type="search" placeholder="ابحث بالاسم أو البريد الإلكتروني" value="${esc(ui.f.users.q)}" data-input="filter" data-p="users" data-key="q"></div><div id="list">${list}</div></section>`});
const USER_EDIT_FIELDS=[{k:'name',l:'الاسم',req:1,full:1},{k:'phone',l:'الهاتف',type:'tel'},
 {k:'role',l:'الدور',type:'select',opts:()=>opts('UserRole'),req:1},{k:'license_no',l:'رقم ترخيص المحاماة'}];
SCH.userNew=[USER_EDIT_FIELDS[0],{k:'email',l:'البريد الإلكتروني',type:'email',req:1,ac:'off'},...USER_EDIT_FIELDS.slice(1),
 {k:'temporary_password',ac:'off',l:'كلمة مرور مؤقتة (10 أحرف على الأقل)',req:1,full:1}];
SCH.userEdit=USER_EDIT_FIELDS;
ACT.newUser=()=>{if(notAdmin())return;openDrawer('مستخدم جديد','saveUser',SCH.userNew,{role:'lawyer'},'',{btn:'إضافة المستخدم'})};
ACT.editUser=d=>{if(notAdmin())return;openDrawer('تعديل المستخدم','saveUser',SCH.userEdit,ROWS.get(d.id),`data-id="${esc(d.id)}"`)};
FORM.saveUser=async(v,d,f)=>{
 if(notAdmin())return;
 if(!d.id&&v.temporary_password.length<PASSWORD_MIN)return rejectField(f,'temporary_password',`كلمة المرور المؤقتة ${PASSWORD_MIN} أحرف على الأقل`);
 busy(f,true);
 try{
  const schema=d.id?SCH.userEdit:SCH.userNew;
  const u=await api(d.id?'PATCH':'POST',d.id?`/api/users/${d.id}`:'/api/users',{body:pick(clean(v),schema.map(x=>x.k))});
  dropCache('users','directory');closeOverlay();say('تم حفظ المستخدم');
  if(u.id===ME.id){ME.name=u.name;refreshShell()}
  else if(!d.id)go('users');  // the "new" menu works from any page
  else refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.resetUserPassword=d=>{if(notAdmin())return;
 openDrawer('كلمة مرور مؤقتة: '+ROWS.get(d.id).name,'saveUserPassword',[{k:'temporary_password',ac:'off',l:'كلمة المرور المؤقتة الجديدة (10 أحرف على الأقل)',req:1,full:1}],{},`data-id="${esc(d.id)}"`,{btn:'تعيين كلمة المرور'})};
FORM.saveUserPassword=async(v,d,f)=>{
 if(notAdmin())return;
 if(v.temporary_password.length<PASSWORD_MIN)return rejectField(f,'temporary_password',`كلمة المرور المؤقتة ${PASSWORD_MIN} أحرف على الأقل`);
 busy(f,true);
 try{
  await api('POST',`/api/users/${d.id}/reset-password`,{body:{temporary_password:v.temporary_password}});
  closeOverlay();toast('تم تعيين كلمة مرور مؤقتة، وسيُطلب تغييرها عند الدخول','success');dropCache('users');refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.deactivateUser=d=>{if(notAdmin())return;
 confirmDlg(`لن يتمكن ${ROWS.get(d.id).name} من الدخول، وتُنهى جلساته المفتوحة.`,async()=>{
  try{await api('POST',`/api/users/${d.id}/deactivate`);dropCache('users','directory');say('تم إيقاف الحساب');refresh()}catch(e){fail(e)}},
  {title:'إيقاف الحساب؟',btn:'إيقاف الحساب'})};
/* also unlocks an account that was locked after too many wrong passwords */
ACT.activateUser=async d=>{if(notAdmin())return;
 try{await api('POST',`/api/users/${d.id}/activate`);dropCache('users','directory');say('تم تفعيل الحساب');refresh()}catch(e){fail(e)}};
/* ===== office settings ===== */
PAGES.settings=adminOnly(async()=>{const o=keep(await api('GET','/api/office'));
 const info=card('بيانات المكتب',dl([['اسم المكتب',esc(o.name)],['الهاتف',o.phone?bdi(o.phone):''],['العنوان',esc(o.address||'')],
  ['الحالة',state(lbl('OfficeStatus',o.status),['active','trial'].includes(o.status)?'':'warn')],...(o.ends_on?[['آخر يوم',dt(o.ends_on)]]:[]),['تاريخ الإنشاء',dt(localDate(o.created_at))]]));
 return head({title:'إعدادات المكتب',actions:`<button class="btn" data-act="editOfficeDetails" data-id="${esc(o.id)}">${icon('edit',16)} تعديل</button>`})+
  info});
SCH.officeDetails=[{k:'name',l:'اسم المكتب',req:1,full:1},{k:'phone',l:'الهاتف',type:'tel'},{k:'address',l:'العنوان',full:1}];
ACT.editOfficeDetails=d=>{if(notAdmin())return;openDrawer('تعديل بيانات المكتب','saveOfficeDetails',SCH.officeDetails,ROWS.get(d.id))};
FORM.saveOfficeDetails=async(v,d,f)=>{
 if(notAdmin())return;
 busy(f,true);
 try{
  const o=await api('PATCH','/api/office',{body:pick(clean(v),['name','phone','address'])});
  ME.office_name=o.name;closeOverlay();say('تم حفظ بيانات المكتب');refreshShell();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
/* ===== audit log ===== */
const AUDIT_LIMIT=50;
const AUDIT_GO={cases:'case-',execs:'exec-',ofiles:'office-',clients:'client-'};  // records that have a page
const auditTables=()=>[['','كل السجلات'],...(META.audit_tables||[]).map(t=>[t.value,t.label]).sort((a,b)=>a[1].localeCompare(b[1],'ar'))];
const AUDIT_NAMES={user:'المستخدم',action:'العملية',table:'السجل'};
const auditSelect=(key,options)=>`<select aria-label="${AUDIT_NAMES[key]}" data-change="auditFilter" data-key="${key}">${options.map(([v,l])=>`<option value="${esc(v)}" ${ui.f.audit[key]===v?'selected':''}>${esc(l)}</option>`).join('')}</select>`;
const auditDate=(key,label)=>`<label class="muted">${label} <input type="date" value="${esc(ui.f.audit[key])}" data-change="auditFilter" data-key="${key}"></label>`;
const AUDIT_RECORD_COL={h:'',f:r=>`<div class="rowact">${AUDIT_GO[r.table_name]&&r.action!=='delete'?`<a class="btn ghost sm" data-go="${AUDIT_GO[r.table_name]}${esc(r.record_id)}">فتح</a>`:''}<button class="btn ghost sm" title="كل عمليات هذا العنصر" data-act="auditRecord" data-id="${esc(r.record_id)}">${icon('clock',14)}</button></div>`};
const recordChip=f=>f.record?'<div class="toolbar"><span>عمليات عنصر واحد فقط</span><button class="btn sm" data-act="auditClearRecord">عرض كل العمليات</button></div>':'';
const auditPager=(f,n)=>`<div class="toolbar between"><button class="btn sm" data-act="auditPage" data-v="-1" ${f.offset?'':'disabled'}>السابق</button><span class="muted">${n?`العمليات ${f.offset+1} إلى ${f.offset+n}`:''}</span><button class="btn sm" data-act="auditPage" data-v="1" ${n<AUDIT_LIMIT?'disabled':''}>التالي</button></div>`;
LIST.audit=async()=>{const f=ui.f.audit;
 const rows=await api('GET','/api/audit',{query:{user_id:f.user,action:f.action,table:f.table,record_id:f.record,from:f.from,to:f.to,limit:AUDIT_LIMIT,offset:f.offset}});
 return recordChip(f)+auditTable(rows,[AUDIT_RECORD_COL],emptyList('لا توجد عمليات مسجلة','audit'))+auditPager(f,rows.length)};
PAGES.audit=adminOnly(async()=>{const [users]=await Promise.all([loadUsers(),loadClients()]);
 const list=await LIST.audit();
 // all users, not the directory: a deactivated user's old actions must stay findable
 const toolbar=auditSelect('user',[['','كل المستخدمين'],...users.map(u=>[u.id,u.name])])+
  auditSelect('action',optsBlank('AuditAction','كل العمليات'))+auditSelect('table',auditTables())+
  auditDate('from','من')+auditDate('to','إلى');
 return head({title:'سجل العمليات'})+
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
  inl('addListItem',[{k:'name',l:'اسم جديد',req:1,wide:1}],`data-kind="${kind}"`,'إضافة إلى القائمة'),{pad:false});
}
PAGES.lists=adminOnly(async()=>{const items=keep(await api('GET','/api/lists'));
 return head({title:'القوائم'})+`<div class="grid g2">${LIST_KINDS.map(k=>listCard(k,items)).join('')}</div>`});
FORM.addListItem=async(v,d,f)=>{
 if(notAdmin())return;
 busy(f,true);
 try{await api('POST','/api/lists',{body:{kind:d.kind,name:v.name.trim()}});dropCache('list:'+d.kind);say('تمت الإضافة');refresh()}
 catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.renameListItem=d=>{if(notAdmin())return;const x=ROWS.get(d.id);
 openDrawer('تعديل الاسم','saveListItem',[{k:'name',l:'الاسم',req:1,full:1}],x,`data-id="${esc(x.id)}" data-kind="${esc(x.kind)}"`)};
FORM.saveListItem=async(v,d,f)=>{
 if(notAdmin())return;
 busy(f,true);
 try{await api('PATCH',`/api/lists/${d.id}`,{body:{name:v.name.trim()}});dropCache('list:'+d.kind);closeOverlay();say('تم الحفظ');refresh()}
 catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.delListItem=d=>{if(notAdmin())return;const x=ROWS.get(d.id);
 confirmDlg(`حذف «${x.name}» من القائمة؟ لن يظهر في الخيارات بعد الآن.`,async()=>{
  try{await api('DELETE',`/api/lists/${x.id}`);dropCache('list:'+x.kind);say('تم الحذف');refresh()}catch(e){fail(e)}})};
/* the filters as they are before the user touches them (every page has added its own by now) */
const FILTER_DEFAULTS=JSON.parse(JSON.stringify(ui.f));
