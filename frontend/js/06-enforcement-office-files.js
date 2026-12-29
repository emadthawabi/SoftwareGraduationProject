'use strict';
/* ===== enforcement files and office files ===== */
Object.assign(ERR_DETAIL,{'Enforcement file not found':'الملف التنفيذي غير موجود','Debtor not found':'المدين غير موجود',
 'Payment not found':'الدفعة غير موجودة','Handover not found':'سجل التسليم غير موجود',
 'original_case_id must be a case of this office':'القضية الأصلية المختارة غير موجودة في المكتب',
 'client_id is required: the file has no principal client':'اختر الموكل المستلِم؛ لا يوجد موكل رئيسي لهذا الملف',
 'Office file not found':'ملف المكتب غير موجود','Office files are only open or closed':'ملف المكتب إما جارٍ أو مغلق فقط',
 'company details are only for company files':'بيانات الشركة خاصة بملفات الشركات',
 'land details are only for land files':'بيانات الأرض خاصة بملفات الأراضي',
 'The kind of an office file cannot be changed':'لا يمكن تغيير نوع ملف المكتب بعد إنشائه',
 'Matter not found':'الملف غير موجود','Task not found':'المهمة غير موجودة','Procedure not found':'الإجراء غير موجود',
 'Required item not found':'البند المطلوب غير موجود'});
ERR_PATTERNS.push(
 [/^Collected would fall below the ([\d.]+) already handed over; fix the handovers first$/,m=>`لا يمكن أن يقل المقبوض عن ${money(m[1])} سُلّمت للموكل؛ عدّل سجلات التسليم أولاً`],
 [/^Handed over cannot exceed collected \(([\d.]+)\)$/,m=>`لا يمكن أن يتجاوز المسلَّم للموكل المبلغ المقبوض (${money(m[1])})`]);
/* ----- sub-items (the generic ITEM handlers are in 04) ----- */
let execFileClients=[];  // clients linked to the open enforcement file, for the handover drawers
const HANDOVER_FIELDS=[
 {k:'client_id',l:'الموكل المستلِم',type:'select',opts:()=>execFileClients.map(c=>[c.client_id,c.client_name]),req:1},
 {k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'handed_on',l:'تاريخ التسليم',type:'date',req:1},
 {k:'method',l:'طريقة التسليم',type:'select',opts:()=>optsBlank('PaymentMethod')},
 {k:'handled_by_id',l:'الموظف المسؤول',type:'select',opts:()=>userOpts()},
 {k:'notes',l:'ملاحظات',type:'textarea',full:1}];
Object.assign(ITEM,{
 payments:{add:id=>`/api/execs/${id}/payments`,one:i=>`/api/exec-payments/${i}`,title:'تعديل الدفعة',
  sch:()=>[{k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'paid_on',l:'تاريخ القبض',type:'date',req:1},{k:'notes',l:'البيان',full:1}]},
 handovers:{add:id=>`/api/execs/${id}/disbursements`,one:i=>`/api/exec-disbursements/${i}`,title:'تعديل التسليم',
  load:()=>loadDirectory(),sch:()=>HANDOVER_FIELDS},
 debtors:{add:id=>`/api/execs/${id}/debtors`,one:i=>`/api/debtors/${i}`,title:'تعديل المدين',
  sch:()=>[{k:'name',l:'اسم المدين',req:1,full:1},{k:'address',l:'العنوان',full:1},{k:'notes',l:'ملاحظات',type:'textarea',full:1}]},
});
/* ----- shared by both file types ----- */
/* one receipt / completed-work file per row: its chip, or an upload button that links the new file */
function attachCell(matterId,atts,attId,patch,field,label,accept='image/*,application/pdf'){
 const a=attId&&atts.find(x=>x.id===attId);
 if(a)return fileChip(a,'delAtt');
 if(attId)return attLink(attId);
 return `<label class="btn sm filebtn">${icon('upload',14)} ${label}<input type="file" ${accept?`accept="${accept}"`:''} data-change="linkFile" data-matter="${esc(matterId)}" data-patch="${esc(patch)}" data-field="${field}"></label>`}
CHG.linkFile=async(d,el)=>{const file=el.files[0];if(!file)return;
 try{const a=await upload(`/api/matters/${d.matter}/attachments`,file);
  await api('PATCH',d.patch,{body:{[d.field]:a.id}});say('تم رفع الملف');refresh()}
 catch(e){fail(e)}
 finally{el.value=''}};
/* the "next request" (exec) / "next action" (office) is the earliest pending task of that kind */
FORM.saveNextTask=async(v,d,f)=>{const text=(v.text||'').trim();
 if(!text&&!d.task)return rejectField(f,'text','اكتب النص أولاً');
 if(!text)return confirmNextRemoval(d,f);  // an empty box deletes the task: ask first
 busy(f,true);
 try{
  if(d.task)await api('PATCH',`/api/tasks/${d.task}`,{body:{text,due_on:v.due_on||null}});
  else await api('POST',`/api/matters/${d.id}/tasks`,{body:{text,kind:d.kind,due_on:v.due_on||null,assignee_id:d.lawyer||null}});
  say('تم الحفظ');refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
function confirmNextRemoval(d,f){
 const what=d.kind==='request'?'الطلب القادم':'الإجراء القادم',old=f?.querySelector('[name=text]')?.defaultValue;
 confirmDlg(`سيُحذف ${old?`«${old}»`:what} من مهام الملف.`,async()=>{
  try{await api('DELETE',`/api/tasks/${d.task}`);say('تمت الإزالة');refresh()}catch(e){fail(e)}},
  {title:`إزالة ${what}؟`,btn:'إزالة'});
}
ACT.nextTaskDone=async d=>{
 try{await api('POST',`/api/tasks/${d.task}/done-as-procedure`);toast('سُجّل كإجراء بتاريخ اليوم','success');refresh()}catch(e){fail(e)}};
/* procedures tab of both file types */
const fileProcCard=(title,matterId,procs,extra=[])=>card(title,`<div class="cb">${procList(procs)}</div>${inl('itemAdd',[{k:'text',l:'الإجراء',req:1,wide:1},{k:'done_on',l:'التاريخ',type:'date',def:today(),req:1},...extra],itemAttrs('procedures',matterId),'إضافة إجراء')}`,{pad:false});
/* papers or evidence still to be handed in (cases and office files) */
const requiredCard=(title,matterId,reqs,label,btn)=>card(title,`<div class="cb">${reqList(reqs)}</div>${inl('itemAdd',[{k:'text',l:label,req:1,wide:1},{k:'due_on',l:'آخر موعد',type:'date'}],itemAttrs('required',matterId),btn)}`,{pad:false});
/* the next request (exec) or next action (office): what is pending, and a form to change it */
function nextTaskCard({title,label,dateLabel,ph,id,kind,task,lawyer,save,done}){
 const current=task?`<div class="bold">${esc(task.text)}</div><div>${dateLabel}: ${dueTag(task.due_on)}</div>`:'<div class="muted">لا يوجد</div>';
 return card(title,`<div class="cb">${current}</div><form class="inline-form" data-form="saveNextTask" data-id="${esc(id)}" data-kind="${kind}" data-task="${esc(task?.id)}" data-lawyer="${esc(lawyer?.id)}">
 ${fld({k:'text',l:label,ph,wide:1},{text:task?.text})}${fld({k:'due_on',l:dateLabel,type:'date'},{due_on:task?.due_on})}
 <button class="btn">${save}</button>${task?`<button type="button" class="btn" data-act="nextTaskDone" data-task="${esc(task.id)}">${icon('check',16)} ${done}</button>`:''}</form>`,{pad:false});
}
const debtorNames=x=>x.debtors.map(p=>p.name).join('، ');

/* ===== enforcement list ===== */
const EXEC_COLS=[
 {h:'الملف',f:x=>`<div class="cell-title">${esc(x.exec_no||x.title)}</div><div class="muted">${versus(x.principal_client?.name,debtorNames(x))}</div>`},
 {h:'القيمة',cls:'n',f:x=>moneyOr(x.value)},{h:'المقبوض',cls:'n',f:x=>money(x.collected)},
 {h:'غير مسلَّم للموكل',cls:'n',f:x=>num(x.not_handed_over)>0?badge(money(x.not_handed_over),'warn'):money(0)},
 {h:'الطلب القادم',f:x=>x.next_request?`<div>${esc(x.next_request.text)}</div><div>${dueTag(x.next_request.due_on)}</div>`:dash,cls:'hide-m'},
 {h:'الحالة',f:x=>statusBadge(x.status)+' '+archivedBadge(x)}];
LIST.exec=async()=>{const f=ui.f.exec,special=f.status==='handover'||f.status==='archived';
 const rows=await pageRows('exec','/api/execs',{q:f.q,status:special?'':f.status,archived:f.status==='archived'?'true':'',
  pending_handover:f.status==='handover'?'true':''});
 return table(EXEC_COLS,rows,{go:x=>'exec-'+x.id,emptyText:emptyList('لا توجد ملفات تنفيذية','exec')})+moreRows('exec',rows)};
async function execListPage(){
 const [s,list]=await Promise.all([api('GET','/api/execs/summary'),LIST.exec()]);
 const stats=strip([{l:'قيمة الدعاوى',v:money(s.value_total)},{l:'المقبوض',v:money(s.collected)},{l:'المسلَّم للموكلين',v:money(s.handed_over)},{l:'مقبوض ولم يُسلَّم',v:money(s.not_handed_over),cls:num(s.not_handed_over)?'warn':''}],true);
 const filters=seg('execFilter',[['','الكل'],...opts('MatterStatus'),['handover','مقبوض لم يُسلَّم'],['archived','المؤرشفة']],ui.f.exec.status);
 return head({title:'القضايا التنفيذية',
  actions:`<button class="btn primary" data-act="newExec">${icon('plus',16)} ملف تنفيذي جديد</button>`})+stats+
 `<section class="card"><div class="toolbar">${filters}<input type="search" placeholder="ابحث برقم الملف أو المدين أو الموكل أو الدائرة" value="${esc(ui.f.exec.q)}" data-input="filter" data-p="exec" data-key="q"></div><div id="list">${list}</div></section>`}
ACT.execFilter=(d,btn)=>{press(btn);ui.f.exec.status=d.v;refresh()};
/* ===== new / edit / archive / delete enforcement file ===== */
SCH.execNew=[{k:'exec_no',l:'رقم الملف التنفيذي',req:1},{k:'internal_no',l:'رقم الملف في المكتب',req:1,ph:'مثال: ت-2026/004'},
 {k:'client_id',l:'الموكل (الدائن)',type:'select',opts:()=>clientOpts('اختر'),req:1},{k:'debtor_name',l:'المدين'},
 {k:'original_case_no',l:'رقم الدعوى الأصلية'},{k:'original_case_id',l:'القضية المرتبطة (إن وُجدت)',type:'select',opts:()=>caseOpts('بدون قضية'),full:1},
 {k:'department',l:'دائرة التنفيذ'},{k:'value',l:'قيمة الدعوى (₪)',type:'number',req:1},
 {k:'lawyer_id',l:'المحامي المسؤول',type:'select',opts:()=>userOpts()},{k:'status',l:'الحالة',type:'select',opts:()=>opts('MatterStatus')},
 {k:'opened_on',l:'تاريخ فتح الملف',type:'date'},{k:'agreed_fee',l:'الأتعاب المتفق عليها (₪)',type:'number'},
 {k:'bond',l:'سند التنفيذ',full:1},{k:'title',l:'عنوان الملف (اختياري)',full:1,ph:'يُكتب تلقائياً: الموكل ضد المدين'},
 {k:'notes',l:'ملاحظات',type:'textarea',full:1}];
SCH.execEdit=[{k:'title',l:'عنوان الملف',req:1,full:1},{k:'exec_no',l:'رقم الملف التنفيذي',req:1},{k:'internal_no',l:'رقم الملف في المكتب',req:1},
 {k:'original_case_no',l:'رقم الدعوى الأصلية'},{k:'original_case_id',l:'القضية المرتبطة (إن وُجدت)',type:'select',opts:()=>caseOpts('بدون قضية'),full:1},
 {k:'department',l:'دائرة التنفيذ'},{k:'value',l:'قيمة الدعوى (₪)',type:'number'},{k:'status',l:'الحالة',type:'select',opts:()=>opts('MatterStatus')},
 {k:'opened_on',l:'تاريخ فتح الملف',type:'date'},{k:'closed_on',l:'تاريخ الإغلاق',type:'date'},{k:'close_reason',l:'سبب الإغلاق',full:1},
 {k:'agreed_fee',l:'الأتعاب المتفق عليها (₪)',type:'number'},{k:'bond',l:'سند التنفيذ',full:1},{k:'notes',l:'ملاحظات',type:'textarea',full:1}];
const EXEC_CREATE_KEYS=['title','internal_no','status','opened_on','agreed_fee','notes','exec_no','original_case_no','department','bond','original_case_id','value','client_id','lawyer_id','debtor_name'];
ACT.newExec=async()=>{
 try{await Promise.all([loadClients(),loadDirectory(),loadCaseOpts()])}catch(e){return fail(e)}
 openDrawer('ملف تنفيذي جديد','saveExec',SCH.execNew,{status:'open',department:'دائرة تنفيذ نابلس',lawyer_id:ME.id,opened_on:today()},'',{btn:'إضافة الملف'})};
ACT.editExec=async d=>{
 try{await loadCaseOpts()}catch(e){return fail(e)}
 openDrawer('تعديل الملف التنفيذي','saveExec',SCH.execEdit,ROWS.get(d.id),`data-id="${esc(d.id)}"`)};
FORM.saveExec=async(v,d,f)=>{busy(f,true);
 try{
  const b=clean(v);
  if(d.id){
   await api('PATCH',`/api/execs/${d.id}`,{body:pick(b,SCH.execEdit.map(x=>x.k))});
   say('تم حفظ التعديلات');closeOverlay();refresh();
  }else{
   const x=await api('POST','/api/execs',{body:pick(b,EXEC_CREATE_KEYS)});
   say('تمت إضافة الملف التنفيذي');closeOverlay();go('exec-'+x.id);
  }
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.archiveExec=d=>confirmDlg('يبقى الملف قابلاً للقراءة ولا يظهر في القوائم.',async()=>{
 try{await api('POST',`/api/execs/${d.id}/archive`);say('تمت أرشفة الملف');refresh()}catch(e){fail(e)}},
 {title:'أرشفة الملف؟',btn:'أرشفة الملف',cls:'primary'});
ACT.delExec=d=>confirmDlg(`حذف الملف التنفيذي «${ROWS.get(d.id)?.exec_no||ROWS.get(d.id)?.title||''}» بكل دفعاته وتسليماته؟`,async()=>{
 try{await api('DELETE',`/api/execs/${d.id}`);say('تم حذف الملف التنفيذي');go('exec')}catch(e){fail(e)}});
/* ===== enforcement detail ===== */
async function loadExec(id){
 const k=`/api/execs/${id}`,m=`/api/matters/${id}`;
 const [e,procs,pays,disb,debtors,mcl,atts]=await Promise.all([api('GET',k),api('GET',m+'/procedures'),api('GET',k+'/payments'),
  api('GET',k+'/disbursements'),api('GET',k+'/debtors'),api('GET',m+'/clients'),api('GET',m+'/attachments'),loadDirectory(),loadCaseOpts()]);
 return {e,procs,pays,disb,debtors,mcl,atts};
}
/* the extra data only one tab needs */
const EXEC_EXTRA={
 parties:async d=>{const [mlw]=await Promise.all([api('GET',`/api/matters/${d.e.id}/lawyers`),loadClients()]);return {mlw}},
 history:async d=>{const [hist]=await Promise.all([api('GET',`/api/matters/${d.e.id}/history`,{query:{limit:100}}),loadClients()]);return {hist}},
};
function execHead(d){
 const e=d.e,name=e.exec_no||e.title,btn=(act,cls,label)=>`<button class="btn ${cls}" data-act="${act}" data-id="${esc(e.id)}">${label}</button>`;
 return head({parent:['القضايا التنفيذية','exec'],title:esc(name),
  sub:[statusBadge(e.status),archivedBadge(e),versus(e.principal_client?.name,debtorNames(e))],
  actions:btn('editExec','',icon('edit',16)+' تعديل')+(e.archived_at?'':btn('archiveExec','','أرشفة'))+btn('delExec','danger',icon('trash',16)+' حذف')});
}
const execStrip=e=>strip([{l:'قيمة الدعوى',v:moneyOr(e.value)},{l:'المقبوض',v:money(e.collected)},{l:'المسلَّم للموكل',v:money(e.handed_over)},
 {l:'مقبوض ولم يُسلَّم',v:money(e.not_handed_over),cls:num(e.not_handed_over)?'warn':''},{l:'المتبقي على المدين',v:moneyOr(e.remaining)}]);
const execNextCard=e=>nextTaskCard({title:'الطلب الذي يجب تقديمه',label:'الطلب القادم',dateLabel:'آخر موعد',ph:'مثال: طلب حجز على الأموال',id:e.id,kind:'request',
 task:e.next_request,lawyer:e.principal_lawyer,save:'حفظ الطلب',done:'تم تقديمه'});
function execInfo(e){
 const pc=e.principal_client,caseNo=e.original_case_no?bdi(e.original_case_no):'';
 let original=caseNo;
 if(e.original_case_id){
  const title=(CACHE.cases||[]).find(c=>c.id===e.original_case_id)?.title||'القضية الأصلية';
  original=`<a data-go="case-${esc(e.original_case_id)}">${esc(title)}</a>${caseNo?'، '+caseNo:''}`;
 }
 const lp=e.last_procedure;
 return card('بيانات الملف',dl([['الموكل (الدائن)',pc?`<a data-go="client-${esc(pc.id)}">${esc(pc.name)}</a>`:''],['المدين',esc(debtorNames(e))],['دائرة التنفيذ',esc(e.department||'')],
  ['الدعوى الأصلية',original],['رقم الملف في المكتب',bdi(e.internal_no)],['المحامي المسؤول',esc(e.principal_lawyer?.name||'')],
  ['آخر إجراء',lp?`${esc(lp.text)} <span class="muted">${dt(lp.done_on)}</span>`:'',1],['سند التنفيذ',esc(e.bond||''),1],['ملاحظات',esc(e.notes||''),1]]));
}
const execTop=d=>execStrip(d.e)+`<div class="grid g23 gap-below"><div class="stack">${execInfo(d.e)}</div><div class="stack">${execNextCard(d.e)}</div></div>`;
const execTabs=(d,tab)=>tabsBar('exec',[['procedures','الإجراءات',d.procs.length],['payments','الدفعات وسندات القبض',d.pays.length],['handovers','التسليم للموكل',d.disb.length],['parties','المدينون والأطراف',d.debtors.length],['files','المرفقات',d.atts.length],['history','السجل']],tab);
const PAY_COLS=d=>[{h:'تاريخ القبض',f:x=>dt(x.paid_on)},
 {h:'المبلغ',cls:'n',f:x=>money(x.amount)},{h:'البيان',f:x=>x.notes?esc(x.notes):dash},
 {h:'سند القبض',f:x=>attachCell(d.e.id,d.atts,x.receipt_attachment_id,`/api/exec-payments/${x.id}`,'receipt_attachment_id','رفع سند القبض')},
 {h:'',f:x=>itemBtns('payments',x.id)}];
function execPaymentsTab(d){
 const id=d.e.id;
 const add=inl('itemAdd',[{k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'paid_on',l:'تاريخ القبض',type:'date',def:today()},{k:'notes',l:'البيان',ph:'مثال: الدفعة الثالثة',wide:1},{k:'file',l:'سند القبض (اختياري)',type:'file',accept:'image/*,application/pdf'}],
  `${itemAttrs('payments',id)} data-matter="${esc(id)}" data-file-field="receipt_attachment_id"`,'تسجيل دفعة');
 return card('الدفعات المقبوضة في الملف',table(PAY_COLS(d),d.pays,{emptyText:'لا توجد دفعات مسجلة'})+add,{pad:false});
}
const HANDOVER_COLS=d=>[{h:'التاريخ',f:x=>dt(x.handed_on)},{h:'الموكل',f:x=>esc(x.client_name||'—')},
 {h:'المبلغ',cls:'n',f:x=>money(x.amount)},{h:'الطريقة',f:x=>x.method?esc(lbl('PaymentMethod',x.method)):dash},
 {h:'المسؤول',f:x=>esc(x.handled_by_name||'—'),cls:'hide-m'},
 {h:'السند',f:x=>attachCell(d.e.id,d.atts,x.receipt_attachment_id,`/api/exec-disbursements/${x.id}`,'receipt_attachment_id','رفع سند التسليم')},
 {h:'ملاحظات',f:x=>esc(x.notes||''),cls:'hide-m'},{h:'',f:x=>itemBtns('handovers',x.id)}];
function execHandoversTab(d){
 const e=d.e;
 return card('تسليم المبالغ للموكل',table(HANDOVER_COLS(d),d.disb,{emptyText:'لم يُسلَّم للموكل أي مبلغ بعد'}),
   {pad:false,actions:`<button class="btn sm" data-act="newHandover" data-id="${esc(e.id)}">${icon('plus',14)} تسليم مبلغ</button>`})+
  '<p class="note">لا يمكن أن يتجاوز مجموع المسلَّم المبلغ المقبوض.</p>';
}
ACT.newHandover=d=>{const e=ROWS.get(d.id);
 if(!execFileClients.length)return toast('اربط موكلاً بالملف أولاً (تبويب المدينون والأطراف)','error');
 openDrawer('تسليم مبلغ للموكل','itemAdd',[...HANDOVER_FIELDS,{k:'file',l:'سند التسليم (اختياري)',type:'file',accept:'image/*,application/pdf',full:1}],
  {client_id:e.principal_client?.id||execFileClients[0].client_id,amount:num(e.not_handed_over)>0?e.not_handed_over:'',handed_on:today(),method:'cash',handled_by_id:ME.id},
  `${itemAttrs('handovers',d.id)} data-matter="${esc(d.id)}" data-file-field="receipt_attachment_id"`,{btn:'تسجيل التسليم'})};
const debtorRow=x=>`<div class="row"><div class="grow"><div class="bold">${esc(x.name)}</div><div class="muted">${esc([x.address,x.notes].filter(Boolean).join('، ')||'بلا عنوان')}</div></div>${itemBtns('debtors',x.id)}</div>`;
function execPartiesTab(d){
 const id=d.e.id;
 const debtors=linkCard('المدينون',d.debtors.map(debtorRow),'لا يوجد مدينون',inl('itemAdd',[{k:'name',l:'اسم المدين',req:1,wide:1},{k:'address',l:'العنوان'}],itemAttrs('debtors',id),'إضافة مدين'));
 return `<div class="grid g3">${debtors}${peopleCards(id,d.mcl,d.mlw)}</div>`;
}
const EXEC_BODY={
 procedures:d=>fileProcCard('إجراءات التنفيذ',d.e.id,d.procs),
 payments:execPaymentsTab,handovers:execHandoversTab,parties:execPartiesTab,
 files:d=>filesCard('مرفقات الملف التنفيذي',`/api/matters/${d.e.id}/attachments`,d.atts,'لا توجد مرفقات. أرفق سند التنفيذ والإخطارات وسندات القبض.'),
 history:d=>historyCard(d.hist)};
async function execPage(id){
 let d;
 try{d=await loadExec(id)}catch(e){if(isMissing(e))return notFound('الملف التنفيذي غير موجود','exec','العودة للقضايا التنفيذية');throw e}
 const tab=EXEC_BODY[ui.tab.exec]?ui.tab.exec:'procedures';
 Object.assign(d,await EXEC_EXTRA[tab]?.(d));
 keep(d.e,d.procs,d.pays,d.disb,d.debtors,d.mcl,d.atts);
 execFileClients=d.mcl;
 return execHead(d)+execTop(d)+execTabs(d,tab)+EXEC_BODY[tab](d);
}
PAGES.exec=id=>id?execPage(id):execListPage();

/* ===== office files list ===== */
function officeNext(x){
 if(x.next_action)return `<div>${esc(x.next_action.text)}</div><div>${dueTag(x.next_action.due_on)}</div>`;
 if(!x.tasks_total)return dash;
 return `<div>المهام المنجزة ${x.tasks_done} من ${x.tasks_total}</div>${x.overdue_tasks?badge('مهام متأخرة','bad'):''}`;
}
const OFFICE_COLS=[
 {h:'الملف',f:x=>`<div class="cell-title">${esc(x.title)}</div><div class="muted">${esc(x.principal_client?.name||'—')}، ${bdi(x.internal_no)}</div>`},
 {h:'النوع',f:x=>`${esc(lbl('OfficeFileKind',x.kind))}<div class="muted">${esc(x.classification||'')}</div>`},
 {h:'المحامي',f:x=>esc(x.principal_lawyer?.name||'—'),cls:'hide-m'},
 {h:'ما التالي',f:officeNext},
 {h:'الأتعاب',f:x=>x.agreed_fee!=null?`${money(x.agreed_fee)}<div class="muted">المدفوع ${money(x.fee_paid)}</div>`:dash,cls:'n hide-m'},
 {h:'الحالة',f:x=>statusBadge(x.status)+' '+archivedBadge(x)}];
LIST.office=async()=>{const f=ui.f.office,archived=f.status==='archived';
 const rows=await pageRows('office','/api/office-files',{q:f.q,kind:f.kind,status:archived?'':f.status,archived:archived?'true':'',lawyer_id:f.lawyer});
 return table(OFFICE_COLS,rows,{go:x=>'office-'+x.id,emptyText:emptyList('لا توجد ملفات مطابقة','office')})+moreRows('office',rows)};
/* open tasks per user; clicking one filters the list */
const workloadCard=w=>{const on=ui.f.office.lawyer===w.user_id;
 return `<button class="stat" aria-pressed="${on}" title="${on?'عرض ملفات كل المحامين':'عرض ملفات '+esc(w.name)}" data-act="ofLawyer" data-v="${esc(w.user_id)}"><div class="l">${esc(w.name)}${on?' (المعروض الآن)':''}</div><div class="v">المهام المفتوحة: ${w.open_tasks}</div><div class="s">${w.overdue_tasks?`<span class="late">متأخرة: ${w.overdue_tasks}</span>`:'لا مهام متأخرة'}</div></button>`};
async function officeListPage(){
 const [work,list]=await Promise.all([api('GET','/api/tasks/workload'),LIST.office(),loadDirectory()]);
 const f=ui.f.office,rows=work.filter(w=>w.role!=='secretary'||w.open_tasks);
 const workload=rows.length?`<div class="strip">${rows.map(workloadCard).join('')}</div>`:'';
 return head({title:'ملفات المكتب',
  actions:`<button class="btn primary" data-act="newOffice">${icon('plus',16)} ملف مكتب جديد</button>`})+workload+
 `<section class="card"><div class="toolbar">${seg('ofKind',[['','الكل'],['general','عامة'],['company','شركات'],['land','أراضٍ']],f.kind)}
 <input type="search" placeholder="ابحث بالعنوان أو الموكل أو رقم التسجيل أو القطعة" value="${esc(f.q)}" data-input="filter" data-p="office" data-key="q">
 ${filterSelect('office','status',[['open',lbl('MatterStatus','open')],['closed',lbl('MatterStatus','closed')],['','كل الحالات'],['archived','المؤرشفة']])}</div><div id="list">${list}</div></section>`}
ACT.ofKind=(d,btn)=>{press(btn);ui.f.office.kind=d.v;refresh()};
ACT.ofLawyer=d=>{ui.f.office.lawyer=ui.f.office.lawyer===d.v?'':d.v;refresh()};
/* ===== new / edit / close / archive / delete office file ===== */
const officeStatusOpts=()=>opts('MatterStatus').filter(([v])=>v!=='on_hold');  // office files are open or closed
const COMPANY_FIELDS=[{k:'company_name',l:'اسم الشركة',ph:'إن تُرك فارغاً يُستخدم عنوان الملف'},{k:'registration_no',l:'رقم التسجيل'},
 {k:'company_type',l:'نوع الشركة',ph:'مثال: ذات مسؤولية محدودة'},{k:'registered_on',l:'تاريخ التسجيل',type:'date'},
 {k:'registrar',l:'جهة التسجيل',ph:'مراقب الشركات'},{k:'legal_status',l:'الوضع القانوني',type:'select',opts:()=>optsBlank('CompanyLegalStatus')}];
const LAND_FIELDS=[{k:'parcel_no',l:'رقم القطعة'},{k:'basin_no',l:'رقم الحوض'},{k:'area_name',l:'المنطقة / القرية'},
 {k:'size',l:'المساحة (م²)',type:'number'},{k:'procedure_type',l:'نوع المعاملة',ph:'مثال: نقل ملكية، إفراز'},{k:'registry_office',l:'دائرة التسجيل'}];
const COMPANY_KEYS=COMPANY_FIELDS.map(x=>x.k),LAND_KEYS=LAND_FIELDS.map(x=>x.k);
const OFFICE_CREATE_KEYS=['title','internal_no','kind','status','opened_on','agreed_fee','notes','classification','client_id','lawyer_id'];
const OFFICE_EDIT_KEYS=['title','internal_no','status','opened_on','closed_on','close_reason','agreed_fee','notes','classification'];
function officeFields(kind,isNew){
 return [{k:'title',l:'عنوان الملف',req:1,full:1},{k:'internal_no',l:'رقم الملف في المكتب',req:1,ph:'مثال: م-2026/040'},
  ...(isNew?[{k:'kind',l:'نوع الملف',type:'select',opts:()=>opts('OfficeFileKind'),req:1,chg:'officeKind'}]:[]),
  {k:'classification',l:'نوع المعاملة / الاستشارة',ph:'مثال: تأسيس شركة، نقل ملكية، إنذار عدلي'},
  ...(isNew?[{k:'client_id',l:'الموكل',type:'select',opts:()=>clientOpts('اختر'),req:1},{k:'lawyer_id',l:'المحامي المسؤول',type:'select',opts:()=>userOpts()}]:[]),
  {k:'status',l:'الحالة',type:'select',opts:officeStatusOpts},{k:'opened_on',l:'تاريخ فتح الملف',type:'date'},
  ...(isNew?[]:[{k:'closed_on',l:'تاريخ الإغلاق',type:'date'},{k:'close_reason',l:'سبب الإغلاق',full:1}]),
  {k:'agreed_fee',l:'الأتعاب المتفق عليها (₪)',type:'number'},
  ...(kind==='company'?COMPANY_FIELDS:kind==='land'?LAND_FIELDS:[]),
  {k:'notes',l:'ملاحظات',type:'textarea',full:1}]}
function openOfficeDrawer(vals,id){const kind=vals.kind||'general';
 openDrawer(id?'تعديل الملف':'ملف مكتب جديد','saveOffice',officeFields(kind,!id),vals,id?`data-id="${esc(id)}" data-kind="${esc(kind)}"`:'',id?{}:{btn:'إضافة الملف'})}
CHG.officeKind=(d,el)=>openOfficeDrawer(Object.fromEntries(new FormData(el.form).entries()));  // shows the company / land block of the chosen kind
ACT.newOffice=async()=>{
 try{await Promise.all([loadClients(),loadDirectory()])}catch(e){return fail(e)}
 openOfficeDrawer({kind:ui.f.office.kind||'general',status:'open',opened_on:today(),lawyer_id:ME.id})};
ACT.editOffice=d=>{const o=ROWS.get(d.id);openOfficeDrawer({...o,...(o.company||{}),...(o.land||{})},d.id)};
FORM.saveOffice=async(v,d,f)=>{busy(f,true);
 try{
  const b=clean(v),kind=d.kind||b.kind||'general';
  const body=pick(b,d.id?OFFICE_EDIT_KEYS:OFFICE_CREATE_KEYS);
  if(kind==='company'){body.company=pick(b,COMPANY_KEYS);if(!body.company.company_name)delete body.company.company_name}
  if(kind==='land')body.land=pick(b,LAND_KEYS);
  if(d.id){
   await api('PATCH',`/api/office-files/${d.id}`,{body});
   say('تم حفظ التعديلات');closeOverlay();refresh();
  }else{
   const o=await api('POST','/api/office-files',{body});
   say('تمت إضافة الملف');closeOverlay();go('office-'+o.id);
  }
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.toggleOffice=async d=>{const reopen=d.status==='closed';
 try{await api('PATCH',`/api/office-files/${d.id}`,{body:reopen?{status:'open',closed_on:null}:{status:'closed',closed_on:today()}});
  say(reopen?'تمت إعادة فتح الملف':'تم إغلاق الملف');refresh()}
 catch(e){fail(e)}};
ACT.archiveOffice=d=>confirmDlg('يبقى الملف قابلاً للقراءة ولا يظهر في القوائم.',async()=>{
 try{await api('POST',`/api/office-files/${d.id}/archive`);say('تمت أرشفة الملف');refresh()}catch(e){fail(e)}},
 {title:'أرشفة الملف؟',btn:'أرشفة الملف',cls:'primary'});
ACT.delOffice=d=>confirmDlg(`حذف الملف «${ROWS.get(d.id)?.title||''}» بكل محتوياته؟`,async()=>{
 try{await api('DELETE',`/api/office-files/${d.id}`);say('تم حذف الملف');go('office')}catch(e){fail(e)}});
/* ===== office file detail ===== */
async function loadOfficeFile(id){
 const m=`/api/matters/${id}`;
 const [o,tasks,procs,reqs,atts]=await Promise.all([api('GET',`/api/office-files/${id}`),api('GET',m+'/tasks',{query:{kind:'work'}}),
  api('GET',m+'/procedures'),api('GET',m+'/required'),api('GET',m+'/attachments'),loadDirectory()]);
 return {o,tasks,procs,reqs,atts};
}
const OFFICE_EXTRA={
 overview:async d=>{const m=`/api/matters/${d.o.id}`;const [mcl,mlw]=await Promise.all([api('GET',m+'/clients'),api('GET',m+'/lawyers'),loadClients()]);return {mcl,mlw}},
 fees:async d=>{const m=`/api/matters/${d.o.id}`;const [exps,inst]=await Promise.all([api('GET',m+'/expenses'),api('GET',m+'/fee-installments')]);return {exps,inst}},
 history:async d=>{const [hist]=await Promise.all([api('GET',`/api/matters/${d.o.id}/history`,{query:{limit:100}}),loadClients()]);return {hist}},
};
const tasksFinished=d=>d.tasks.filter(t=>t.status==='done').length;
const papersReceived=d=>d.reqs.filter(r=>r.status==='received').length;
function officeHead(d){
 const o=d.o,btn=(act,cls,label)=>`<button class="btn ${cls}" data-act="${act}" data-id="${esc(o.id)}">${label}</button>`;
 const toggle=`<button class="btn" data-act="toggleOffice" data-id="${esc(o.id)}" data-status="${esc(o.status)}">${o.status==='closed'?'إعادة فتح':'إغلاق الملف'}</button>`;
 return head({parent:['ملفات المكتب','office'],title:esc(o.title),
  sub:[statusBadge(o.status),archivedBadge(o),`النوع: ${esc(lbl('OfficeFileKind',o.kind))}`,esc(o.principal_client?.name||'')],
  actions:toggle+btn('editOffice','',icon('edit',16)+' تعديل')+(o.archived_at?'':btn('archiveOffice','','أرشفة'))+btn('delOffice','danger',icon('trash',16)+' حذف')});
}
const officeTabs=(d,tab)=>tabsBar('office',[['overview','نظرة عامة'],['tasks','المهام',`${tasksFinished(d)}/${d.tasks.length}`],['procedures','الإجراءات',d.procs.length],['papers','الأوراق المطلوبة',`${papersReceived(d)}/${d.reqs.length}`],['fees','الأتعاب والرسوم'],['files','المرفقات',d.atts.length],['history','السجل']],tab);
function officeInfoCard(o){
 const pc=o.principal_client;
 const closed=o.status==='closed'?[['تاريخ الإغلاق',dt(o.closed_on)],['سبب الإغلاق',esc(o.close_reason||'')]]:[];
 return card('بيانات الملف',dl([['الموكل',pc?`<a data-go="client-${esc(pc.id)}">${esc(pc.name)}</a>`:''],['نوع المعاملة',esc(o.classification||'')],
  ['رقم الملف في المكتب',bdi(o.internal_no)],['المحامي المسؤول',esc(o.principal_lawyer?.name||'')],['تاريخ فتح الملف',dt(o.opened_on)],
  ...closed,['الأتعاب المتفق عليها',moneyOr(o.agreed_fee)],['ملاحظات',esc(o.notes||''),1]]));
}
/* the company or land data of the file; a general file has none */
function officeDetailCard(o){
 const c=o.company,l=o.land,no=x=>x?bdi(x):'';
 if(o.kind==='company'&&c)return card('بيانات الشركة',dl([['اسم الشركة',esc(c.company_name)],['رقم التسجيل',no(c.registration_no)],['نوع الشركة',esc(c.company_type||'')],
  ['تاريخ التسجيل',dt(c.registered_on)],['جهة التسجيل',esc(c.registrar||'')],['الوضع القانوني',c.legal_status?esc(lbl('CompanyLegalStatus',c.legal_status)):'']]));
 if(o.kind==='land'&&l)return card('بيانات الأرض',dl([['رقم القطعة',no(l.parcel_no)],['رقم الحوض',no(l.basin_no)],['المنطقة / القرية',esc(l.area_name||'')],
  ['المساحة',l.size!=null?`<bdi class="num">${num(l.size).toLocaleString('en-US')}</bdi> م²`:''],['نوع المعاملة',esc(l.procedure_type||'')],['دائرة التسجيل',esc(l.registry_office||'')]]));
 return '';
}
const officeNextCard=o=>nextTaskCard({title:'الإجراء الذي يجب القيام به',label:'الإجراء القادم',dateLabel:'آخر موعد',ph:'مثال: تقديم الطلب للدائرة',id:o.id,kind:'upcoming_procedure',
 task:o.next_action,lawyer:o.principal_lawyer,save:'حفظ الإجراء',done:'تم القيام به'});
const officeOverviewTab=d=>`<div class="stack"><div class="grid g23"><div class="stack">${officeInfoCard(d.o)}</div><div class="stack">${officeNextCard(d.o)}</div></div>${officeDetailCard(d.o)}<div class="grid g2">${peopleCards(d.o.id,d.mcl,d.mlw)}</div></div>`;
/* each task has one completed-work file */
const OFFICE_TASK_COLS=d=>[
 {h:'',f:t=>`<input type="checkbox" ${t.status==='done'?'checked':''} data-act="itemToggle" data-sub="tasks" data-sid="${esc(t.id)}">`},
 {h:'المهمة',f:t=>`<div class="cell-title">${esc(t.text)}</div><div class="muted">${t.assignee_id?esc(userName(t.assignee_id)):''}</div>`},
 {h:'الموعد',f:t=>t.status==='done'?`أُنجزت ${dt(t.done_on)}`:dueTag(t.due_on)},
 {h:'الملف المنجز',f:t=>attachCell(d.o.id,d.atts,t.attachment_id,`/api/tasks/${t.id}`,'attachment_id','رفع الملف المنجز','')},
 {h:'',f:t=>itemBtns('tasks',t.id)}];
function officeTasksTab(d){
 const o=d.o;
 const add=inl('itemAdd',[{k:'text',l:'المهمة',req:1,wide:1},{k:'assignee_id',l:'المسؤول',type:'select',opts:()=>userOpts(),def:o.principal_lawyer?.id||''},{k:'due_on',l:'موعد الإنجاز',type:'date'}],`${itemAttrs('tasks',o.id)} data-kind="work"`,'إضافة مهمة');
 return card('المهام',table(OFFICE_TASK_COLS(d),d.tasks,{rowCls:t=>t.status==='done'?'done':'',emptyText:'لا توجد مهام بعد'})+add,{pad:false});
}
const officePapersTab=d=>requiredCard('الأوراق المطلوبة',d.o.id,d.reqs,'الورقة المطلوبة','إضافة ورقة');
function officeFeesTab(d){
 const o=d.o,paid=d.exps.filter(x=>x.kind==='paid_fee');
 const left=o.agreed_fee!=null?money(Math.max(0,num(o.agreed_fee)-num(o.fee_paid))):dash;
 const totals=strip([{l:'الأتعاب المتفق عليها',v:moneyOr(o.agreed_fee)},{l:'المدفوع من الأتعاب',v:money(o.fee_paid)},{l:'المتبقي',v:left},{l:'الرسوم المدفوعة',v:money(o.paid_fees)}]);
 const feeForm=` <div class="cb">المدفوع من الأتعاب يُحسب من المقبوضات المخصّصة لفواتير هذا الملف وأقساطه، ولا يُعدَّل يدوياً.</div><form class="inline-form" data-form="saveOfficeFee" data-id="${esc(o.id)}">${fld({k:'agreed_fee',l:'الأتعاب المتفق عليها (₪)',type:'number'},o)}<button class="btn">حفظ الأتعاب</button></form>`;
 const addFee=inl('itemAdd',[{k:'description',l:'بيان الرسم',req:1,wide:1},{k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'spent_on',l:'التاريخ',type:'date',def:today()},{k:'file',l:'السند (اختياري)',type:'file',accept:'.pdf,image/*'}],
  `${itemAttrs('expenses',o.id)} data-kind="paid_fee" data-matter="${esc(o.id)}" data-file-field="voucher_attachment_id"`,'تسجيل رسم');
 return totals+`<div class="stack">${card('الأتعاب',feeForm,{pad:false})}${card('الرسوم المدفوعة',table(matterExpCols,paid,{emptyText:'لا توجد رسوم مدفوعة'})+addFee,{pad:false})}${installmentsCard(o.id,d.inst)}</div>`;
}
FORM.saveOfficeFee=async(v,d,f)=>{busy(f,true);
 try{await api('PATCH',`/api/office-files/${d.id}`,{body:{agreed_fee:v.agreed_fee===''?null:v.agreed_fee}});say('تم حفظ الأتعاب');refresh()}
 catch(e){fail(e)}
 finally{busy(f,false)}};
const OFFICE_BODY={overview:officeOverviewTab,tasks:officeTasksTab,
 procedures:d=>fileProcCard('الإجراءات التي تمت',d.o.id,d.procs),
 papers:officePapersTab,fees:officeFeesTab,
 files:d=>filesCard('مرفقات الملف',`/api/matters/${d.o.id}/attachments`,d.atts,'لا توجد مرفقات. أرفق الوكالات والعقود والأوراق الرسمية وملفات العمل المنجز.'),
 history:d=>historyCard(d.hist)};
async function officePage(id){
 let d;
 try{d=await loadOfficeFile(id)}catch(e){if(isMissing(e))return notFound('ملف المكتب غير موجود','office','العودة لملفات المكتب');throw e}
 const tab=OFFICE_BODY[ui.tab.office]?ui.tab.office:'overview';
 Object.assign(d,await OFFICE_EXTRA[tab]?.(d));
 keep(d.o,d.tasks,d.procs,d.reqs,d.atts,d.exps||[],d.inst||[],d.mcl||[]);
 return officeHead(d)+officeTabs(d,tab)+OFFICE_BODY[tab](d);
}
PAGES.office=id=>id?officePage(id):officeListPage();
