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
 return `<label class="btn sm filebtn">${icon('upload',14)} ${label}<input type="file" ${accept?`accept="${accept}"`:''} data-change="linkFile" data-matter="${matterId}" data-patch="${patch}" data-field="${field}"></label>`}
CHG.linkFile=async(d,el)=>{const file=el.files[0];if(!file)return;
 try{const a=await upload(`/api/matters/${d.matter}/attachments`,file);
  await api('PATCH',d.patch,{body:{[d.field]:a.id}});toast('تم رفع الملف');refresh()}
 catch(e){fail(e)}
 finally{el.value=''}};
/* the "next request" (exec) / "next action" (office) is the earliest pending task of that kind */
FORM.saveNextTask=async(v,d,f)=>{const text=(v.text||'').trim();
 if(!text&&!d.task)return toast('اكتب النص أولاً');
 busy(f,true);
 try{
  if(!text)await api('DELETE',`/api/tasks/${d.task}`);
  else if(d.task)await api('PATCH',`/api/tasks/${d.task}`,{body:{text,due_on:v.due_on||null}});
  else await api('POST',`/api/matters/${d.id}/tasks`,{body:{text,kind:d.kind,due_on:v.due_on||null,assignee_id:d.lawyer||null}});
  toast(text?'تم الحفظ':'تمت الإزالة');refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.nextTaskDone=async d=>{
 try{await api('POST',`/api/tasks/${d.task}/done-as-procedure`);toast('سُجّل كإجراء بتاريخ اليوم');refresh()}catch(e){fail(e)}};
/* procedures tab of both file types */
const fileProcCard=(title,matterId,procs)=>card(title,`<div class="cb">${procList(procs)}</div>${inl('itemAdd',[{k:'text',l:'الإجراء',req:1,wide:1},{k:'done_on',l:'التاريخ',type:'date',def:today(),req:1}],itemAttrs('procedures',matterId))}`,{pad:false});
const debtorNames=x=>x.debtors.map(p=>p.name).join('، ');

/* ===== enforcement list ===== */
const EXEC_COLS=[
 {h:'الملف',f:x=>`<div class="cell-title">${esc(x.exec_no||x.title)}</div><div class="small muted">${esc(x.principal_client?.name||'—')} ضد ${esc(debtorNames(x)||'—')}</div>`},
 {h:'القيمة / المقبوض',f:x=>`${moneyOr(x.value)}<div style="width:120px;margin:4px 0">${progress(num(x.value)?num(x.collected)/num(x.value)*100:0)}</div><div class="small muted">المقبوض ${money(x.collected)}</div>`},
 {h:'غير مسلَّم للموكل',f:x=>num(x.not_handed_over)>0?badge(money(x.not_handed_over),'warn'):dash},
 {h:'الطلب القادم',f:x=>x.next_request?`<div>${esc(x.next_request.text)}</div><div>${dueTag(x.next_request.due_on)}</div>`:'<span class="faint">لا يوجد</span>',cls:'hide-m'},
 {h:'الحالة',f:x=>statusBadge(x.status)+' '+archivedBadge(x)}];
LIST.exec=async()=>{const f=ui.f.exec,special=f.status==='handover'||f.status==='archived';
 const rows=keep(await api('GET','/api/execs',{query:{q:f.q,status:special?'':f.status,archived:f.status==='archived'?'true':'',
  pending_handover:f.status==='handover'?'true':'',limit:200}}));
 return table(EXEC_COLS,rows,{go:x=>'exec-'+x.id,emptyText:'لا توجد ملفات تنفيذية'})};
async function execListPage(){
 const [s,list]=await Promise.all([api('GET','/api/execs/summary'),LIST.exec()]);
 const stats=`<div class="grid g4" style="margin-bottom:16px">${stat({l:'قيمة الدعاوى',v:money(s.value_total)})}${stat({l:'المقبوض',v:money(s.collected),cls:'ok'})}${stat({l:'المسلَّم للموكلين',v:money(s.handed_over)})}${stat({l:'مقبوض ولم يُسلَّم',v:money(s.not_handed_over),cls:num(s.not_handed_over)?'bad':''})}</div>`;
 const filters=seg('execFilter',[['','الكل'],...opts('MatterStatus'),['handover','مقبوض لم يُسلَّم'],['archived','المؤرشفة']],ui.f.exec.status);
 return head({title:'القضايا التنفيذية',sub:'ملفات التنفيذ، قيمة الدعوى، الدفعات المقبوضة وتسليمها للموكل',
  actions:`<button class="btn primary" data-act="newExec">${icon('plus',16)} ملف تنفيذي</button>`})+stats+
 `<section class="card"><div class="toolbar">${filters}<input type="search" placeholder="ابحث برقم الملف أو المدين أو الموكل أو الدائرة..." value="${esc(ui.f.exec.q)}" data-input="filter" data-p="exec" data-key="q"></div><div id="list">${list}</div></section>`}
ACT.execFilter=d=>{ui.f.exec.status=d.v;refresh()};
/* ===== new / edit / archive / delete enforcement file ===== */
SCH.execNew=[{k:'exec_no',l:'رقم الملف التنفيذي',req:1},{k:'internal_no',l:'رقم الملف في المكتب',req:1,ph:'مثال: ت-2026/004'},
 {k:'client_id',l:'الموكل (الدائن)',type:'select',opts:()=>clientOpts('— اختر —'),req:1},{k:'debtor_name',l:'المدين'},
 {k:'original_case_no',l:'رقم الدعوى الأصلية'},{k:'original_case_id',l:'القضية المرتبطة (إن وُجدت)',type:'select',opts:()=>caseOpts('— بدون قضية —'),full:1},
 {k:'department',l:'دائرة التنفيذ'},{k:'value',l:'قيمة الدعوى (₪)',type:'number',req:1},
 {k:'lawyer_id',l:'المحامي المسؤول',type:'select',opts:()=>userOpts()},{k:'status',l:'الحالة',type:'select',opts:()=>opts('MatterStatus')},
 {k:'opened_on',l:'تاريخ فتح الملف',type:'date'},{k:'agreed_fee',l:'الأتعاب المتفق عليها (₪)',type:'number'},
 {k:'bond',l:'سند التنفيذ',full:1},{k:'title',l:'عنوان الملف (اختياري)',full:1,ph:'يُكتب تلقائياً: الموكل ضد المدين'},
 {k:'notes',l:'ملاحظات',type:'textarea',full:1}];
SCH.execEdit=[{k:'title',l:'عنوان الملف',req:1,full:1},{k:'exec_no',l:'رقم الملف التنفيذي',req:1},{k:'internal_no',l:'رقم الملف في المكتب',req:1},
 {k:'original_case_no',l:'رقم الدعوى الأصلية'},{k:'original_case_id',l:'القضية المرتبطة (إن وُجدت)',type:'select',opts:()=>caseOpts('— بدون قضية —'),full:1},
 {k:'department',l:'دائرة التنفيذ'},{k:'value',l:'قيمة الدعوى (₪)',type:'number'},{k:'status',l:'الحالة',type:'select',opts:()=>opts('MatterStatus')},
 {k:'opened_on',l:'تاريخ فتح الملف',type:'date'},{k:'closed_on',l:'تاريخ الإغلاق',type:'date'},{k:'close_reason',l:'سبب الإغلاق',full:1},
 {k:'agreed_fee',l:'الأتعاب المتفق عليها (₪)',type:'number'},{k:'bond',l:'سند التنفيذ',full:1},{k:'notes',l:'ملاحظات',type:'textarea',full:1}];
const EXEC_CREATE_KEYS=['title','internal_no','status','opened_on','agreed_fee','notes','exec_no','original_case_no','department','bond','original_case_id','value','client_id','lawyer_id','debtor_name'];
ACT.newExec=async()=>{
 try{await Promise.all([loadClients(),loadDirectory(),loadCaseOpts()])}catch(e){return fail(e)}
 openDrawer('ملف تنفيذي جديد','saveExec',SCH.execNew,{status:'open',department:'دائرة تنفيذ نابلس',lawyer_id:ME.id,opened_on:today()})};
ACT.editExec=async d=>{
 try{await loadCaseOpts()}catch(e){return fail(e)}
 openDrawer('تعديل الملف التنفيذي','saveExec',SCH.execEdit,ROWS.get(d.id),`data-id="${d.id}"`)};
FORM.saveExec=async(v,d,f)=>{busy(f,true);
 try{
  const b=clean(v);
  if(d.id){
   await api('PATCH',`/api/execs/${d.id}`,{body:pick(b,SCH.execEdit.map(x=>x.k))});
   toast('تم حفظ التعديلات');closeOverlay();refresh();
  }else{
   const x=await api('POST','/api/execs',{body:pick(b,EXEC_CREATE_KEYS)});
   toast('تمت إضافة الملف التنفيذي');closeOverlay();go('exec-'+x.id);
  }
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.archiveExec=d=>confirmDlg('أرشفة الملف التنفيذي؟ يبقى قابلاً للقراءة ولا يظهر في القوائم.',async()=>{
 try{await api('POST',`/api/execs/${d.id}/archive`);toast('تمت أرشفة الملف');refresh()}catch(e){fail(e)}},
 {title:'تأكيد الأرشفة',btn:'أرشفة',cls:'primary'});
ACT.delExec=d=>confirmDlg('حذف هذا الملف التنفيذي بكل دفعاته وتسليماته؟',async()=>{
 try{await api('DELETE',`/api/execs/${d.id}`);toast('تم حذف الملف التنفيذي');go('exec')}catch(e){fail(e)}});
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
 history:async d=>({hist:await api('GET',`/api/matters/${d.e.id}/history`,{query:{limit:100}})}),
};
function execHead(d){
 const e=d.e,name=e.exec_no||e.title,btn=(act,cls,label)=>`<button class="btn ${cls}" data-act="${act}" data-id="${e.id}">${label}</button>`;
 return head({crumbs:[{t:'القضايا التنفيذية',go:'exec'},{t:name}],title:esc(name),
  sub:`${statusBadge(e.status)} ${archivedBadge(e)} <span class="muted">${esc(e.principal_client?.name||'—')} ضد ${esc(debtorNames(e)||'—')}</span>`,
  actions:btn('editExec','',icon('edit',16)+' تعديل')+(e.archived_at?'':btn('archiveExec','','أرشفة'))+btn('delExec','danger',icon('trash',16)+' حذف')});
}
function execStrip(e){
 const colored=(color,v)=>`<span style="color:var(--${color})">${v}</span>`;
 return `<div class="strip">${stripItem('قيمة الدعوى',moneyOr(e.value))}${stripItem('المقبوض',colored('ok',money(e.collected)))}${stripItem('المسلَّم للموكل',money(e.handed_over))}${stripItem('مقبوض ولم يُسلَّم',colored(num(e.not_handed_over)?'warn':'ok',money(e.not_handed_over)))}${stripItem('المتبقي على المدين',moneyOr(e.remaining))}</div>${progress(num(e.value)?num(e.collected)/num(e.value)*100:0)}`;
}
function execNextRow(e){
 const lp=e.last_procedure,n=e.next_request;
 const last=lp?`<div class="bold">${esc(lp.text)}</div><div class="small">${dt(lp.done_on)}</div>`:'لا يوجد';
 const current=n?`<div class="bold">${esc(n.text)}</div><div class="small">آخر موعد: ${dueTag(n.due_on)}</div>`:'لا يوجد طلب معلّق';
 const done=n?`<button type="button" class="btn sm" data-act="nextTaskDone" data-task="${n.id}">${icon('check',14)} تم تقديمه (يُسجَّل إجراءً)</button>`:'';
 return `<div class="grid g3" style="margin:16px 0"><div class="callout ok"><h4>آخر إجراء تم</h4>${last}</div><div class="callout warn" style="grid-column:span 2"><h4>الطلب الذي يجب تقديمه</h4>${current}
 <form class="row wrap" style="margin-top:10px" data-form="saveNextTask" data-id="${e.id}" data-kind="request" data-task="${n?.id||''}" data-lawyer="${e.principal_lawyer?.id||''}"><input name="text" style="flex:1;min-width:200px" placeholder="الطلب القادم..." value="${esc(n?.text||'')}"><input type="date" name="due_on" value="${esc(n?.due_on||'')}"><button class="btn sm primary">حفظ</button>${done}</form></div></div>`;
}
function execInfo(e){
 const pc=e.principal_client,caseNo=e.original_case_no?bdi(e.original_case_no):'';
 let original=caseNo;
 if(e.original_case_id){
  const title=(CACHE.cases||[]).find(c=>c.id===e.original_case_id)?.title||'القضية الأصلية';
  original=`<a data-go="case-${e.original_case_id}">${esc(title)}</a>${caseNo?' · '+caseNo:''}`;
 }
 return dl([['الموكل (الدائن)',pc?`<a data-go="client-${pc.id}">${esc(pc.name)}</a>`:''],['المدين',esc(debtorNames(e))],['دائرة التنفيذ',esc(e.department||'')],
  ['الدعوى الأصلية',original],['رقم الملف في المكتب',bdi(e.internal_no)],['المحامي المسؤول',esc(e.principal_lawyer?.name||'')],
  ['سند التنفيذ',esc(e.bond||''),1],['ملاحظات',esc(e.notes||''),1]]);
}
const execTop=d=>execStrip(d.e)+execNextRow(d.e)+execInfo(d.e)+'<div style="height:16px"></div>';
const execTabs=(d,tab)=>tabsBar('exec',[['procedures','الإجراءات',d.procs.length],['payments','الدفعات وسندات القبض',d.pays.length],['handovers','التسليم للموكل',d.disb.length],['parties','المدينون والأطراف',d.debtors.length],['files','المرفقات',d.atts.length],['history','السجل']],tab);
const PAY_COLS=d=>[{h:'تاريخ القبض',f:x=>dt(x.paid_on)},
 {h:'المبلغ',f:x=>`<b>${money(x.amount)}</b><div class="small muted">${esc(x.notes||'')}</div>`},
 {h:'سند القبض',f:x=>attachCell(d.e.id,d.atts,x.receipt_attachment_id,`/api/exec-payments/${x.id}`,'receipt_attachment_id','رفع سند القبض')},
 {h:'',f:x=>itemBtns('payments',x.id)}];
function execPaymentsTab(d){
 const id=d.e.id;
 const add=inl('itemAdd',[{k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'paid_on',l:'تاريخ القبض',type:'date',def:today()},{k:'notes',l:'البيان',ph:'الدفعة الثالثة',wide:1},{k:'file',l:'سند القبض (اختياري)',type:'file',accept:'image/*,application/pdf'}],
  `${itemAttrs('payments',id)} data-matter="${id}" data-file-field="receipt_attachment_id"`,'تسجيل دفعة');
 return card('الدفعات المقبوضة في الملف',table(PAY_COLS(d),d.pays,{emptyText:'لا توجد دفعات مسجلة'})+add,{pad:false});
}
const HANDOVER_COLS=d=>[{h:'التاريخ',f:x=>dt(x.handed_on)},{h:'الموكل',f:x=>esc(x.client_name||'—')},
 {h:'المبلغ',f:x=>`<b>${money(x.amount)}</b>`},{h:'الطريقة',f:x=>x.method?esc(lbl('PaymentMethod',x.method)):'—'},
 {h:'المسؤول',f:x=>esc(x.handled_by_name||'—'),cls:'hide-m'},
 {h:'السند',f:x=>attachCell(d.e.id,d.atts,x.receipt_attachment_id,`/api/exec-disbursements/${x.id}`,'receipt_attachment_id','رفع سند التسليم')},
 {h:'ملاحظات',f:x=>esc(x.notes||''),cls:'hide-m'},{h:'',f:x=>itemBtns('handovers',x.id)}];
function execHandoversTab(d){
 const e=d.e;
 const pending=num(e.not_handed_over)>0?`<div class="callout warn" style="margin-bottom:12px">${money(e.not_handed_over)} مقبوضة ولم تُسلَّم للموكل</div>`:'';
 return pending+card('تسليم المبالغ للموكل',table(HANDOVER_COLS(d),d.disb,{emptyText:'لم يُسلَّم للموكل أي مبلغ بعد'}),
   {pad:false,actions:`<button class="btn primary sm" data-act="newHandover" data-id="${e.id}">${icon('plus',14)} تسليم مبلغ</button>`})+
  '<p class="small muted" style="margin-top:8px">التسليم يتم على دفعات؛ كل تسليم سجل مستقل. لا يمكن أن يتجاوز مجموع المسلَّم المبلغ المقبوض.</p>';
}
ACT.newHandover=d=>{const e=ROWS.get(d.id);
 if(!execFileClients.length)return toast('اربط موكلاً بالملف أولاً (تبويب المدينون والأطراف)');
 openDrawer('تسليم مبلغ للموكل','itemAdd',[...HANDOVER_FIELDS,{k:'file',l:'سند التسليم (اختياري)',type:'file',accept:'image/*,application/pdf',full:1}],
  {client_id:e.principal_client?.id||execFileClients[0].client_id,amount:num(e.not_handed_over)>0?e.not_handed_over:'',handed_on:today(),method:'cash',handled_by_id:ME.id},
  `${itemAttrs('handovers',d.id)} data-matter="${d.id}" data-file-field="receipt_attachment_id"`)};
const debtorRow=x=>`<div class="row"><div class="grow"><div class="bold">${esc(x.name)}</div><div class="small muted">${esc([x.address,x.notes].filter(Boolean).join(' · '))}</div></div>${itemBtns('debtors',x.id)}</div>`;
function execPartiesTab(d){
 const id=d.e.id;
 const debtors=linkCard('المدينون',d.debtors.map(debtorRow),'لا يوجد مدينون',inl('itemAdd',[{k:'name',l:'اسم المدين',req:1,wide:1},{k:'address',l:'العنوان'}],itemAttrs('debtors',id),'إضافة'));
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
CONNECTED.add('exec');

/* ===== office files list ===== */
const kindBadge=x=>badge(lbl('OfficeFileKind',x.kind),x.kind==='company'?'info':x.kind==='land'?'ok':'');
function officeNext(x){
 if(x.next_action)return `<div>${esc(x.next_action.text)}</div><div>${dueTag(x.next_action.due_on)}</div>`;
 if(!x.tasks_total)return dash;
 return `<div class="small">مهام ${x.tasks_done}/${x.tasks_total}</div>${x.overdue_tasks?badge('مهام متأخرة','bad'):''}`;
}
const OFFICE_COLS=[
 {h:'الملف',f:x=>`<div class="cell-title">${esc(x.title)}</div><div class="small muted">${esc(x.principal_client?.name||'—')} · ${bdi(x.internal_no)}</div>`},
 {h:'النوع',f:x=>`${kindBadge(x)}<div class="small muted">${esc(x.classification||'')}</div>`},
 {h:'المحامي',f:x=>esc(x.principal_lawyer?.name||'—'),cls:'hide-m'},
 {h:'ما التالي',f:officeNext},
 {h:'الأتعاب',f:x=>x.agreed_fee!=null?`${money(x.fee_paid)} / ${money(x.agreed_fee)}`:dash,cls:'hide-m'},
 {h:'الحالة',f:x=>statusBadge(x.status)+' '+archivedBadge(x)}];
LIST.office=async()=>{const f=ui.f.office,archived=f.status==='archived';
 const rows=keep(await api('GET','/api/office-files',{query:{q:f.q,kind:f.kind,status:archived?'':f.status,archived:archived?'true':'',lawyer_id:f.lawyer,limit:200}}));
 return table(OFFICE_COLS,rows,{go:x=>'office-'+x.id,emptyText:'لا توجد ملفات مطابقة'})};
/* open tasks per user; clicking one filters the list */
const workloadCard=w=>{const on=ui.f.office.lawyer===w.user_id;
 return `<button class="stat" data-act="ofLawyer" data-v="${w.user_id}" style="${on?'border-color:var(--accent);background:var(--accent-soft)':''}"><div class="l">${esc(w.name)}</div><div class="v">${w.open_tasks} <span class="small muted">مهمة مفتوحة</span></div><div class="s">${w.overdue_tasks?`<span style="color:var(--bad)">${w.overdue_tasks} متأخرة</span>`:'لا مهام متأخرة'} · اضغط للتصفية</div></button>`};
async function officeListPage(){
 const [work,list]=await Promise.all([api('GET','/api/tasks/workload'),LIST.office(),loadDirectory()]);
 const f=ui.f.office,rows=work.filter(w=>w.role!=='secretary'||w.open_tasks);
 const workload=rows.length?`<div class="grid g3" style="margin-bottom:16px">${rows.map(workloadCard).join('')}</div>`:'';
 return head({title:'ملفات المكتب',sub:'أعمال لا قضية مسجلة لها في المحكمة: استشارات، إنذارات، عقود، متابعة الشركات والأراضي',
  actions:`<button class="btn primary" data-act="newOffice">${icon('plus',16)} ملف مكتب جديد</button>`})+workload+
 `<section class="card"><div class="toolbar">${seg('ofKind',[['','الكل'],['general','🗂 عامة'],['company','🏢 شركات'],['land','🏞 أراضٍ']],f.kind)}
 <input type="search" placeholder="ابحث بالعنوان أو الموكل أو رقم التسجيل أو القطعة..." value="${esc(f.q)}" data-input="filter" data-p="office" data-key="q">
 ${filterSelect('office','status',[['open',lbl('MatterStatus','open')],['closed',lbl('MatterStatus','closed')],['','الكل'],['archived','المؤرشفة']])}</div><div id="list">${list}</div></section>`}
ACT.ofKind=d=>{ui.f.office.kind=d.v;refresh()};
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
  ...(isNew?[{k:'client_id',l:'الموكل',type:'select',opts:()=>clientOpts('— اختر —'),req:1},{k:'lawyer_id',l:'المحامي المسؤول',type:'select',opts:()=>userOpts()}]:[]),
  {k:'status',l:'الحالة',type:'select',opts:officeStatusOpts},{k:'opened_on',l:'تاريخ فتح الملف',type:'date'},
  ...(isNew?[]:[{k:'closed_on',l:'تاريخ الإغلاق',type:'date'},{k:'close_reason',l:'سبب الإغلاق',full:1}]),
  {k:'agreed_fee',l:'الأتعاب المتفق عليها (₪)',type:'number'},
  ...(kind==='company'?COMPANY_FIELDS:kind==='land'?LAND_FIELDS:[]),
  {k:'notes',l:'ملاحظات',type:'textarea',full:1}]}
function openOfficeDrawer(vals,id){const kind=vals.kind||'general';
 openDrawer(id?'تعديل الملف':'ملف مكتب جديد','saveOffice',officeFields(kind,!id),vals,id?`data-id="${id}" data-kind="${kind}"`:'')}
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
   toast('تم حفظ التعديلات');closeOverlay();refresh();
  }else{
   const o=await api('POST','/api/office-files',{body});
   toast('تمت إضافة الملف');closeOverlay();go('office-'+o.id);
  }
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.toggleOffice=async d=>{const reopen=d.status==='closed';
 try{await api('PATCH',`/api/office-files/${d.id}`,{body:reopen?{status:'open',closed_on:null}:{status:'closed',closed_on:today()}});
  toast(reopen?'تمت إعادة فتح الملف':'تم إغلاق الملف');refresh()}
 catch(e){fail(e)}};
ACT.archiveOffice=d=>confirmDlg('أرشفة الملف؟ يبقى قابلاً للقراءة ولا يظهر في القوائم.',async()=>{
 try{await api('POST',`/api/office-files/${d.id}/archive`);toast('تمت أرشفة الملف');refresh()}catch(e){fail(e)}},
 {title:'تأكيد الأرشفة',btn:'أرشفة',cls:'primary'});
ACT.delOffice=d=>confirmDlg('حذف هذا الملف بكل محتوياته؟',async()=>{
 try{await api('DELETE',`/api/office-files/${d.id}`);toast('تم حذف الملف');go('office')}catch(e){fail(e)}});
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
 history:async d=>({hist:await api('GET',`/api/matters/${d.o.id}/history`,{query:{limit:100}})}),
};
const tasksFinished=d=>d.tasks.filter(t=>t.status==='done').length;
const papersReceived=d=>d.reqs.filter(r=>r.status==='received').length;
function officeHead(d){
 const o=d.o,btn=(act,cls,label)=>`<button class="btn ${cls}" data-act="${act}" data-id="${o.id}">${label}</button>`;
 const toggle=`<button class="btn" data-act="toggleOffice" data-id="${o.id}" data-status="${o.status}">${o.status==='closed'?'إعادة فتح':'إغلاق الملف'}</button>`;
 return head({crumbs:[{t:'ملفات المكتب',go:'office'},{t:o.title}],title:esc(o.title),
  sub:`${badge(lbl('OfficeFileKind',o.kind))} ${statusBadge(o.status)} ${archivedBadge(o)} <span class="muted">· ${esc(o.principal_client?.name||'—')}</span>`,
  actions:toggle+btn('editOffice','',icon('edit',16)+' تعديل')+(o.archived_at?'':btn('archiveOffice','','أرشفة'))+btn('delOffice','danger',icon('trash',16)+' حذف')});
}
const officeTabs=(d,tab)=>tabsBar('office',[['overview','نظرة عامة'],['tasks','التكليفات',`${tasksFinished(d)}/${d.tasks.length}`],['procedures','الإجراءات',d.procs.length],['papers','الأوراق المطلوبة',`${papersReceived(d)}/${d.reqs.length}`],['fees','الأتعاب والرسوم'],['files','المرفقات',d.atts.length],['history','السجل']],tab);
function officeInfoCard(o){
 const pc=o.principal_client;
 const closed=o.status==='closed'?[['تاريخ الإغلاق',dt(o.closed_on)],['سبب الإغلاق',esc(o.close_reason||'')]]:[];
 return card('بيانات الملف',dl([['الموكل',pc?`<a data-go="client-${pc.id}">${esc(pc.name)}</a>`:''],['النوع',`${badge(lbl('OfficeFileKind',o.kind))} ${esc(o.classification||'')}`],
  ['رقم الملف في المكتب',bdi(o.internal_no)],['المحامي المسؤول',esc(o.principal_lawyer?.name||'')],['تاريخ فتح الملف',dt(o.opened_on)],['الحالة',statusBadge(o.status)],
  ...closed,['الأتعاب المتفق عليها',moneyOr(o.agreed_fee)],['ملاحظات',esc(o.notes||''),1]]));
}
/* the company or land data of the file; a general file has none */
function officeDetailCard(o){
 const c=o.company,l=o.land,no=x=>x?bdi(x):'';
 if(o.kind==='company'&&c)return card('بيانات الشركة',dl([['اسم الشركة',esc(c.company_name)],['رقم التسجيل',no(c.registration_no)],['نوع الشركة',esc(c.company_type||'')],
  ['تاريخ التسجيل',dt(c.registered_on)],['جهة التسجيل',esc(c.registrar||'')],['الوضع القانوني',c.legal_status?badge(lbl('CompanyLegalStatus',c.legal_status)):'']]));
 if(o.kind==='land'&&l)return card('بيانات الأرض',dl([['رقم القطعة',no(l.parcel_no)],['رقم الحوض',no(l.basin_no)],['المنطقة / القرية',esc(l.area_name||'')],
  ['المساحة',l.size!=null?`<bdi class="num">${num(l.size).toLocaleString('en-US')}</bdi> م²`:''],['نوع المعاملة',esc(l.procedure_type||'')],['دائرة التسجيل',esc(l.registry_office||'')]]));
 return '';
}
function officeNextCard(o){
 const n=o.next_action;
 const current=n?`<div class="callout warn"><div class="bold">${esc(n.text)}</div><div class="small">آخر موعد: ${dueTag(n.due_on)}</div></div>`:'<div class="muted">لا يوجد إجراء معلّق</div>';
 const done=n?`<button type="button" class="btn" data-act="nextTaskDone" data-task="${n.id}">${icon('check',14)} تم القيام به</button>`:'';
 return `<section class="card"><div class="ch"><h3>الإجراء الذي يجب القيام به</h3></div><div class="cb">${current}</div>
 <form class="inline-form" data-form="saveNextTask" data-id="${o.id}" data-kind="upcoming_procedure" data-task="${n?.id||''}" data-lawyer="${o.principal_lawyer?.id||''}">
 <label class="fld wide"><span>الإجراء القادم</span><input name="text" value="${esc(n?.text||'')}" placeholder="مثال: تقديم الطلب للدائرة"></label>
 <label class="fld"><span>الموعد</span><input type="date" name="due_on" value="${esc(n?.due_on||'')}"></label>
 <button class="btn primary">حفظ</button>${done}</form></section>`;
}
const officeOverviewTab=d=>`<div class="grid g23"><div class="stack">${officeInfoCard(d.o)}${officeDetailCard(d.o)}</div><div class="stack">${officeNextCard(d.o)}${peopleCards(d.o.id,d.mcl,d.mlw)}</div></div>`;
/* each task has one completed-work file */
const OFFICE_TASK_COLS=d=>[
 {h:'',f:t=>`<input type="checkbox" style="width:18px;height:18px;accent-color:var(--ok)" ${t.status==='done'?'checked':''} data-act="itemToggle" data-sub="tasks" data-sid="${t.id}">`},
 {h:'المهمة',f:t=>`<div class="cell-title" style="${t.status==='done'?'text-decoration:line-through;color:var(--faint)':''}">${esc(t.text)}</div><div class="small muted">${esc(userName(t.assignee_id))}</div>`},
 {h:'الموعد',f:t=>t.status==='done'?`${badge('منجزة','ok')}<div class="small muted">${dt(t.done_on)}</div>`:dueTag(t.due_on)},
 {h:'الملف المنجز',f:t=>attachCell(d.o.id,d.atts,t.attachment_id,`/api/tasks/${t.id}`,'attachment_id','رفع الملف المنجز','')},
 {h:'',f:t=>itemBtns('tasks',t.id)}];
function officeTasksTab(d){
 const o=d.o,n=d.tasks.length;
 const add=inl('itemAdd',[{k:'text',l:'المهمة المحددة',req:1,wide:1},{k:'assignee_id',l:'تكليف المحامي',type:'select',opts:()=>userOpts(),def:o.principal_lawyer?.id||''},{k:'due_on',l:'موعد الإنجاز',type:'date'}],`${itemAttrs('tasks',o.id)} data-kind="work"`,'تكليف');
 return `<section class="card"><div class="ch"><h3>المهام المكلَّف بها</h3><div style="width:200px">${progress(n?tasksFinished(d)/n*100:0)}</div></div>${table(OFFICE_TASK_COLS(d),d.tasks,{emptyText:'لا توجد مهام بعد'})}${add}</section>`;
}
function officePapersTab(d){
 const n=d.reqs.length,got=papersReceived(d);
 const add=inl('itemAdd',[{k:'text',l:'ورقة مطلوبة',req:1,wide:1},{k:'due_on',l:'آخر موعد',type:'date'}],itemAttrs('required',d.o.id));
 return `<section class="card"><div class="ch"><h3>الأوراق المطلوبة (${got}/${n})</h3><div style="width:160px">${progress(n?got/n*100:0)}</div></div><div class="cb">${reqList(d.reqs)}</div>${add}</section>`;
}
function officeFeesTab(d){
 const o=d.o,paid=d.exps.filter(x=>x.kind==='paid_fee');
 const left=o.agreed_fee!=null?money(Math.max(0,num(o.agreed_fee)-num(o.fee_paid))):'—';
 const strip=`<div class="strip">${stripItem('الأتعاب المتفق عليها',moneyOr(o.agreed_fee))}${stripItem('المدفوع من الأتعاب',`<span style="color:var(--ok)">${money(o.fee_paid)}</span>`)}${stripItem('المتبقي',left)}${stripItem('الرسوم المدفوعة',money(o.paid_fees))}</div>`;
 const feeForm=`<form class="inline-form" style="border-top:0" data-form="saveOfficeFee" data-id="${o.id}">${fld({k:'agreed_fee',l:'الأتعاب المتفق عليها (₪)',type:'number'},o)}<button class="btn primary">حفظ</button></form><div class="cb small muted">المدفوع من الأتعاب يُحسب تلقائياً من المقبوضات المخصّصة لفواتير هذا الملف وأقساطه، ولا يُعدَّل يدوياً.</div>`;
 const addFee=inl('itemAdd',[{k:'description',l:'بيان الرسم',req:1,wide:1},{k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'spent_on',l:'التاريخ',type:'date',def:today()},{k:'file',l:'السند (اختياري)',type:'file',accept:'.pdf,image/*'}],
  `${itemAttrs('expenses',o.id)} data-kind="paid_fee" data-matter="${o.id}" data-file-field="voucher_attachment_id"`,'تسجيل رسم');
 return strip+`<div class="stack">${card('الأتعاب',feeForm,{pad:false})}${card('الرسوم المدفوعة',table(matterExpCols,paid,{emptyText:'لا توجد رسوم مدفوعة'})+addFee,{pad:false})}${installmentsCard(o.id,d.inst)}</div>`;
}
FORM.saveOfficeFee=async(v,d,f)=>{busy(f,true);
 try{await api('PATCH',`/api/office-files/${d.id}`,{body:{agreed_fee:v.agreed_fee===''?null:v.agreed_fee}});toast('تم حفظ الأتعاب');refresh()}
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
CONNECTED.add('office');
