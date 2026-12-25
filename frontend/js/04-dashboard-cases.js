'use strict';
/* ===== schemas ===== */
const demoClientOpts=()=>db.clients.map(c=>[c.id,c.name]);  // for the pages that still use demo data
const demoCaseOpts=none=>(none?[['','— بدون قضية —']]:[]).concat(db.cases.map(c=>[c.id,c.title]));
const lawyerOpts=()=>LAWYERS.map(l=>[l,'المحامي '+l]);
const SCH={
 invoice:[{k:'clientId',l:'العميل',type:'select',opts:demoClientOpts,req:1},{k:'caseId',l:'القضية',type:'select',opts:()=>demoCaseOpts(1)},{k:'amount',l:'قيمة الفاتورة (₪)',type:'number',req:1},{k:'paid',l:'المبلغ المدفوع (₪)',type:'number'},{k:'date',l:'تاريخ الفاتورة',type:'date'}],
 exec:[{k:'execNo',l:'رقم الملف التنفيذي',req:1},{k:'caseRef',l:'رقم الدعوى الأصلية'},{k:'caseId',l:'القضية المرتبطة (إن وُجدت)',type:'select',opts:()=>demoCaseOpts(1),full:1},{k:'clientId',l:'الموكل (الدائن)',type:'select',opts:demoClientOpts,req:1},{k:'debtor',l:'المدين'},{k:'court',l:'دائرة التنفيذ',def:'دائرة تنفيذ نابلس'},{k:'value',l:'قيمة الدعوى (₪)',type:'number',req:1},{k:'basis',l:'سند التنفيذ',full:1},{k:'status',l:'الحالة',type:'select',opts:[['ongoing','جارٍ'],['closed','مكتمل']]}],
 office:[{k:'title',l:'العنوان',req:1,full:1},{k:'kind',l:'نوع الملف',type:'select',opts:Object.entries(OFFICE_KINDS)},{k:'clientId',l:'الموكل',type:'select',opts:demoClientOpts,req:1},{k:'sub',l:'نوع المعاملة / الاستشارة',ph:'مثال: تأسيس شركة، نقل ملكية، إنذار عدلي'},{k:'ref',l:'رقم التسجيل / القطعة والحوض'},{k:'lawyer',l:'المحامي المسؤول',type:'select',opts:lawyerOpts},{k:'fee',l:'الأتعاب المتفق عليها (₪)',type:'number'},{k:'feePaid',l:'المدفوع من الأتعاب (₪)',type:'number'},{k:'notes',l:'ملاحظات',type:'textarea',full:1}],
 officeExp:[{k:'cat',l:'التصنيف',type:'select',opts:OFFICE_CATS.map(c=>[c,c])},{k:'d',l:'التاريخ',type:'date',req:1},{k:'t',l:'البيان',req:1,full:1},{k:'amount',l:'المبلغ (₪)',type:'number',req:1}],
 caseExp:[{k:'caseId',l:'القضية',type:'select',opts:()=>demoCaseOpts(),req:1,full:1},{k:'d',l:'التاريخ',type:'date',req:1},{k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'t',l:'البيان',req:1,full:1}]
};
const numKeys=['clientId','caseId','fee','feePaid','courtFees','amount','paid','value'];
const castForm=v=>{const o={...v};numKeys.forEach(k=>{if(k in o)o[k]=o[k]===''?(k==='caseId'?null:0):Number(o[k])});return o};
const ENT={case:C,exec:id=>byId(db.exec,id),office:id=>byId(db.office,id)};
/* generic sub-collection handlers (procedures, plan, expenses, ...) */
const SUBDEF={plan:{done:false},required:{ok:false},papers:{ok:false},tasks:{done:false,doneDate:'',files:[]}};
FORM.subAdd=(v,d)=>{const e=ENT[d.ent](d.id),o=castForm(v);const item={id:nid(),...JSON.parse(JSON.stringify(SUBDEF[d.sub]||{})),...o};if(item.due===''&&d.sub!=='required')item.due='';(e[d.sub]=e[d.sub]||[]).push(item);toast('تمت الإضافة');refresh()};
ACT.subDel=d=>{const e=ENT[d.ent](d.id);removeId(e[d.sub],d.sid);refresh()};
ACT.subToggle=d=>{const x=byId(ENT[d.ent](d.id)[d.sub],d.sid);x[d.field]=!x[d.field];if(d.field==='done')x.doneDate=x.done?today():'';refresh()};
const subAttrs=(ent,id,sub)=>`data-ent="${ent}" data-id="${id}" data-sub="${sub}"`;
/* shared list renderers used by several pages */
function timeline(e,ent,sub='procedures'){const l=[...e[sub]].sort((a,b)=>a.d.localeCompare(b.d));return l.length?`<ul class="timeline">${l.map(p=>`<li><span class="dot"></span><div class="grow"><div class="t">${esc(p.t)}</div><div class="small muted">${dt(p.d)}</div></div><button class="btn ghost icon" data-act="subDel" ${subAttrs(ent,e.id,sub)} data-sid="${p.id}">${icon('trash',16)}</button></li>`).join('')}</ul>`:empty('لا توجد إجراءات مسجلة بعد','clock')}
function checklist(e,ent,sub,okField='ok',dueField='due'){const l=e[sub];return l.length?`<div class="list">${l.map(p=>`<div class="check ${p[okField]?'done':''}"><input type="checkbox" ${p[okField]?'checked':''} data-act="subToggle" ${subAttrs(ent,e.id,sub)} data-sid="${p.id}" data-field="${okField}"><div class="grow"><div class="ttl">${esc(p.t)}</div>${p[dueField]!==undefined?`<div class="small">${dueTag(p[dueField],p[okField])}</div>`:''}</div>${badge(p[okField]?'مستلمة':'مطلوبة',p[okField]?'ok':'warn')}<button class="btn ghost icon" data-act="subDel" ${subAttrs(ent,e.id,sub)} data-sid="${p.id}">${icon('trash',16)}</button></div>`).join('')}</div>`:empty('لا توجد عناصر','check')}
/* ===== shared by the file pages (cases now, enforcement and office files later) ===== */
/* one entry per kind of sub-item: where to add, where to change one, and its edit drawer */
const ITEM={
 procedures:{add:id=>`/api/matters/${id}/procedures`,one:i=>`/api/procedures/${i}`,title:'تعديل الإجراء',
  sch:()=>[{k:'text',l:'الإجراء',req:1,full:1},{k:'done_on',l:'التاريخ',type:'date',req:1}]},
 required:{add:id=>`/api/matters/${id}/required`,one:i=>`/api/required/${i}`,title:'تعديل البند المطلوب',
  toggle:on=>({status:on?'received':'pending'}),sch:()=>[{k:'text',l:'البند',req:1,full:1},{k:'due_on',l:'آخر موعد',type:'date'}]},
 tasks:{add:id=>`/api/matters/${id}/tasks`,one:i=>`/api/tasks/${i}`,title:'تعديل المهمة',load:()=>loadDirectory(),
  toggle:on=>({status:on?'done':'pending'}),sch:()=>[{k:'text',l:'المهمة',req:1,full:1},{k:'assignee_id',l:'المسؤول',type:'select',opts:()=>userOpts()},{k:'due_on',l:'الموعد',type:'date'}]},
 expenses:{add:id=>`/api/matters/${id}/expenses`,one:i=>`/api/expenses/${i}`,title:'تعديل المصروف',
  sch:()=>[{k:'description',l:'البيان',req:1,full:1},{k:'kind',l:'النوع',type:'select',opts:()=>opts('ExpenseKind')},{k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'spent_on',l:'التاريخ',type:'date'}]},
 installments:{add:id=>`/api/matters/${id}/fee-installments`,one:i=>`/api/fee-installments/${i}`,title:'تعديل القسط',
  sch:()=>[{k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'due_on',l:'تاريخ الاستحقاق',type:'date'}]},
 opponents:{add:id=>`/api/cases/${id}/opponents`,one:i=>`/api/opponents/${i}`,title:'تعديل الخصم',
  sch:()=>[{k:'name',l:'اسم الخصم',req:1,full:1},{k:'address',l:'العنوان',full:1},{k:'notes',l:'ملاحظات',type:'textarea',full:1}]},
 stages:{one:i=>`/api/stages/${i}`},
 judgments:{add:id=>`/api/stages/${id}/judgments`,one:i=>`/api/judgments/${i}`,title:'تعديل الحكم / القرار',
  sch:()=>[{k:'kind',l:'النوع',type:'select',opts:()=>opts('JudgmentKind'),req:1},{k:'issued_on',l:'تاريخ الصدور',type:'date',req:1},{k:'notified_on',l:'تاريخ التبليغ',type:'date'},{k:'result',l:'النتيجة / المنطوق',type:'textarea',full:1}]},
 deadlines:{add:id=>`/api/matters/${id}/deadlines`,one:i=>`/api/deadlines/${i}`,title:'تعديل الموعد القانوني',sch:()=>deadlineFields()},
};
const itemAttrs=(sub,id)=>`data-sub="${sub}" data-id="${id}"`;
const itemBtns=(sub,id,editAct='itemEdit',extra='')=>`<div class="rowact">${extra}<button class="btn ghost icon" title="تعديل" data-act="${editAct}" data-sub="${sub}" data-sid="${id}" data-id="${id}">${icon('edit',16)}</button><button class="btn ghost icon" title="حذف" data-act="itemDel" data-sub="${sub}" data-sid="${id}">${icon('trash',16)}</button></div>`;
/* a form with data-file-field uploads its file first, then sends the attachment id */
FORM.itemAdd=async(v,d,f)=>{busy(f,true);
 try{
  const body=clean(v);
  if(d.kind)body.kind=d.kind;
  if(d.fileField&&v.file instanceof File&&v.file.size)body[d.fileField]=(await upload(`/api/matters/${d.matter}/attachments`,v.file)).id;
  await api('POST',ITEM[d.sub].add(d.id),{body});
  toast('تمت الإضافة');closeOverlay();refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.itemDel=d=>confirmDlg('حذف هذا العنصر؟',async()=>{
 try{await api('DELETE',ITEM[d.sub].one(d.sid));toast('تم الحذف');dropCache('cases');refresh()}catch(e){fail(e)}});
ACT.itemToggle=async(d,el)=>{
 try{await api('PATCH',ITEM[d.sub].one(d.sid),{body:ITEM[d.sub].toggle(el.checked)});refresh()}
 catch(e){el.checked=!el.checked;fail(e)}};
ACT.itemEdit=async d=>{const it=ITEM[d.sub];
 try{await it.load?.()}catch(e){return fail(e)}
 openDrawer(it.title,'itemSave',it.sch(),ROWS.get(d.sid),`data-sub="${d.sub}" data-sid="${d.sid}"`)};
FORM.itemSave=async(v,d,f)=>{busy(f,true);
 try{
  const it=ITEM[d.sub];
  await api('PATCH',it.one(d.sid),{body:pick(clean(v),it.sch().map(x=>x.k))});
  toast('تم الحفظ');closeOverlay();refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
/* list renderers */
const procList=rows=>rows.length?`<ul class="timeline">${rows.map(p=>`<li><span class="dot"></span><div class="grow"><div class="t">${esc(p.text)}</div><div class="small muted">${dt(p.done_on)}</div></div>${itemBtns('procedures',p.id)}</li>`).join('')}</ul>`:empty('لا توجد إجراءات مسجلة بعد','clock');
const reqRow=r=>{const got=r.status==='received';return `<div class="check ${got?'done':''}"><input type="checkbox" ${got?'checked':''} data-act="itemToggle" data-sub="required" data-sid="${r.id}"><div class="grow"><div class="ttl">${esc(r.text)}</div><div class="small">${dueTag(r.due_on,got)}${r.received_on?' · استُلم '+dt(r.received_on):''}</div></div>${badge(lbl('RequiredItemStatus',r.status),got?'ok':'warn')}${itemBtns('required',r.id)}</div>`};
const reqList=rows=>rows.length?`<div class="list">${rows.map(reqRow).join('')}</div>`:empty('لا توجد عناصر','check');
const matterExpCols=[{h:'التاريخ',f:x=>dt(x.spent_on)},{h:'النوع',f:x=>badge(lbl('ExpenseKind',x.kind))},
 {h:'البيان',f:x=>`${esc(x.description)}<div class="small muted">${esc(x.category_name||'')}</div>`},
 {h:'المبلغ',f:x=>`<b>${money(x.amount)}</b>`},{h:'السند',f:x=>attLink(x.voucher_attachment_id,'السند')||'<span class="faint">—</span>'},
 {h:'',f:x=>itemBtns('expenses',x.id)}];
const INSTALLMENT_COLS=[{h:'المبلغ',f:x=>money(x.amount)},{h:'الاستحقاق',f:x=>dueTag(x.due_on,x.payment_status==='paid')},
 {h:'المسدَّد',f:x=>money(x.paid)},{h:'المتبقي',f:x=>money(x.remaining)},
 {h:'الحالة',f:x=>payBadge(x.payment_status)+(x.overdue?' '+badge('متأخر','bad'):'')},
 {h:'الفاتورة',f:x=>x.invoice_number?`<bdi class="num">${esc(x.invoice_number)}</bdi>`:'—'},{h:'',f:x=>itemBtns('installments',x.id)}];
const installmentsCard=(matterId,rows)=>card('أقساط الأتعاب',table(INSTALLMENT_COLS,rows,{emptyText:'لا توجد أقساط'})+
 inl('itemAdd',[{k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'due_on',l:'تاريخ الاستحقاق',type:'date'}],itemAttrs('installments',matterId),'إضافة قسط'),{pad:false});
const INVOICE_COLS=[{h:'التاريخ',f:i=>dt(i.issued_on)},{h:'الرقم',f:i=>`<bdi class="num">${esc(i.number)}</bdi>`},
 {h:'القيمة',f:i=>money(i.total)},{h:'المسدَّد',f:i=>money(i.paid)},{h:'المتبقي',f:i=>money(i.remaining)},{h:'الحالة',f:i=>invoiceBadge(i)}];
const invoiceTable=rows=>table(INVOICE_COLS,rows,{go:PAGES.invoice?i=>'invoice-'+i.id:undefined,emptyText:'لا توجد فواتير'});
/* clients and lawyers linked to a file */
const clientLinkRow=(matterId,x)=>`<div class="row"><div class="grow"><a data-go="client-${x.client_id}">${esc(x.client_name)}</a></div>${x.is_principal?badge('رئيسي','info'):`<button class="btn ghost sm" data-act="principalClient" data-id="${matterId}" data-client="${x.client_id}">جعله الرئيسي</button>`}<button class="btn ghost icon" title="إزالة" data-act="removeMatterClient" data-id="${matterId}" data-client="${x.client_id}">${icon('trash',16)}</button></div>`;
const lawyerLinkRow=(matterId,x)=>`<div class="row"><div class="grow">${esc(x.user_name)}</div>${badge(lbl('LawyerRole',x.role),x.role==='principal'?'info':'')}<button class="btn ghost sm" data-act="lawyerRole" data-id="${matterId}" data-user="${x.user_id}" data-role="${x.role}">تبديل الدور</button><button class="btn ghost icon" title="إزالة" data-act="removeMatterLawyer" data-id="${matterId}" data-user="${x.user_id}">${icon('trash',16)}</button></div>`;
const linkCard=(title,rows,emptyText,form)=>card(title,`<div class="cb">${rows.length?`<div class="list">${rows.join('')}</div>`:empty(emptyText,'users')}</div>${form}`,{pad:false});
const peopleCards=(matterId,clients,lawyers)=>
 linkCard('الموكلون',clients.map(x=>clientLinkRow(matterId,x)),'لا يوجد موكلون',
  inl('addMatterClient',[{k:'client_id',l:'الموكل',type:'select',opts:()=>clientOpts('— اختر —'),req:1,wide:1},{k:'is_principal',l:'رئيسي؟',type:'select',opts:[['','لا'],['1','نعم']]}],`data-id="${matterId}"`,'ربط'))+
 linkCard('المحامون',lawyers.map(x=>lawyerLinkRow(matterId,x)),'لا يوجد محامون',
  inl('addMatterLawyer',[{k:'user_id',l:'المحامي',type:'select',opts:()=>userOpts('— اختر —'),req:1,wide:1},{k:'role',l:'الدور',type:'select',opts:()=>opts('LawyerRole'),def:'assistant'}],`data-id="${matterId}"`,'إضافة'));
/* one change to the people of a file: send it, say so, reload */
async function changePeople(method,path,body,message,form){busy(form,true);
 try{await api(method,path,{body});toast(message);dropCache('cases');refresh()}catch(e){fail(e)}
 finally{busy(form,false)}}
const confirmRemove=(msg,path)=>confirmDlg(msg,()=>changePeople('DELETE',path,undefined,'تمت الإزالة'),{title:'تأكيد',btn:'إزالة'});
FORM.addMatterClient=(v,d,f)=>changePeople('POST',`/api/matters/${d.id}/clients`,{client_id:v.client_id,is_principal:v.is_principal==='1'},'تم ربط الموكل',f);
ACT.principalClient=d=>changePeople('POST',`/api/matters/${d.id}/clients/${d.client}/principal`,undefined,'تم تعيين الموكل الرئيسي');
ACT.removeMatterClient=d=>confirmRemove('إزالة هذا الموكل من الملف؟',`/api/matters/${d.id}/clients/${d.client}`);
FORM.addMatterLawyer=(v,d,f)=>changePeople('POST',`/api/matters/${d.id}/lawyers`,{user_id:v.user_id,role:v.role},'تمت إضافة المحامي',f);
ACT.lawyerRole=d=>changePeople('PATCH',`/api/matters/${d.id}/lawyers/${d.user}`,{role:d.role==='principal'?'assistant':'principal'},'تم تغيير الدور');
ACT.removeMatterLawyer=d=>confirmRemove('إزالة هذا المحامي من الملف؟',`/api/matters/${d.id}/lawyers/${d.user}`);
/* history of a file */
const AUDIT_SKIP=new Set(['id','office_id','created_at','updated_at','created_by','updated_by','deleted_at','password_hash']);
const auditVal=x=>x===null||x===undefined||x===''?'—':(typeof x==='object'?JSON.stringify(x):String(x)).slice(0,80);
function auditChanges(r){const b=r.before||{},a=r.after||{};
 const keys=[...new Set([...Object.keys(b),...Object.keys(a)])].filter(k=>!AUDIT_SKIP.has(k)&&JSON.stringify(b[k])!==JSON.stringify(a[k]));
 if(!keys.length)return '<span class="faint">—</span>';
 const line=k=>`<div class="small"><bdi>${esc(k)}</bdi>: ${r.action==='update'?`<span class="muted">${esc(auditVal(b[k]))}</span> ← `:''}${esc(auditVal(a[k]))}</div>`;
 return keys.slice(0,6).map(line).join('')+(keys.length>6?`<div class="small faint">و${keys.length-6} حقول أخرى</div>`:'')}
const auditTable=rows=>table([{h:'الوقت',f:r=>dtTime(r.at)},{h:'المستخدم',f:r=>esc(r.user_name||'—')},{h:'العملية',f:r=>badge(lbl('AuditAction',r.action))},{h:'السجل',f:r=>esc(r.table_label||r.table_name)},{h:'التفاصيل',f:auditChanges}],rows,{emptyText:'لا توجد عمليات مسجلة'});
const historyCard=rows=>card('سجل التعديلات',auditTable(rows),{pad:false})+'<p class="small muted" style="margin-top:8px">آخر 100 عملية على هذا الملف وكل ما يتبعه.</p>';
/* ===== dashboard ===== */
const undelivered=x=>sum(x.payments.filter(p=>!p.delivered),p=>p.amount);
/* how each kind of "needs attention" item looks, and the tab it opens per file type */
const ATTN={task:{ic:'check',tab:{case:'plan',office:'tasks'}},request:{ic:'gavel',tab:{}},
 upcoming_procedure:{ic:'alert',tab:{office:'overview'}},required:{ic:'clip',pre:'مطلوب تقديمه: ',tab:{case:'procedures',office:'papers'}},
 deadline:{ic:'clock',tab:{case:'deadlines'}},installment:{ic:'wallet',tab:{case:'finance',office:'fees'}},
 handover:{ic:'wallet',cls:'info',tab:{enforcement:'handovers'}}};
function attnRow(a){
 const k=ATTN[a.kind],tab=k.tab[a.matter_type];
 const text=a.kind==='handover'?`${money(a.amount)} مقبوضة ولم تُسلَّم للموكل`:a.kind==='installment'?`${a.text} · ${money(a.amount)}`:(k.pre||'')+a.text;
 const sub=`${lbl('AttentionKind',a.kind)} · ${a.matter_title} (${a.internal_no})`+(a.assignee_name?` · ${a.assignee_name}`:'');
 return `<div class="attn" data-go="${matterGo(a.matter_type,a.matter_id)}" ${tab?`data-tab="${tab}"`:''}><div class="ic ${k.cls||(a.due_on&&daysTo(a.due_on)<0?'bad':'')}">${icon(k.ic,16)}</div><div class="grow"><div class="bold">${esc(text)}</div><div class="small muted">${esc(sub)}</div></div><div>${a.due_on?dueTag(a.due_on):''}</div></div>`}
function dashStats(c){
 return `<div class="grid g5" style="margin-bottom:16px">${stat({l:'القضايا الجارية',v:c.open_cases,s:`${c.clients} عميل`,go:'cases'})}${stat({l:'جلسات خلال 7 أيام',v:c.sessions_next_7_days,s:c.nearest_session_at?'الأقرب: '+rel(localDate(c.nearest_session_at)):'لا جلسات قادمة',go:'sessions'})}${stat({l:'مهام متأخرة',v:c.overdue_tasks,s:'في الملفات المفتوحة',cls:c.overdue_tasks?'bad':'ok'})}${stat({l:'أتعاب مستحقة',v:money(c.fees_due),s:'فواتير صادرة غير مسددة',cls:num(c.fees_due)?'bad':'',go:'invoices'})}${stat({l:'مقبوض ولم يُسلَّم للموكل',v:money(c.exec_not_handed_over),s:'في القضايا التنفيذية',go:'exec'})}</div>`}
const latestCases=rows=>table([{h:'القضية',f:c=>`<div class="cell-title">${esc(c.title)}</div><div class="small muted">${esc(c.principal_client?.name||'—')}</div>`},{h:'المرحلة',f:c=>c.current_stage?badge(lbl('StageLevel',c.current_stage.level)):'<span class="faint">—</span>'},{h:'الحالة',f:c=>statusBadge(c.status)}],rows,{go:c=>'case-'+c.id});
const upcomingSessions=rows=>rows.length?`<div class="list">${rows.map(s=>`<div class="row top" data-go="case-${s.case_id}" style="cursor:pointer"><div class="grow"><div class="bold">${esc(s.case_title)}</div><div class="small muted">${s.court?esc(lbl('Court',s.court)):'—'} · <bdi class="num">${localTime(s.scheduled_at)}</bdi></div></div><div>${dueTag(localDate(s.scheduled_at))}</div></div>`).join('')}</div>`:empty('لا توجد جلسات قادمة','calendar');
PAGES.dashboard=async()=>{
 const b=await api('GET','/api/dashboard'),at=b.attention.slice(0,8),m=b.money;
 return head({title:'لوحة التحكم',sub:'ما يحتاج انتباهك اليوم وملخص عمل المكتب'})+dashStats(b.cards)+
 `<div class="grid g23"><div class="stack">${card('يحتاج انتباهك',at.length?at.map(attnRow).join(''):empty('لا توجد عناصر عاجلة، كل شيء تحت السيطرة','check'),{pad:false})}
 ${card('أحدث القضايا',latestCases(b.latest_cases),{actions:'<a data-go="cases" class="small">عرض الكل</a>',pad:false})}</div>
 <div class="stack">${card('الجلسات القادمة',upcomingSessions(b.upcoming_sessions),{actions:'<a data-go="sessions" class="small">الجلسات</a>'})}
 ${card('ملخص مالي',dl([['إجمالي الفواتير',money(m.invoiced)],['المحصّل',money(m.collected)],['المصاريف هذا الشهر',money(m.expenses_this_month)],['أتعاب ملفات المكتب غير المحصّلة',money(m.office_fees_uncollected)]]))}</div></div>`};
CONNECTED.add('dashboard');
/* ===== cases list ===== */
Object.assign(ERR_DETAIL,{'Internal number already used':'رقم الملف في المكتب مستخدم من قبل','Case not found':'القضية غير موجودة',
 'Client already linked to this file':'الموكل مرتبط بهذا الملف من قبل','Lawyer already linked to this file':'المحامي مرتبط بهذا الملف من قبل',
 'Client not linked to this file':'الموكل غير مرتبط بهذا الملف','Lawyer not linked to this file':'المحامي غير مرتبط بهذا الملف',
 'closed_on cannot be before opened_on':'تاريخ الإغلاق قبل تاريخ الفتح','ended_on cannot be before started_on':'تاريخ انتهاء المرحلة قبل بدايتها',
 'stage_id must be a stage of this case':'المرحلة المختارة لا تخص هذه القضية','notified_on cannot be before issued_on':'تاريخ التبليغ قبل تاريخ الصدور',
 'substituting_for_id needs an attending_lawyer_id':'حدّد المحامي الحاضر عند اختيار الإنابة','A lawyer cannot substitute for themselves':'لا يمكن للمحامي أن ينوب عن نفسه',
 'change_reason is required when the approved date differs from the calculated date':'اكتب سبب التغيير لأن التاريخ المعتمد يختلف عن المحسوب',
 'A closed deadline cannot be verified':'لا يمكن اعتماد موعد منتهٍ','judgment_id must be a judgment of this case':'الحكم المختار لا يخص هذه القضية',
 'Task is already done':'المهمة منجزة من قبل','This instalment has payments; release them first':'لهذا القسط دفعات؛ ألغِ تخصيصها أولاً',
 'The amount cannot be less than what was already paid':'لا يمكن أن يقل المبلغ عن المدفوع',
 'A tied instalment cannot change its amount; untie it first':'القسط مربوط ببند فاتورة؛ لا يمكن تغيير مبلغه'});
ERR_PATTERNS.push([/must be an active user of this office$/,()=>'المستخدم المختار غير موجود أو غير فعّال'],
 [/must be an attachment of the same file$/,()=>'الملف المرفق لا يخص هذا الملف'],[/must be a client of this (office|file)$/,()=>'الموكل المختار لا يخص هذا الملف']);
const bdi=x=>`<bdi class="num">${esc(x||'—')}</bdi>`;
const opponentNames=list=>list.map(o=>o.name).join('، ')||'—';
const CASE_COLS=[
 {h:'القضية',f:c=>`<div class="cell-title">${esc(c.title)}</div><div class="small muted">${esc(c.principal_client?.name||'—')} · ضد ${esc(opponentNames(c.opponents))}</div>`},
 {h:'الأرقام',f:c=>`<div>المحكمة: ${bdi(c.current_stage?.case_no)}</div><div class="small muted">المكتب: ${bdi(c.internal_no)}</div>`},
 {h:'المرحلة',f:c=>{const s=c.current_stage;return s?badge(lbl('StageLevel',s.level))+(s.court?`<div class="small muted">${esc(lbl('Court',s.court))}</div>`:''):'<span class="faint">—</span>'}},
 {h:'المحامي',f:c=>esc(c.principal_lawyer?.name||'—'),cls:'hide-m'},
 {h:'الجلسة القادمة',f:c=>c.next_session?dueTag(localDate(c.next_session.scheduled_at)):'<span class="faint">—</span>',cls:'hide-m'},
 {h:'الحالة',f:c=>statusBadge(c.status)+' '+archivedBadge(c)}];
LIST.cases=async()=>{const f=ui.f.cases,archived=f.status==='archived';
 let rows=await api('GET','/api/cases',{query:{q:f.q,status:archived?'':f.status,archived:archived?'true':'',case_type:f.type,lawyer_id:f.lawyer,limit:200}});
 if(f.stage)rows=rows.filter(c=>c.current_stage?.level===f.stage);  // the API has no stage filter
 keep(rows);return table(CASE_COLS,rows,{go:c=>'case-'+c.id,emptyText:'لا توجد قضايا مطابقة'})};
const filterSelect=(page,key,options)=>`<select data-change="filter" data-p="${page}" data-key="${key}">${options.map(([v,l])=>`<option value="${esc(v)}" ${ui.f[page][key]===v?'selected':''}>${esc(l)}</option>`).join('')}</select>`;
const caseToolbar=()=>`<div class="toolbar"><input type="search" placeholder="ابحث بالعنوان أو رقم الدعوى أو الخصم أو الموكل..." value="${esc(ui.f.cases.q)}" data-input="filter" data-p="cases" data-key="q">
 ${filterSelect('cases','status',[...optsBlank('MatterStatus','كل الحالات'),['archived','المؤرشفة']])}
 ${filterSelect('cases','stage',optsBlank('StageLevel','كل المراحل'))}
 ${filterSelect('cases','type',optsBlank('CaseType','كل الأنواع'))}
 ${filterSelect('cases','lawyer',userOpts('كل المحامين'))}</div>`;
PAGES.cases=async()=>{await Promise.all([loadDirectory(),loadCounts()]);const list=await LIST.cases();
 return head({title:'القضايا',sub:`${NAV_COUNTS.open_cases??0} قضية جارية`,actions:`<button class="btn primary" data-act="newCase">${icon('plus',16)} قضية جديدة</button>`})+
 `<section class="card">${caseToolbar()}<div id="list">${list}</div></section>`};
CONNECTED.add('cases');
INP.filter=(d,el)=>{ui.f[d.p][d.key]=el.value;refreshListSoon()};CHG.filter=(d,el)=>{ui.f[d.p][d.key]=el.value;refreshList()};
/* ===== new / edit / archive / delete case ===== */
/* field names are the API's; opponent_name, level, court and case_no are only used when creating */
const CASE_TYPE_FIELD={k:'case_type',l:'نوع القضية',type:'select',opts:()=>optsBlank('CaseType')};
const CASE_STATUS_FIELD={k:'status',l:'الحالة',type:'select',opts:()=>opts('MatterStatus')};
const CASE_MONEY_FIELDS=[{k:'agreed_fee',l:'مبلغ الأتعاب (₪)',type:'number'},{k:'estimated_fees',l:'الرسوم المقدّرة (₪)',type:'number'},{k:'claim_value',l:'قيمة الدعوى (₪)',type:'number'},{k:'fees_payer',l:'من يدفع الرسوم',type:'select',opts:()=>optsBlank('FeesPayer')},{k:'notes',l:'ملاحظات',type:'textarea',full:1}];
const CASE_NAME_FIELDS=[{k:'title',l:'عنوان القضية',req:1,full:1},{k:'internal_no',l:'رقم القضية في المكتب',req:1,ph:'مثال: م-2026/012'}];
SCH.caseNew=[...CASE_NAME_FIELDS,
 {k:'client_id',l:'الموكل',type:'select',opts:()=>clientOpts('— اختر —'),req:1},{k:'opponent_name',l:'اسم الخصم'},
 {k:'lawyer_id',l:'المحامي المسؤول',type:'select',opts:()=>userOpts()},CASE_TYPE_FIELD,
 {k:'level',l:'المرحلة الحالية',type:'select',opts:()=>opts('StageLevel'),req:1,def:'first_instance'},
 {k:'court',l:'المحكمة',type:'select',opts:()=>optsBlank('Court')},{k:'case_no',l:'رقم الدعوى في المحكمة'},
 {k:'filed_on',l:'تاريخ رفع الدعوى',type:'date'},CASE_STATUS_FIELD,...CASE_MONEY_FIELDS];
SCH.caseEdit=[...CASE_NAME_FIELDS,CASE_TYPE_FIELD,{k:'filed_on',l:'تاريخ رفع الدعوى',type:'date'},CASE_STATUS_FIELD,
 {k:'opened_on',l:'تاريخ فتح الملف',type:'date'},{k:'closed_on',l:'تاريخ الإغلاق',type:'date'},{k:'close_reason',l:'سبب الإغلاق',full:1},...CASE_MONEY_FIELDS];
ACT.newCase=async()=>{
 try{await Promise.all([loadClients(),loadDirectory()])}catch(e){return fail(e)}
 openDrawer('قضية جديدة','saveCase',SCH.caseNew,{status:'open',level:'first_instance',filed_on:today(),lawyer_id:ME.id})};
ACT.editCase=d=>openDrawer('تعديل القضية','saveCase',SCH.caseEdit,ROWS.get(d.id),`data-id="${d.id}"`);
const CASE_CREATE_KEYS=['title','internal_no','status','agreed_fee','notes','case_type','filed_on','claim_value','estimated_fees','fees_payer','client_id','lawyer_id'];
/* the first stage and the opponent are separate records; a failure there keeps the case */
async function addFirstStage(caseId,b){
 try{
  await api('POST',`/api/cases/${caseId}/stages`,{body:{level:b.level,court:b.court,case_no:b.case_no,started_on:b.filed_on,status:'ongoing'}});
  if(b.opponent_name)await api('POST',`/api/cases/${caseId}/opponents`,{body:{name:b.opponent_name}});
 }catch(e){fail(e)}
}
FORM.saveCase=async(v,d,f)=>{busy(f,true);
 try{
  const b=clean(v);
  if(d.id){
   await api('PATCH',`/api/cases/${d.id}`,{body:pick(b,SCH.caseEdit.map(x=>x.k))});
   dropCache('cases');toast('تم حفظ التعديلات');closeOverlay();refresh();
  }else{
   const c=await api('POST','/api/cases',{body:pick(b,CASE_CREATE_KEYS)});
   await addFirstStage(c.id,b);
   dropCache('cases');toast('تمت إضافة القضية');closeOverlay();go('case-'+c.id);
  }
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.archiveCase=d=>confirmDlg('أرشفة القضية؟ تبقى قابلة للقراءة ولا تظهر في القوائم.',async()=>{
 try{await api('POST',`/api/cases/${d.id}/archive`);dropCache('cases');toast('تمت أرشفة القضية');refresh()}catch(e){fail(e)}},
 {title:'تأكيد الأرشفة',btn:'أرشفة',cls:'primary'});
ACT.delCase=d=>confirmDlg('سيتم حذف القضية وكل ما يتبعها. هل أنت متأكد؟',async()=>{
 try{await api('DELETE',`/api/cases/${d.id}`);dropCache('cases');toast('تم حذف القضية');go('cases')}catch(e){fail(e)}});
/* ===== case detail: loading ===== */
let caseJudgments=[];  // judgments of the open case, for the deadline drawers
async function loadCase(id){
 const k=`/api/cases/${id}`,m=`/api/matters/${id}`;
 const [c,stages,opps,ses,procs,reqs,tasks,atts]=await Promise.all([api('GET',k),api('GET',k+'/stages'),api('GET',k+'/opponents'),api('GET',k+'/sessions'),
  api('GET',m+'/procedures'),api('GET',m+'/required'),api('GET',m+'/tasks',{query:{kind:'work'}}),api('GET',m+'/attachments'),loadDirectory()]);
 return {c,stages,opps,ses,procs,reqs,tasks,atts};
}
const loadJudgments=async stages=>(await Promise.all(stages.map(s=>api('GET',`/api/stages/${s.id}/judgments`)))).flat();
/* the extra data only one tab needs */
const CASE_EXTRA={
 overview:async d=>({fin:await api('GET',`/api/matters/${d.c.id}/finance`)}),
 finance:async d=>{const m=`/api/matters/${d.c.id}`;
  const [fin,exps,inst,invs]=await Promise.all([api('GET',m+'/finance'),api('GET',m+'/expenses'),api('GET',m+'/fee-installments'),api('GET','/api/invoices',{query:{matter_id:d.c.id,limit:200}})]);
  return {fin,exps,inst,invs}},
 stages:async d=>{const [mcl,mlw]=await Promise.all([api('GET',`/api/matters/${d.c.id}/clients`),api('GET',`/api/matters/${d.c.id}/lawyers`),loadClients()]);return {mcl,mlw}},
 judgments:async d=>({jud:await loadJudgments(d.stages)}),
 deadlines:async d=>{const [jud,dls]=await Promise.all([loadJudgments(d.stages),api('GET',`/api/matters/${d.c.id}/deadlines`)]);return {jud,dls}},
 history:async d=>({hist:await api('GET',`/api/matters/${d.c.id}/history`,{query:{limit:100}})}),
};
/* ===== case detail: tabs ===== */
const stageTitle=st=>`${esc(lbl('StageLevel',st.level))}${st.court?' · '+esc(lbl('Court',st.court)):''}`;
const nextSessionOf=d=>d.ses.find(s=>s.id===d.c.next_session?.id);
const tasksDone=d=>d.tasks.filter(t=>t.status==='done').length;
function caseInfoCard(d){
 const c=d.c,cur=c.current_stage,first=d.stages.find(s=>s.level==='first_instance'),pc=c.principal_client;
 const later=cur&&cur.level!=='first_instance'&&cur.case_no?` <span class="muted">رقم الدعوى في هذه المرحلة:</span> ${bdi(cur.case_no)}`:'';
 return card('بيانات الدعوى',dl([['الموكل',pc?`<a data-go="client-${pc.id}">${esc(pc.name)}</a>`:''],['الخصم',esc(opponentNames(d.opps))],
  ['رقم الدعوى في المحكمة',first?.case_no?bdi(first.case_no):''],['رقم القضية في المكتب',bdi(c.internal_no)],
  ['المحكمة',cur?.court?esc(lbl('Court',cur.court)):''],['نوع القضية',c.case_type?esc(lbl('CaseType',c.case_type)):''],
  ['المرحلة',cur?badge(lbl('StageLevel',cur.level))+later:''],['تاريخ رفع الدعوى',dt(c.filed_on)],['قيمة الدعوى',moneyOr(c.claim_value)],
  ['من يدفع الرسوم',c.fees_payer?esc(lbl('FeesPayer',c.fees_payer)):''],['المحامي المسؤول',esc(c.principal_lawyer?.name||'')],['ملاحظات',esc(c.notes),1]]));
}
const textList=rows=>rows.map(r=>`<div>• ${esc(r.text)}</div>`).join('');
function nextStepCard(d){
 const ns=nextSessionOf(d),missing=d.reqs.filter(r=>r.status!=='received'),late=d.tasks.filter(t=>t.status!=='done'&&isLate(t.due_on));
 const session=ns?`<div class="callout info"><h4>الجلسة القادمة</h4><div class="bold">${dt(localDate(ns.scheduled_at))} · <bdi class="num">${localTime(ns.scheduled_at)}</bdi> (${rel(localDate(ns.scheduled_at))})</div><div class="small">${esc(ns.notes||'')}</div></div>`:'<div class="callout"><h4>الجلسة القادمة</h4>لا توجد جلسة مجدولة</div>';
 return card('الخطوة التالية',`<div class="stack">${session}
 ${missing.length?`<div class="callout warn"><h4>بيّنات مطلوبة لم تُستكمل (${missing.length})</h4>${textList(missing.slice(0,3))}</div>`:''}${late.length?`<div class="callout warn"><h4>مهام متأخرة</h4>${textList(late)}</div>`:''}</div>`);
}
function caseOverviewTab(d){
 const f=d.fin;
 const summary=card('الملخص المالي',dl([['الأتعاب',moneyOr(f.agreed_fee)],['المدفوع من الأتعاب',money(f.fee_paid)],['الرسوم المقدّرة',moneyOr(d.c.estimated_fees)],['المصاريف',money(f.expenses)],['المفوتر / المسدَّد',`${money(f.invoiced)} / ${money(f.invoice_paid)}`]]));
 return `<div class="grid g23"><div class="stack">${caseInfoCard(d)}</div><div class="stack">${nextStepCard(d)}${summary}</div></div>`;
}
function stageCard(d,st){
 const info=dl([['رقم الدعوى',st.case_no?bdi(st.case_no):''],['تاريخ البدء',dt(st.started_on)],['تاريخ الانتهاء',dt(st.ended_on)],['الحالة',badge(lbl('StageStatus',st.status),st.status==='ongoing'?'info':'neutral')]]);
 const actions=`<button class="btn primary sm" data-act="newSession" data-stage="${st.id}" data-case="${d.c.id}">${icon('plus',14)} جلسة</button>${itemBtns('stages',st.id,'editStage')}`;
 return card(stageTitle(st),`${info}<div style="margin-top:12px">${sessionTable(d.ses.filter(s=>s.stage_id===st.id),{emptyText:'لا توجد جلسات في هذه المرحلة'})}</div>`,{actions});
}
const oppRow=o=>`<div class="row"><div class="grow"><div class="bold">${esc(o.name)}</div><div class="small muted">${esc([o.address,o.notes].filter(Boolean).join(' · '))}</div></div>${itemBtns('opponents',o.id)}</div>`;
function caseStagesTab(d){
 const id=d.c.id,cur=d.c.current_stage;
 const opponents=linkCard('الخصوم',d.opps.map(oppRow),'لا يوجد خصوم',inl('itemAdd',[{k:'name',l:'اسم الخصم',req:1,wide:1},{k:'address',l:'العنوان'}],itemAttrs('opponents',id),'إضافة'));
 return `<div class="row between" style="margin-bottom:12px"><h3>مراحل الدعوى</h3><button class="btn primary sm" data-act="newStage" data-id="${id}" data-prev="${cur?.id||''}">${icon('plus',14)} مرحلة جديدة</button></div>
 <div class="stack">${d.stages.length?d.stages.map(st=>stageCard(d,st)).join(''):card('',empty('لا توجد مراحل. أضف المرحلة الأولى للدعوى.','scale'))}</div>
 <div class="grid g3" style="margin-top:16px">${opponents}${peopleCards(id,d.mcl,d.mlw)}</div>`;
}
const caseSessionsTab=d=>card('جلسات القضية',sessionTable(d.ses,{emptyText:'لا توجد جلسات لهذه القضية'}),{pad:false,actions:`<button class="btn primary sm" data-act="newSession" data-case="${d.c.id}">${icon('plus',14)} جلسة جديدة</button>`});
const JUD_COLS=[{h:'النوع',f:j=>badge(lbl('JudgmentKind',j.kind))},{h:'تاريخ الصدور',f:j=>dt(j.issued_on)},{h:'النتيجة',f:j=>esc(j.result||'—')},
 {h:'تاريخ التبليغ',f:j=>dt(j.notified_on)},{h:'النسخة',f:j=>attLink(j.copy_attachment_id,'النسخة')||'<span class="faint">—</span>'},{h:'',f:j=>itemBtns('judgments',j.id)}];
function judgmentCard(d,st){
 const form=inl('itemAdd',[{k:'kind',l:'النوع',type:'select',opts:()=>opts('JudgmentKind'),req:1},{k:'issued_on',l:'تاريخ الصدور',type:'date',req:1,def:today()},{k:'result',l:'النتيجة / المنطوق',wide:1},{k:'notified_on',l:'تاريخ التبليغ',type:'date'},{k:'file',l:'نسخة الحكم (ملف)',type:'file',accept:'.pdf,image/*'}],
  `${itemAttrs('judgments',st.id)} data-matter="${d.c.id}" data-file-field="copy_attachment_id"`,'إضافة');
 return card(stageTitle(st),table(JUD_COLS,d.jud.filter(j=>j.stage_id===st.id),{emptyText:'لا توجد أحكام أو قرارات في هذه المرحلة'})+form,{pad:false});
}
const caseJudgmentsTab=d=>d.stages.length?`<div class="stack">${d.stages.map(st=>judgmentCard(d,st)).join('')}</div>`:card('',empty('أضف مرحلة أولاً من تبويب المراحل والأطراف','scale'));
const DEADLINE_CLS={calculated:'warn',verified:'ok',closed:'neutral'};
const deadlineButtons=x=>x.status==='closed'?'':`<button class="btn ghost sm" data-act="verifyDeadline" data-id="${x.id}">اعتماد</button><button class="btn ghost sm" data-act="closeDeadline" data-id="${x.id}">إغلاق</button>`;
const DL_COLS=[{h:'النوع',f:x=>esc(lbl('DeadlineKind',x.kind))},
 {h:'الحدث',f:x=>`${esc(x.trigger_event||'—')}<div class="small muted">${esc(x.affected_party||'')}</div>`},
 {h:'البداية',f:x=>`${dt(x.starts_on)}<div class="small muted">${x.duration_days?esc(x.duration_days)+' يوم':''}</div>`},
 {h:'الموعد',f:x=>`${dueTag(x.due_on,x.status==='closed')}<div class="small muted">${x.approved_on?'معتمد':x.calculated_on?'محسوب':''}</div>`},
 {h:'الحالة',f:x=>badge(lbl('DeadlineStatus',x.status),DEADLINE_CLS[x.status])},
 {h:'الأساس القانوني',f:x=>esc(x.legal_basis||''),cls:'hide-m'},
 {h:'',f:x=>itemBtns('deadlines',x.id,'itemEdit',deadlineButtons(x))}];
const caseDeadlinesTab=d=>card('المواعيد القانونية',table(DL_COLS,d.dls,{emptyText:'لا توجد مواعيد قانونية'}),{pad:false,actions:`<button class="btn primary sm" data-act="newDeadline" data-id="${d.c.id}">${icon('plus',14)} موعد جديد</button>`})+
 '<p class="small muted" style="margin-top:8px">يحسب النظام الموعد من تاريخ البدء والمدة، ويعتمده المحامي بزر «اعتماد».</p>';
function caseProceduresTab(d){
 const id=d.c.id,stageChoices=[['','—'],...d.stages.map(s=>[s.id,stageLabel(s)])];
 const addProcedure=inl('itemAdd',[{k:'text',l:'الإجراء',req:1,wide:1},{k:'done_on',l:'التاريخ',type:'date',def:today(),req:1},{k:'stage_id',l:'المرحلة',type:'select',opts:stageChoices,def:d.c.current_stage?.id||''}],itemAttrs('procedures',id));
 const addRequired=inl('itemAdd',[{k:'text',l:'البيّنة / المستند',req:1,wide:1},{k:'due_on',l:'آخر موعد',type:'date'}],itemAttrs('required',id));
 return `<div class="grid g2"><div>${card('الإجراءات التي وصلت إليها الدعوى',procList(d.procs))}</div><div>${card('البيانات والبينات المطلوب تقديمها',reqList(d.reqs))}</div></div>
 <div class="grid g2" style="margin-top:16px">${card('إضافة إجراء',addProcedure,{pad:false})}${card('إضافة بينة مطلوبة',addRequired,{pad:false})}</div>`;
}
const taskRow=t=>{const done=t.status==='done';return `<div class="check ${done?'done':''}"><input type="checkbox" ${done?'checked':''} data-act="itemToggle" data-sub="tasks" data-sid="${t.id}"><div class="grow"><div class="ttl">${esc(t.text)}</div><div class="small muted">المسؤول: ${esc(userName(t.assignee_id))}</div></div><div>${dueTag(t.due_on,done)}</div>${itemBtns('tasks',t.id)}</div>`};
function casePlanTab(d){
 const n=d.tasks.length;
 const form=inl('itemAdd',[{k:'text',l:'مهمة جديدة',req:1,wide:1},{k:'assignee_id',l:'المسؤول',type:'select',opts:()=>userOpts(),def:d.c.principal_lawyer?.id||''},{k:'due_on',l:'الموعد',type:'date'}],`${itemAttrs('tasks',d.c.id)} data-kind="work"`);
 return `<section class="card"><div class="ch"><h3>خطة العمل</h3><div style="width:200px">${progress(n?tasksDone(d)/n*100:0)}</div></div><div class="cb">${n?`<div class="list">${d.tasks.map(taskRow).join('')}</div>`:empty('لا توجد مهام في خطة العمل','check')}</div>${form}</section>`;
}
const stripItem=(l,v)=>`<div><div class="l">${l}</div><div class="v">${v}</div></div>`;
function caseFinanceTab(d){
 const f=d.fin,id=d.c.id;
 const paidFees=num(f.paid_fees)>0?`<div class="small muted">رسوم مدفوعة ${money(f.paid_fees)}</div>`:'';
 const strip=`<div class="strip">${stripItem('الأتعاب',moneyOr(f.agreed_fee))}${stripItem('المدفوع من الأتعاب',money(f.fee_paid))}${stripItem('الرسوم المقدّرة',moneyOr(d.c.estimated_fees))}${stripItem('المصاريف',money(f.expenses)+paidFees)}${stripItem('الفواتير المسددة',`${money(f.invoice_paid)} / ${money(f.invoiced)}`)}</div>`;
 const addExpense=inl('itemAdd',[{k:'description',l:'بيان المصروف',req:1,wide:1},{k:'kind',l:'النوع',type:'select',opts:()=>opts('ExpenseKind'),def:'expense'},{k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'spent_on',l:'التاريخ',type:'date',def:today()},{k:'file',l:'السند (اختياري)',type:'file',accept:'.pdf,image/*'}],`${itemAttrs('expenses',id)} data-matter="${id}" data-file-field="voucher_attachment_id"`);
 const newInvoice=PAGES.invoice?`<button class="btn primary sm" data-act="newInvoice" data-matter="${id}">${icon('plus',14)} فاتورة جديدة</button>`:'';
 return strip+`<div class="stack">${card('مصاريف القضية',table(matterExpCols,d.exps,{emptyText:'لا توجد مصاريف مسجلة على هذه القضية'})+addExpense,{pad:false})}${installmentsCard(id,d.inst)}${card('فواتير القضية',invoiceTable(d.invs),{pad:false,actions:newInvoice})}</div>`;
}
const CASE_BODY={overview:caseOverviewTab,stages:caseStagesTab,sessions:caseSessionsTab,judgments:caseJudgmentsTab,deadlines:caseDeadlinesTab,
 procedures:caseProceduresTab,plan:casePlanTab,finance:caseFinanceTab,
 files:d=>filesCard('مرفقات القضية',`/api/matters/${d.c.id}/attachments`,d.atts,'لا توجد مرفقات. أرفق لوائح وبينات ومحاضر ووكالات القضية.'),
 history:d=>historyCard(d.hist)};
function caseHead(d){
 const c=d.c,cur=c.current_stage,btn=(act,cls,label)=>`<button class="btn ${cls}" data-act="${act}" data-id="${c.id}">${label}</button>`;
 return head({crumbs:[{t:'القضايا',go:'cases'},{t:c.title}],title:esc(c.title),
  sub:`${statusBadge(c.status)} ${cur?badge(lbl('StageLevel',cur.level)):''} ${archivedBadge(c)} <span class="muted">· ${esc(c.principal_client?.name||'—')} ضد ${esc(opponentNames(d.opps))}</span>`,
  actions:btn('editCase','',icon('edit',16)+' تعديل')+(c.archived_at?'':btn('archiveCase','','أرشفة'))+btn('delCase','danger',icon('trash',16)+' حذف')});
}
function caseStrip(d){
 const c=d.c,cur=c.current_stage,first=d.stages.find(s=>s.level==='first_instance'),ns=nextSessionOf(d);
 return `<div class="strip">${stripItem('رقم الدعوى (المحكمة)',bdi(cur?.case_no||first?.case_no))}${stripItem('رقم القضية (المكتب)',bdi(c.internal_no))}${stripItem('المحكمة',cur?.court?esc(lbl('Court',cur.court)):'—')}${stripItem('المحامي',esc(c.principal_lawyer?.name||'—'))}${stripItem('الجلسة القادمة',ns?dt(localDate(ns.scheduled_at)):'—')}</div>`;
}
const caseTabs=(d,tab)=>tabsBar('case',[['overview','نظرة عامة'],['stages','المراحل والأطراف',d.stages.length],['sessions','الجلسات',d.ses.length],['judgments','الأحكام'],['deadlines','المواعيد القانونية'],['procedures','الإجراءات والبينات',d.procs.length],['plan','خطة العمل',`${tasksDone(d)}/${d.tasks.length}`],['finance','المالية'],['files','المرفقات',d.atts.length],['history','السجل']],tab);
PAGES.case=async id=>{
 let d;
 try{d=await loadCase(id)}catch(e){if(isMissing(e))return notFound('القضية غير موجودة','cases','العودة للقضايا');throw e}
 const tab=CASE_BODY[ui.tab.case]?ui.tab.case:'overview';
 Object.assign(d,await CASE_EXTRA[tab]?.(d));
 keep(d.c,d.stages,d.opps,d.ses,d.procs,d.reqs,d.tasks,d.atts,d.exps||[],d.inst||[],d.jud||[],d.dls||[]);
 caseJudgments=d.jud||[];
 return caseHead(d)+caseStrip(d)+caseTabs(d,tab)+CASE_BODY[tab](d);
};
CONNECTED.add('case');
/* ===== stages ===== */
SCH.stage=[{k:'level',l:'المرحلة',type:'select',opts:()=>opts('StageLevel'),req:1},{k:'court',l:'المحكمة',type:'select',opts:()=>optsBlank('Court')},
 {k:'case_no',l:'رقم الدعوى في هذه المرحلة'},{k:'started_on',l:'تاريخ البدء',type:'date'},{k:'ended_on',l:'تاريخ الانتهاء',type:'date'},
 {k:'status',l:'الحالة',type:'select',opts:()=>opts('StageStatus')}];
const NEXT_LEVEL={first_instance:'appeal',appeal:'cassation'};
ACT.newStage=d=>{
 const fields=SCH.stage.concat(d.prev?[{k:'end_previous',l:'إنهاء المرحلة الحالية',type:'select',opts:[['1','نعم'],['','لا']]}]:[]);
 const level=NEXT_LEVEL[ROWS.get(d.prev)?.level]||'first_instance';
 openDrawer('مرحلة جديدة','saveStage',fields,{level,status:'ongoing',started_on:today(),end_previous:'1'},`data-case="${d.id}" data-prev="${d.prev}"`)};
ACT.editStage=d=>openDrawer('تعديل المرحلة','saveStage',SCH.stage,ROWS.get(d.id),`data-id="${d.id}"`);
FORM.saveStage=async(v,d,f)=>{busy(f,true);
 try{
  const b=pick(clean(v),SCH.stage.map(x=>x.k));
  if(d.id)await api('PATCH',`/api/stages/${d.id}`,{body:b});
  else{
   await api('POST',`/api/cases/${d.case}/stages`,{body:{...b,previous_stage_id:d.prev||null}});
   if(d.prev&&v.end_previous==='1')await api('PATCH',`/api/stages/${d.prev}`,{body:{status:'ended',ended_on:b.started_on||today()}});
  }
  dropCache('cases');toast('تم حفظ المرحلة');closeOverlay();refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
/* ===== legal deadlines ===== */
function deadlineFields(){
 const judgments=()=>[['','—'],...caseJudgments.map(j=>[j.id,`${lbl('JudgmentKind',j.kind)} ${j.issued_on}`])];
 return [{k:'kind',l:'النوع',type:'select',opts:()=>opts('DeadlineKind'),req:1},{k:'judgment_id',l:'الحكم المرتبط',type:'select',opts:judgments},
  {k:'trigger_event',l:'الحدث المُنشئ للموعد',full:1,ph:'مثال: تبليغ الحكم'},{k:'affected_party',l:'الطرف المعني'},{k:'starts_on',l:'تاريخ البدء',type:'date'},
  {k:'duration_days',l:'المدة بالأيام',type:'number'},{k:'legal_basis',l:'الأساس القانوني',type:'textarea',full:1}];
}
ACT.newDeadline=d=>openDrawer('موعد قانوني جديد','itemAdd',deadlineFields(),{kind:'appeal'},itemAttrs('deadlines',d.id));
ACT.verifyDeadline=d=>openDrawer('اعتماد الموعد','verifyDeadline',[{k:'approved_on',l:'التاريخ المعتمد',type:'date',req:1},{k:'change_reason',l:'سبب التغيير (إذا اختلف عن المحسوب)',type:'textarea',full:1}],
 {approved_on:ROWS.get(d.id).calculated_on||today()},`data-id="${d.id}"`);
FORM.verifyDeadline=async(v,d,f)=>{busy(f,true);
 try{await api('POST',`/api/deadlines/${d.id}/verify`,{body:{approved_on:v.approved_on,change_reason:v.change_reason.trim()||null}});toast('تم اعتماد الموعد');closeOverlay();refresh()}
 catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.closeDeadline=d=>confirmDlg('إغلاق هذا الموعد؟',async()=>{
 try{await api('PATCH',`/api/deadlines/${d.id}`,{body:{status:'closed'}});toast('تم إغلاق الموعد');refresh()}catch(e){fail(e)}},
 {title:'تأكيد',btn:'إغلاق',cls:'primary'});
/* still used by the demo invoices page */
const invBadge=i=>i.paid>=i.amount?badge('مسدّدة','ok'):i.paid>0?badge('مسدّدة جزئياً','warn'):badge('غير مسدّدة','bad');
