'use strict';
/* ===== schemas ===== */
const SCH={};  // drawer form schemas, filled below and by the other pages
/* ===== shared by the file pages (cases, enforcement files, office files) ===== */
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
const itemAttrs=(sub,id)=>`data-sub="${sub}" data-id="${esc(id)}"`;
const itemBtns=(sub,id,editAct='itemEdit',extra='')=>`<div class="rowact">${extra}<button class="btn ghost icon" title="تعديل" data-act="${editAct}" data-sub="${sub}" data-sid="${esc(id)}" data-id="${esc(id)}">${icon('edit',16)}</button><button class="btn ghost icon" title="حذف" data-act="itemDel" data-sub="${sub}" data-sid="${esc(id)}">${icon('trash',16)}</button></div>`;
/* a form with data-file-field uploads its file first, then sends the attachment id */
FORM.itemAdd=async(v,d,f)=>{busy(f,true);
 try{
  const body=clean(v);
  if(d.kind)body.kind=d.kind;
  if(d.fileField&&v.file instanceof File&&v.file.size)body[d.fileField]=(await upload(`/api/matters/${d.matter}/attachments`,v.file)).id;
  await api('POST',ITEM[d.sub].add(d.id),{body});
  say('تمت الإضافة');closeOverlay();refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
/* what a delete confirmation calls a sub-item */
const on=date=>date?' بتاريخ '+fmtDate(date):'';
const ITEM_NAMES={stages:x=>'مرحلة '+lbl('StageLevel',x.level),judgments:x=>lbl('JudgmentKind',x.kind)+on(x.issued_on),
 deadlines:x=>lbl('DeadlineKind',x.kind)+on(x.due_on),installments:x=>'قسط '+money(x.amount)+on(x.due_on),
 payments:x=>'دفعة '+money(x.amount)+on(x.paid_on),handovers:x=>'تسليم '+money(x.amount)+on(x.handed_on)};
const itemName=(sub,x)=>x&&(ITEM_NAMES[sub]?ITEM_NAMES[sub](x):x.text||x.name||x.description);
const delQuestion=(name,fallback='حذف هذا العنصر؟')=>name?`حذف «${name}»؟`:fallback;
ACT.itemDel=d=>confirmDlg(delQuestion(itemName(d.sub,ROWS.get(d.sid))),async()=>{
 try{await api('DELETE',ITEM[d.sub].one(d.sid));say('تم الحذف');dropCache('cases');refresh()}catch(e){fail(e)}});
ACT.itemToggle=async(d,el)=>{
 try{await api('PATCH',ITEM[d.sub].one(d.sid),{body:ITEM[d.sub].toggle(el.checked)});refresh()}
 catch(e){el.checked=!el.checked;fail(e)}};
ACT.itemEdit=async d=>{const it=ITEM[d.sub];
 try{await it.load?.()}catch(e){return fail(e)}
 openDrawer(it.title,'itemSave',it.sch(),ROWS.get(d.sid),`data-sub="${esc(d.sub)}" data-sid="${esc(d.sid)}"`)};
FORM.itemSave=async(v,d,f)=>{busy(f,true);
 try{
  const it=ITEM[d.sub];
  await api('PATCH',it.one(d.sid),{body:pick(clean(v),it.sch().map(x=>x.k))});
  say('تم الحفظ');closeOverlay();refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
/* list renderers */
const procList=rows=>rows.length?`<div class="list">${rows.map(p=>`<div class="row"><div class="grow"><div class="bold">${esc(p.text)}</div><div class="muted">${dt(p.done_on)}</div></div>${itemBtns('procedures',p.id)}</div>`).join('')}</div>`:empty('لا توجد إجراءات مسجلة بعد');
/* the ticked box is the status */
const checkRow=(sub,id,on,text,small,due='')=>`<div class="check ${on?'done':''}"><input type="checkbox" ${on?'checked':''} data-act="itemToggle" data-sub="${sub}" data-sid="${esc(id)}"><div class="grow"><div class="cell-title">${esc(text)}</div><div class="muted">${small}</div></div>${due}${itemBtns(sub,id)}</div>`;
const reqRow=r=>{const got=r.status==='received';return checkRow('required',r.id,got,r.text,got&&r.received_on?'استُلم '+dt(r.received_on):'',`<div>${dueTag(r.due_on,got)}</div>`)};
const reqList=rows=>rows.length?`<div class="list">${rows.map(reqRow).join('')}</div>`:empty('لا توجد عناصر');
const matterExpCols=[{h:'التاريخ',f:x=>dt(x.spent_on)},{h:'النوع',f:x=>esc(lbl('ExpenseKind',x.kind))},
 {h:'البيان',f:x=>`${esc(x.description)}<div class="muted">${esc(x.category_name||'')}</div>`},
 {h:'المبلغ',cls:'n',f:x=>money(x.amount)},{h:'السند',f:x=>attLink(x.voucher_attachment_id,'السند')||dash},
 {h:'',f:x=>itemBtns('expenses',x.id)}];
const INSTALLMENT_COLS=[{h:'المبلغ',cls:'n',f:x=>money(x.amount)},{h:'الاستحقاق',f:x=>dueTag(x.due_on,x.payment_status==='paid')},
 {h:'المسدَّد',cls:'n',f:x=>money(x.paid)},{h:'المتبقي',cls:'n',f:x=>money(x.remaining)},
 {h:'الحالة',f:x=>x.overdue?badge('متأخر','bad')+' '+esc(lbl('PaymentStatus',x.payment_status)):payBadge(x.payment_status)},
 {h:'الفاتورة',f:x=>x.invoice_number?bdi(x.invoice_number):dash},{h:'',f:x=>itemBtns('installments',x.id)}];
const installmentsCard=(matterId,rows)=>card('أقساط الأتعاب',table(INSTALLMENT_COLS,rows,{emptyText:'لا توجد أقساط'})+
 inl('itemAdd',[{k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'due_on',l:'تاريخ الاستحقاق',type:'date'}],itemAttrs('installments',matterId),'إضافة قسط'),{pad:false});
const INVOICE_COLS=[{h:'التاريخ',f:i=>dt(i.issued_on)},{h:'الرقم',f:i=>`<bdi class="num">${esc(i.number)}</bdi>`},
 {h:'القيمة',cls:'n',f:i=>money(i.total)},{h:'المسدَّد',cls:'n',f:i=>money(i.paid)},{h:'المتبقي',cls:'n',f:i=>money(i.remaining)},{h:'الحالة',f:i=>invoiceBadge(i)}];
const invoiceTable=rows=>table(INVOICE_COLS,rows,{go:i=>'invoice-'+i.id,emptyText:'لا توجد فواتير'});
/* clients and lawyers linked to a file */
const clientLinkRow=(matterId,x)=>`<div class="row"><div class="grow"><a class="bold" data-go="client-${esc(x.client_id)}">${esc(x.client_name)}</a><div class="muted">${x.is_principal?'رئيسي':'غير رئيسي'}</div></div>${x.is_principal?'':`<button class="btn ghost sm" data-act="principalClient" data-id="${esc(matterId)}" data-client="${esc(x.client_id)}">جعله الرئيسي</button>`}<button class="btn ghost icon" title="إزالة" data-act="removeMatterClient" data-id="${esc(matterId)}" data-client="${esc(x.client_id)}">${icon('trash',16)}</button></div>`;
const lawyerLinkRow=(matterId,x)=>`<div class="row"><div class="grow"><span class="who bold">${esc(x.user_name)}</span><div class="muted">${esc(lbl('LawyerRole',x.role))}</div></div><button class="btn ghost sm" data-act="lawyerRole" data-id="${esc(matterId)}" data-user="${esc(x.user_id)}" data-role="${esc(x.role)}">${x.role==='principal'?'جعله مساعداً':'جعله رئيسياً'}</button><button class="btn ghost icon" title="إزالة" data-act="removeMatterLawyer" data-id="${esc(matterId)}" data-user="${esc(x.user_id)}">${icon('trash',16)}</button></div>`;
const linkCard=(title,rows,emptyText,form)=>card(title,`<div class="cb">${rows.length?`<div class="list">${rows.join('')}</div>`:empty(emptyText)}</div>${form}`,{pad:false});
const peopleCards=(matterId,clients,lawyers)=>
 linkCard('الموكلون',clients.map(x=>clientLinkRow(matterId,x)),'لا يوجد موكلون',
  inl('addMatterClient',[{k:'client_id',l:'الموكل',type:'select',opts:()=>clientOpts('اختر'),req:1,wide:1},{k:'is_principal',l:'رئيسي؟',type:'select',opts:[['','لا'],['1','نعم']]}],`data-id="${esc(matterId)}"`,'ربط الموكل'))+
 linkCard('المحامون',lawyers.map(x=>lawyerLinkRow(matterId,x)),'لا يوجد محامون',
  inl('addMatterLawyer',[{k:'user_id',l:'المحامي',type:'select',opts:()=>userOpts('اختر'),req:1,wide:1},{k:'role',l:'الدور',type:'select',opts:()=>opts('LawyerRole'),def:'assistant'}],`data-id="${esc(matterId)}"`,'إضافة المحامي'));
/* one change to the people of a file: send it, say so, reload */
async function changePeople(method,path,body,message,form){busy(form,true);
 try{await api(method,path,{body});say(message);dropCache('cases');refresh()}catch(e){fail(e)}
 finally{busy(form,false)}}
const rowName=btn=>btn?.closest('.row')?.querySelector('.grow a,.who')?.textContent.trim()||'';
const confirmRemove=(msg,path)=>confirmDlg(msg,()=>changePeople('DELETE',path,undefined,'تمت الإزالة'),{title:'إزالة من الملف',btn:'إزالة'});
FORM.addMatterClient=(v,d,f)=>changePeople('POST',`/api/matters/${d.id}/clients`,{client_id:v.client_id,is_principal:v.is_principal==='1'},'تم ربط الموكل',f);
ACT.principalClient=d=>changePeople('POST',`/api/matters/${d.id}/clients/${d.client}/principal`,undefined,'تم تعيين الموكل الرئيسي');
ACT.removeMatterClient=(d,btn)=>confirmRemove(`إزالة الموكل «${rowName(btn)}» من الملف؟`,`/api/matters/${d.id}/clients/${d.client}`);
FORM.addMatterLawyer=(v,d,f)=>changePeople('POST',`/api/matters/${d.id}/lawyers`,{user_id:v.user_id,role:v.role},'تمت إضافة المحامي',f);
ACT.lawyerRole=d=>changePeople('PATCH',`/api/matters/${d.id}/lawyers/${d.user}`,{role:d.role==='principal'?'assistant':'principal'},'تم تغيير الدور');
ACT.removeMatterLawyer=(d,btn)=>confirmRemove(`إزالة المحامي «${rowName(btn)}» من الملف؟`,`/api/matters/${d.id}/lawyers/${d.user}`);
/* history of a file */
const AUDIT_SKIP=new Set(['id','office_id','created_at','updated_at','created_by','updated_by','deleted_at','password_hash']);
/* field names and fixed-list values in Arabic, from GET /api/meta "fields" (falls back to the raw name) */
const auditField=(t,k)=>META.fields?.[t]?.[k];
/* details of login events, which are not fields of a table */
const EVENT_KEYS={reason:'السبب',ip_address:'عنوان IP',user_agent:'المتصفح أو الجهاز',password_changed:'تغيير كلمة المرور',password_reset:'إعادة تعيين كلمة المرور'};
const EVENT_REASONS={wrong_password:'كلمة مرور خاطئة',wrong_current_password:'كلمة المرور الحالية خاطئة',locked:'الحساب مقفل مؤقتاً',inactive:'الحساب أو المكتب موقوف'};
const auditKey=(t,k)=>auditField(t,k)?.label||EVENT_KEYS[k]||k;
/* id -> name, from what is already loaded (users, clients, cases, the page's rows) and the log rows themselves */
function auditNames(rows){
 const names=new Map(),add=(id,name)=>{if(id&&name&&!names.has(String(id)))names.set(String(id),name)};
 const label=x=>x.name||x.title||x.text||x.description||x.number;
 for(const x of [...(CACHE.users||[]),...(CACHE.directory||[]),...(CACHE.clients||[]),...(CACHE.cases||[]),...ROWS.values()])add(x.id,label(x));
 for(const r of rows){add(r.user_id,r.user_name);add(r.record_id,label({...r.before,...r.after}))}
 return names;
}
/* the text of a value; null for an id whose name is not known */
function auditVal(t,k,x,names){
 if(x===null||x===undefined||x==='')return '—';
 const e=auditField(t,k)?.enum;if(e&&typeof x==='string')return lbl(e,x);
 if(k==='reason'&&EVENT_REASONS[x])return EVENT_REASONS[x];
 if(typeof x==='boolean')return x?'نعم':'لا';
 if(typeof x==='string'){
  if(UUID_RE.test(x))return names.get(x)?.slice(0,80)??null;
  if(/^\d{4}-\d{2}-\d{2}$/.test(x))return fmtDate(x);
  if(/^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}/.test(x)){const iso=/(Z|[+-]\d{2}:?\d{2})$/.test(x)?x:x+'Z';
   return `\u2066${fmtDate(localDate(iso))} ${localTime(iso)}\u2069`}
 }
 return (typeof x==='object'?JSON.stringify(x):String(x)).slice(0,80);
}
function auditChanges(r,names){const b=r.before||{},a=r.after||{},t=r.table_name;
 const only=r.action==='delete'?b:a;  // a deleted row has only "before"
 const keys=[...new Set([...Object.keys(b),...Object.keys(a)])].filter(k=>!AUDIT_SKIP.has(k)&&JSON.stringify(b[k])!==JSON.stringify(a[k])
  &&(r.action==='update'||auditVal(t,k,only[k],names)!==null));
 if(!keys.length)return dash;
 const change=k=>{
  if(r.action!=='update')return esc(auditVal(t,k,only[k],names));
  const old=auditVal(t,k,b[k],names),now=auditVal(t,k,a[k],names);
  if(old===null&&now===null)return 'تغيّر';
  return `<span class="muted">من</span> ${esc(old??'غير معروف')} <span class="muted">إلى</span> ${esc(now??'غير معروف')}`};
 const line=k=>`<div><bdi>${esc(auditKey(t,k))}</bdi>: ${change(k)}</div>`;
 return keys.slice(0,6).map(line).join('')+(keys.length>6?`<div class="muted">حقول أخرى: ${keys.length-6}</div>`:'')}
const auditTable=(rows,extraCols=[],emptyText='لا توجد عمليات مسجلة')=>{const names=auditNames(rows);
 return table([{h:'الوقت',f:r=>dtTime(r.at)},{h:'المستخدم',f:r=>esc(r.user_name||'—')},{h:'العملية',f:r=>esc(lbl('AuditAction',r.action))},{h:'السجل',f:r=>esc(r.table_label||r.table_name)},{h:'التفاصيل',f:r=>auditChanges(r,names)},...extraCols],rows,{emptyText})};
const historyCard=rows=>card('سجل التعديلات',auditTable(rows),{pad:false})+'<p class="note">آخر 100 عملية على هذا الملف وكل ما يتبعه.</p>';
/* ===== dashboard ===== */
/* the tab each kind of "needs attention" item opens, per file type */
const ATTN_TAB={task:{case:'plan',office:'tasks'},upcoming_procedure:{office:'overview'},required:{case:'procedures',office:'papers'},
 deadline:{case:'deadlines'},installment:{case:'finance',office:'fees'},handover:{enforcement:'handovers'}};
function attnRow(a){
 const tab=ATTN_TAB[a.kind]?.[a.matter_type],kind=lbl('AttentionKind',a.kind);
 const text=a.kind==='handover'?`${money(a.amount)} مقبوضة ولم تُسلَّم للموكل`:a.kind==='installment'?`${a.text}: ${money(a.amount)}`:a.text;
 // the kind is left out when the first line already says it
 const sub=[a.kind==='handover'||text.includes(kind)?'':kind,`${a.matter_title} (${a.internal_no})`,a.assignee_name].filter(Boolean).join('، ');
 return `<div data-go="${esc(matterGo(a.matter_type,a.matter_id))}" ${tab?`data-tab="${tab}"`:''}><div class="grow"><div class="bold">${esc(text)}</div><div class="muted">${esc(sub)}</div></div>${a.due_on?dueTag(a.due_on):''}</div>`}
const dashStats=c=>strip([{l:'القضايا الجارية',v:c.open_cases,s:`العملاء: ${c.clients}`,go:'cases'},
 {l:'جلسات خلال 7 أيام',v:c.sessions_next_7_days,s:c.nearest_session_at?'الأقرب '+rel(localDate(c.nearest_session_at)):'لا جلسات قادمة',go:'sessions'},
 {l:'مهام متأخرة',v:c.overdue_tasks,s:'في الملفات المفتوحة',cls:c.overdue_tasks?'bad':''},
 {l:'أتعاب مستحقة',v:money(c.fees_due),s:'فواتير صادرة غير مسددة',go:'invoices'},
 {l:'مقبوض ولم يُسلَّم للموكل',v:money(c.exec_not_handed_over),s:'في القضايا التنفيذية',cls:num(c.exec_not_handed_over)?'warn':'',go:'exec'}],true);
const latestCases=rows=>table([{h:'القضية',f:c=>`<div class="cell-title">${esc(c.title)}</div><div class="muted">${esc(c.principal_client?.name||'—')}</div>`},{h:'المرحلة',f:c=>c.current_stage?esc(lbl('StageLevel',c.current_stage.level)):dash},{h:'الحالة',f:c=>statusBadge(c.status)}],rows,{go:c=>'case-'+c.id,emptyText:'لا توجد قضايا بعد'});
const upcomingSessions=rows=>rows.length?`<div class="rows">${rows.map(s=>`<div data-go="case-${esc(s.case_id)}"><div class="grow"><div class="bold">${esc(s.case_title)}</div><div class="muted">${s.court?esc(lbl('Court',s.court)):''}</div></div><div>${dueTag(localDate(s.scheduled_at))}<div class="muted"><bdi class="num">${localTime(s.scheduled_at)}</bdi></div></div></div>`).join('')}</div>`:empty('لا توجد جلسات قادمة');
PAGES.dashboard=async()=>{
 const b=await api('GET','/api/dashboard'),at=b.attention.slice(0,8),more=b.attention.length-at.length,m=b.money;
 return head({title:'لوحة التحكم'})+dashStats(b.cards)+
 `<div class="grid g23"><div class="stack">${card('يحتاج انتباهك',at.length?`<div class="rows">${at.map(attnRow).join('')}${more>0?`<div class="muted">عناصر أخرى غير معروضة: ${more}</div>`:''}</div>`:empty('لا توجد عناصر عاجلة'),{pad:false})}
 ${card('أحدث القضايا',latestCases(b.latest_cases),{actions:'<a data-go="cases">كل القضايا</a>',pad:false})}</div>
 <div class="stack">${card('الجلسات القادمة',upcomingSessions(b.upcoming_sessions),{actions:'<a data-go="sessions">كل الجلسات</a>',pad:false})}
 ${card('ملخص مالي',dl([['إجمالي الفواتير',money(m.invoiced)],['المحصّل',money(m.collected)],['المصاريف هذا الشهر',money(m.expenses_this_month)],['أتعاب ملفات المكتب غير المحصّلة',money(m.office_fees_uncollected)]]))}</div></div>`};
/* ===== cases list ===== */
Object.assign(ERR_DETAIL,{'Internal number already used':'رقم الملف في المكتب مستخدم من قبل. اكتب رقماً آخر.','Case not found':'القضية غير موجودة',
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
const opponentNames=list=>list.map(o=>o.name).join('، ');
/* "client against opponent", or the one that is known */
const versus=(client,other)=>esc([client,other].filter(Boolean).join(' ضد '))||'—';
const CASE_COLS=[
 {h:'القضية',f:c=>`<div class="cell-title">${esc(c.title)}</div><div class="muted">${versus(c.principal_client?.name,opponentNames(c.opponents))}</div>`},
 {h:'الأرقام',f:c=>`<div>المحكمة: ${bdi(c.current_stage?.case_no)}</div><div class="muted">المكتب: ${bdi(c.internal_no)}</div>`},
 {h:'المرحلة',f:c=>{const s=c.current_stage;return s?esc(lbl('StageLevel',s.level))+(s.court?`<div class="muted">${esc(lbl('Court',s.court))}</div>`:''):dash}},
 {h:'المحامي',f:c=>esc(c.principal_lawyer?.name||'—'),cls:'hide-m'},
 {h:'الجلسة القادمة',f:c=>c.next_session?dueTag(localDate(c.next_session.scheduled_at)):dash,cls:'hide-m'},
 {h:'الحالة',f:c=>statusBadge(c.status)+' '+archivedBadge(c)}];
LIST.cases=async()=>{const f=ui.f.cases,archived=f.status==='archived';
 let rows=await api('GET','/api/cases',{query:{q:f.q,status:archived?'':f.status,archived:archived?'true':'',case_type:f.type,lawyer_id:f.lawyer,limit:200}});
 if(f.stage)rows=rows.filter(c=>c.current_stage?.level===f.stage);  // the API has no stage filter
 keep(rows);return table(CASE_COLS,rows,{go:c=>'case-'+c.id,emptyText:emptyList('لا توجد قضايا مطابقة','cases')})};
const FILTER_NAMES={status:'الحالة',stage:'المرحلة',type:'نوع القضية',lawyer:'المحامي',client_id:'العميل',matter_id:'الملف',
 method:'طريقة الدفع',unallocated:'التخصيص',category_id:'التصنيف',kind:'النوع'};
const filterSelect=(page,key,options)=>`<select aria-label="${FILTER_NAMES[key]}" data-change="filter" data-p="${page}" data-key="${key}">${options.map(([v,l])=>`<option value="${esc(v)}" ${ui.f[page][key]===v?'selected':''}>${esc(l)}</option>`).join('')}</select>`;
const caseToolbar=()=>`<div class="toolbar"><input type="search" placeholder="ابحث بالعنوان أو رقم الدعوى أو الخصم أو الموكل" value="${esc(ui.f.cases.q)}" data-input="filter" data-p="cases" data-key="q">
 ${filterSelect('cases','status',[...optsBlank('MatterStatus','كل الحالات'),['archived','المؤرشفة']])}
 ${filterSelect('cases','stage',optsBlank('StageLevel','كل المراحل'))}
 ${filterSelect('cases','type',optsBlank('CaseType','كل الأنواع'))}
 ${filterSelect('cases','lawyer',userOpts('كل المحامين'))}</div>`;
PAGES.cases=async()=>{await loadDirectory();const list=await LIST.cases();
 return head({title:'القضايا',actions:`<button class="btn primary" data-act="newCase">${icon('plus',16)} قضية جديدة</button>`})+
 `<section class="card">${caseToolbar()}<div id="list">${list}</div></section>`};
INP.filter=(d,el)=>{ui.f[d.p][d.key]=el.value;refreshListSoon()};CHG.filter=(d,el)=>{ui.f[d.p][d.key]=el.value;refreshList()};
/* ===== new / edit / archive / delete case ===== */
/* field names are the API's; opponent_name, level, court and case_no are only used when creating */
const CASE_TYPE_FIELD={k:'case_type',l:'نوع القضية',type:'select',opts:()=>optsBlank('CaseType')};
const CASE_STATUS_FIELD={k:'status',l:'الحالة',type:'select',opts:()=>opts('MatterStatus')};
const CASE_MONEY_FIELDS=[{k:'agreed_fee',l:'مبلغ الأتعاب (₪)',type:'number'},{k:'estimated_fees',l:'الرسوم المقدّرة (₪)',type:'number'},{k:'claim_value',l:'قيمة الدعوى (₪)',type:'number'},{k:'fees_payer',l:'من يدفع الرسوم',type:'select',opts:()=>optsBlank('FeesPayer')},{k:'notes',l:'ملاحظات',type:'textarea',full:1}];
const CASE_NAME_FIELDS=[{k:'title',l:'عنوان القضية',req:1,full:1},{k:'internal_no',l:'رقم القضية في المكتب',req:1,ph:'مثال: م-2026/012'}];
SCH.caseNew=[...CASE_NAME_FIELDS,
 {k:'client_id',l:'الموكل',type:'select',opts:()=>clientOpts('اختر'),req:1},{k:'opponent_name',l:'اسم الخصم'},
 {k:'lawyer_id',l:'المحامي المسؤول',type:'select',opts:()=>userOpts()},CASE_TYPE_FIELD,
 {k:'level',l:'المرحلة الحالية',type:'select',opts:()=>opts('StageLevel'),req:1,def:'first_instance'},
 {k:'court',l:'المحكمة',type:'select',opts:()=>optsBlank('Court')},{k:'case_no',l:'رقم الدعوى في المحكمة'},
 {k:'filed_on',l:'تاريخ رفع الدعوى',type:'date'},CASE_STATUS_FIELD,...CASE_MONEY_FIELDS];
SCH.caseEdit=[...CASE_NAME_FIELDS,CASE_TYPE_FIELD,{k:'filed_on',l:'تاريخ رفع الدعوى',type:'date'},CASE_STATUS_FIELD,
 {k:'opened_on',l:'تاريخ فتح الملف',type:'date'},{k:'closed_on',l:'تاريخ الإغلاق',type:'date'},{k:'close_reason',l:'سبب الإغلاق',full:1},...CASE_MONEY_FIELDS];
ACT.newCase=async()=>{
 try{await Promise.all([loadClients(),loadDirectory()])}catch(e){return fail(e)}
 openDrawer('قضية جديدة','saveCase',SCH.caseNew,{status:'open',level:'first_instance',filed_on:today(),lawyer_id:ME.id},'',{btn:'إضافة القضية'})};
ACT.editCase=d=>openDrawer('تعديل القضية','saveCase',SCH.caseEdit,ROWS.get(d.id),`data-id="${esc(d.id)}"`);
const CASE_CREATE_KEYS=['title','internal_no','status','agreed_fee','notes','case_type','filed_on','claim_value','estimated_fees','fees_payer','client_id','lawyer_id'];
/* the first stage and the opponent are separate records; a failure there keeps the case */
async function addFirstStage(id,b){
 try{
  await api('POST',`/api/cases/${id}/stages`,{body:{level:b.level,court:b.court,case_no:b.case_no,started_on:b.filed_on,status:'ongoing'}});
  if(b.opponent_name)await api('POST',`/api/cases/${id}/opponents`,{body:{name:b.opponent_name}});
 }catch(e){fail(e)}
}
FORM.saveCase=async(v,d,f)=>{busy(f,true);
 try{
  const b=clean(v);
  if(d.id){
   await api('PATCH',`/api/cases/${d.id}`,{body:pick(b,SCH.caseEdit.map(x=>x.k))});
   dropCache('cases');say('تم حفظ التعديلات');closeOverlay();refresh();
  }else{
   const c=await api('POST','/api/cases',{body:pick(b,CASE_CREATE_KEYS)});
   await addFirstStage(c.id,b);
   dropCache('cases');say('تمت إضافة القضية');closeOverlay();go('case-'+c.id);
  }
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.archiveCase=d=>confirmDlg('تبقى القضية قابلة للقراءة ولا تظهر في القوائم.',async()=>{
 try{await api('POST',`/api/cases/${d.id}/archive`);dropCache('cases');say('تمت أرشفة القضية');refresh()}catch(e){fail(e)}},
 {title:'أرشفة القضية؟',btn:'أرشفة القضية',cls:'primary'});
ACT.delCase=d=>confirmDlg(`سيتم حذف القضية «${ROWS.get(d.id)?.title||''}» وكل ما يتبعها.`,async()=>{
 try{await api('DELETE',`/api/cases/${d.id}`);dropCache('cases');say('تم حذف القضية');go('cases')}catch(e){fail(e)}});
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
 history:async d=>{const [hist]=await Promise.all([api('GET',`/api/matters/${d.c.id}/history`,{query:{limit:100}}),loadClients()]);return {hist}},
};
/* ===== case detail: tabs ===== */
const stageTitle=st=>`${esc(lbl('StageLevel',st.level))}${st.court?'، '+esc(lbl('Court',st.court)):''}`;
const nextSessionOf=d=>d.ses.find(s=>s.id===d.c.next_session?.id);
const tasksDone=d=>d.tasks.filter(t=>t.status==='done').length;
/* the strip above the tabs already shows the current number, court, lawyer and office number */
function caseInfoCard(d){
 const c=d.c,cur=c.current_stage,first=d.stages.find(s=>s.level==='first_instance'),pc=c.principal_client;
 const firstNo=first?.case_no&&cur?.case_no&&first.case_no!==cur.case_no?[['رقم الدعوى الابتدائية',bdi(first.case_no)]]:[];
 return card('بيانات الدعوى',dl([['الموكل',pc?`<a data-go="client-${esc(pc.id)}">${esc(pc.name)}</a>`:''],['الخصم',d.opps.length?esc(opponentNames(d.opps)):''],
  ...firstNo,['نوع القضية',c.case_type?esc(lbl('CaseType',c.case_type)):''],
  ['تاريخ رفع الدعوى',dt(c.filed_on)],['قيمة الدعوى',moneyOr(c.claim_value)],
  ['من يدفع الرسوم',c.fees_payer?esc(lbl('FeesPayer',c.fees_payer)):''],['ملاحظات',esc(c.notes),1]]));
}
const textList=rows=>`<ul class="plain">${rows.map(r=>`<li>${esc(r.text)}</li>`).join('')}</ul>`;
function nextStepCard(d){
 const ns=nextSessionOf(d),missing=d.reqs.filter(r=>r.status!=='received'),late=d.tasks.filter(t=>t.status!=='done'&&isLate(t.due_on));
 const when=ns&&localDate(ns.scheduled_at);
 const session=ns?`<div>${dueTag(when)} <bdi class="num">${localTime(ns.scheduled_at)}</bdi></div><div class="muted">${esc(ns.notes||'')}</div>`:'<div class="muted">لا توجد جلسة مجدولة</div>';
 return card('الخطوة التالية',`<div class="stack"><div><h3>الجلسة القادمة</h3>${session}</div>
 ${late.length?`<div><h3>مهام متأخرة (${late.length})</h3>${textList(late)}</div>`:''}${missing.length?`<div><h3>بيّنات لم تُستكمل (${missing.length})</h3>${textList(missing.slice(0,3))}</div>`:''}</div>`);
}
function caseOverviewTab(d){
 const f=d.fin;
 const summary=card('الملخص المالي',dl([['الأتعاب',moneyOr(f.agreed_fee)],['المدفوع من الأتعاب',money(f.fee_paid)],['الرسوم المقدّرة',moneyOr(d.c.estimated_fees)],['المصاريف',money(f.expenses)],['المفوتر',money(f.invoiced)],['المسدَّد من الفواتير',money(f.invoice_paid)]]));
 return `<div class="grid g23"><div class="stack">${caseInfoCard(d)}</div><div class="stack">${nextStepCard(d)}${summary}</div></div>`;
}
function stageCard(d,st){
 const info=dl([['رقم الدعوى',st.case_no?bdi(st.case_no):''],['تاريخ البدء',dt(st.started_on)],['تاريخ الانتهاء',dt(st.ended_on)],['الحالة',esc(lbl('StageStatus',st.status))]]);
 const actions=`<button class="btn sm" data-act="newSession" data-stage="${esc(st.id)}" data-case="${esc(d.c.id)}">${icon('plus',14)} جلسة جديدة</button>${itemBtns('stages',st.id,'editStage')}`;
 return card(stageTitle(st),info+sessionTable(d.ses.filter(s=>s.stage_id===st.id),{stageCol:false,emptyText:'لا توجد جلسات في هذه المرحلة'}),{actions});
}
const oppRow=o=>`<div class="row"><div class="grow"><div class="bold">${esc(o.name)}</div><div class="muted">${esc([o.address,o.notes].filter(Boolean).join('، ')||'بلا عنوان')}</div></div>${itemBtns('opponents',o.id)}</div>`;
function caseStagesTab(d){
 const id=d.c.id,cur=d.c.current_stage;
 const opponents=linkCard('الخصوم',d.opps.map(oppRow),'لا يوجد خصوم',inl('itemAdd',[{k:'name',l:'اسم الخصم',req:1,wide:1},{k:'address',l:'العنوان'}],itemAttrs('opponents',id),'إضافة خصم'));
 return `<div class="row between gap-below"><h2 class="section-title">مراحل الدعوى</h2><button class="btn sm" data-act="newStage" data-id="${esc(id)}" data-prev="${esc(cur?.id)}">${icon('plus',14)} مرحلة جديدة</button></div>
 <div class="stack">${d.stages.length?d.stages.map(st=>stageCard(d,st)).join(''):card('',empty('لا توجد مراحل. أضف المرحلة الأولى للدعوى.'))}</div>
 <div class="grid g3 gap-above">${opponents}${peopleCards(id,d.mcl,d.mlw)}</div>`;
}
const caseSessionsTab=d=>card('جلسات القضية',sessionTable(d.ses,{emptyText:'لا توجد جلسات لهذه القضية'}),{pad:false,actions:`<button class="btn sm" data-act="newSession" data-case="${esc(d.c.id)}">${icon('plus',14)} جلسة جديدة</button>`});
const JUD_COLS=[{h:'النوع',f:j=>esc(lbl('JudgmentKind',j.kind))},{h:'تاريخ الصدور',f:j=>dt(j.issued_on)},{h:'النتيجة',f:j=>j.result?esc(j.result):dash},
 {h:'تاريخ التبليغ',f:j=>dt(j.notified_on)},{h:'النسخة',f:j=>attLink(j.copy_attachment_id,'النسخة')||dash},{h:'',f:j=>itemBtns('judgments',j.id)}];
function judgmentCard(d,st){
 const form=inl('itemAdd',[{k:'kind',l:'النوع',type:'select',opts:()=>opts('JudgmentKind'),req:1},{k:'issued_on',l:'تاريخ الصدور',type:'date',req:1,def:today()},{k:'result',l:'النتيجة / المنطوق',wide:1},{k:'notified_on',l:'تاريخ التبليغ',type:'date'},{k:'file',l:'نسخة الحكم (ملف)',type:'file',accept:'.pdf,image/*'}],
  `${itemAttrs('judgments',st.id)} data-matter="${esc(d.c.id)}" data-file-field="copy_attachment_id"`,'إضافة حكم أو قرار');
 return card(stageTitle(st),table(JUD_COLS,d.jud.filter(j=>j.stage_id===st.id),{emptyText:'لا توجد أحكام أو قرارات في هذه المرحلة'})+form,{pad:false});
}
const caseJudgmentsTab=d=>d.stages.length?`<div class="stack">${d.stages.map(st=>judgmentCard(d,st)).join('')}</div>`:card('',empty('أضف مرحلة أولاً من تبويب المراحل والأطراف'));
const DEADLINE_CLS={calculated:'warn'};
const deadlineButtons=x=>x.status==='closed'?'':`<button class="btn ghost sm" data-act="verifyDeadline" data-id="${esc(x.id)}">اعتماد</button><button class="btn ghost sm" data-act="closeDeadline" data-id="${esc(x.id)}">إغلاق</button>`;
const DL_COLS=[{h:'النوع',f:x=>esc(lbl('DeadlineKind',x.kind))},
 {h:'الحدث',f:x=>`${x.trigger_event?esc(x.trigger_event):dash}<div class="muted">${esc(x.affected_party||'')}</div>`},
 {h:'البداية',f:x=>`${dt(x.starts_on)}<div class="muted">${x.duration_days?daysText(num(x.duration_days)):''}</div>`},
 {h:'الموعد',f:x=>`${dueTag(x.due_on,x.status==='closed')}<div class="muted">${x.approved_on?'معتمد':x.calculated_on?'محسوب':''}</div>`},
 {h:'الحالة',f:x=>state(lbl('DeadlineStatus',x.status),DEADLINE_CLS[x.status])},
 {h:'الأساس القانوني',f:x=>esc(x.legal_basis||''),cls:'hide-m'},
 {h:'',f:x=>itemBtns('deadlines',x.id,'itemEdit',deadlineButtons(x))}];
const caseDeadlinesTab=d=>card('المواعيد القانونية',table(DL_COLS,d.dls,{emptyText:'لا توجد مواعيد قانونية'}),{pad:false,actions:`<button class="btn sm" data-act="newDeadline" data-id="${esc(d.c.id)}">${icon('plus',14)} موعد جديد</button>`})+
 '<p class="note">يحسب النظام الموعد من تاريخ البدء والمدة، ويعتمده المحامي بزر «اعتماد».</p>';
const caseProceduresTab=d=>`<div class="grid g2">${fileProcCard('الإجراءات',d.c.id,d.procs,[{k:'stage_id',l:'المرحلة',type:'select',opts:[['','غير محددة'],...d.stages.map(s=>[s.id,stageLabel(s)])],def:d.c.current_stage?.id||''}])}${requiredCard('البينات المطلوب تقديمها',d.c.id,d.reqs,'البيّنة / المستند','إضافة بيّنة')}</div>`;
const taskRow=t=>{const done=t.status==='done';return checkRow('tasks',t.id,done,t.text,t.assignee_id?'المسؤول: '+esc(userName(t.assignee_id)):'',`<div>${dueTag(t.due_on,done)}</div>`)};
function casePlanTab(d){
 const form=inl('itemAdd',[{k:'text',l:'المهمة',req:1,wide:1},{k:'assignee_id',l:'المسؤول',type:'select',opts:()=>userOpts(),def:d.c.principal_lawyer?.id||''},{k:'due_on',l:'الموعد',type:'date'}],`${itemAttrs('tasks',d.c.id)} data-kind="work"`,'إضافة مهمة');
 return card('خطة العمل',`<div class="cb">${d.tasks.length?`<div class="list">${d.tasks.map(taskRow).join('')}</div>`:empty('لا توجد مهام في خطة العمل')}</div>${form}`,{pad:false});
}
function caseFinanceTab(d){
 const f=d.fin,id=d.c.id;
 const totals=strip([{l:'الأتعاب',v:moneyOr(f.agreed_fee)},{l:'المدفوع من الأتعاب',v:money(f.fee_paid)},{l:'الرسوم المقدّرة',v:moneyOr(d.c.estimated_fees)},
  {l:'المصاريف',v:money(f.expenses),s:num(f.paid_fees)>0?`منها رسوم مدفوعة ${money(f.paid_fees)}`:''},{l:'المسدَّد من الفواتير',v:money(f.invoice_paid),s:`من أصل ${money(f.invoiced)}`}]);
 const addExpense=inl('itemAdd',[{k:'description',l:'بيان المصروف',req:1,wide:1},{k:'kind',l:'النوع',type:'select',opts:()=>opts('ExpenseKind'),def:'expense'},{k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'spent_on',l:'التاريخ',type:'date',def:today()},{k:'file',l:'السند (اختياري)',type:'file',accept:'.pdf,image/*'}],`${itemAttrs('expenses',id)} data-matter="${esc(id)}" data-file-field="voucher_attachment_id"`,'إضافة مصروف');
 const newInvoice=`<button class="btn sm" data-act="newInvoice" data-matter="${esc(id)}">${icon('plus',14)} فاتورة جديدة</button>`;
 return totals+`<div class="stack">${card('مصاريف القضية',table(matterExpCols,d.exps,{emptyText:'لا توجد مصاريف مسجلة على هذه القضية'})+addExpense,{pad:false})}${installmentsCard(id,d.inst)}${card('فواتير القضية',invoiceTable(d.invs),{pad:false,actions:newInvoice})}</div>`;
}
const CASE_BODY={overview:caseOverviewTab,stages:caseStagesTab,sessions:caseSessionsTab,judgments:caseJudgmentsTab,deadlines:caseDeadlinesTab,
 procedures:caseProceduresTab,plan:casePlanTab,finance:caseFinanceTab,
 files:d=>filesCard('مرفقات القضية',`/api/matters/${d.c.id}/attachments`,d.atts,'لا توجد مرفقات. أرفق لوائح وبينات ومحاضر ووكالات القضية.'),
 history:d=>historyCard(d.hist)};
function caseHead(d){
 const c=d.c,cur=c.current_stage,btn=(act,cls,label)=>`<button class="btn ${cls}" data-act="${act}" data-id="${esc(c.id)}">${label}</button>`;
 return head({parent:['القضايا','cases'],title:esc(c.title),
  sub:[statusBadge(c.status),archivedBadge(c),cur&&`المرحلة: ${esc(lbl('StageLevel',cur.level))}`,versus(c.principal_client?.name,opponentNames(d.opps))],
  actions:btn('editCase','',icon('edit',16)+' تعديل')+(c.archived_at?'':btn('archiveCase','','أرشفة'))+btn('delCase','danger',icon('trash',16)+' حذف')});
}
function caseStrip(d){
 const c=d.c,cur=c.current_stage,first=d.stages.find(s=>s.level==='first_instance'),ns=nextSessionOf(d);
 return strip([{l:'رقم الدعوى (المحكمة)',v:bdi(cur?.case_no||first?.case_no)},{l:'رقم القضية (المكتب)',v:bdi(c.internal_no)},{l:'المحكمة',v:cur?.court?esc(lbl('Court',cur.court)):dash},
  {l:'المحامي',v:c.principal_lawyer?esc(c.principal_lawyer.name):dash},{l:'الجلسة القادمة',v:ns?dt(localDate(ns.scheduled_at)):dash}]);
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
/* ===== stages ===== */
SCH.stage=[{k:'level',l:'المرحلة',type:'select',opts:()=>opts('StageLevel'),req:1},{k:'court',l:'المحكمة',type:'select',opts:()=>optsBlank('Court')},
 {k:'case_no',l:'رقم الدعوى في هذه المرحلة'},{k:'started_on',l:'تاريخ البدء',type:'date'},{k:'ended_on',l:'تاريخ الانتهاء',type:'date'},
 {k:'status',l:'الحالة',type:'select',opts:()=>opts('StageStatus')}];
const NEXT_LEVEL={first_instance:'appeal',appeal:'cassation'};
ACT.newStage=d=>{
 const fields=SCH.stage.concat(d.prev?[{k:'end_previous',l:'إنهاء المرحلة الحالية',type:'select',opts:[['1','نعم'],['','لا']]}]:[]);
 const level=NEXT_LEVEL[ROWS.get(d.prev)?.level]||'first_instance';
 openDrawer('مرحلة جديدة','saveStage',fields,{level,status:'ongoing',started_on:today(),end_previous:'1'},`data-case="${esc(d.id)}" data-prev="${esc(d.prev)}"`,{btn:'إضافة المرحلة'})};
ACT.editStage=d=>openDrawer('تعديل المرحلة','saveStage',SCH.stage,ROWS.get(d.id),`data-id="${esc(d.id)}"`);
FORM.saveStage=async(v,d,f)=>{busy(f,true);
 try{
  const b=pick(clean(v),SCH.stage.map(x=>x.k));
  if(d.id)await api('PATCH',`/api/stages/${d.id}`,{body:b});
  else{
   await api('POST',`/api/cases/${d.case}/stages`,{body:{...b,previous_stage_id:d.prev||null}});
   if(d.prev&&v.end_previous==='1')await api('PATCH',`/api/stages/${d.prev}`,{body:{status:'ended',ended_on:b.started_on||today()}});
  }
  dropCache('cases');say('تم حفظ المرحلة');closeOverlay();refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
/* ===== legal deadlines ===== */
function deadlineFields(){
 const judgments=()=>[['','غير محدد'],...caseJudgments.map(j=>[j.id,`${lbl('JudgmentKind',j.kind)} ${fmtDate(j.issued_on)}`])];
 return [{k:'kind',l:'النوع',type:'select',opts:()=>opts('DeadlineKind'),req:1},{k:'judgment_id',l:'الحكم المرتبط',type:'select',opts:judgments},
  {k:'trigger_event',l:'الحدث المُنشئ للموعد',full:1,ph:'مثال: تبليغ الحكم'},{k:'affected_party',l:'الطرف المعني'},{k:'starts_on',l:'تاريخ البدء',type:'date'},
  {k:'duration_days',l:'المدة بالأيام',type:'number'},{k:'legal_basis',l:'الأساس القانوني',type:'textarea',full:1}];
}
ACT.newDeadline=d=>openDrawer('موعد قانوني جديد','itemAdd',deadlineFields(),{kind:'appeal'},itemAttrs('deadlines',d.id),{btn:'إضافة الموعد'});
ACT.verifyDeadline=d=>openDrawer('اعتماد الموعد','verifyDeadline',[{k:'approved_on',l:'التاريخ المعتمد',type:'date',req:1},{k:'change_reason',l:'سبب التغيير (إذا اختلف عن المحسوب)',type:'textarea',full:1}],
 {approved_on:ROWS.get(d.id).calculated_on||today()},`data-id="${esc(d.id)}"`,{btn:'اعتماد الموعد'});
FORM.verifyDeadline=async(v,d,f)=>{busy(f,true);
 try{await api('POST',`/api/deadlines/${d.id}/verify`,{body:{approved_on:v.approved_on,change_reason:v.change_reason.trim()||null}});say('تم اعتماد الموعد');closeOverlay();refresh()}
 catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.closeDeadline=d=>confirmDlg('لا يمكن اعتماد الموعد بعد إغلاقه.',async()=>{
 try{await api('PATCH',`/api/deadlines/${d.id}`,{body:{status:'closed'}});say('تم إغلاق الموعد');refresh()}catch(e){fail(e)}},
 {title:'إغلاق الموعد؟',btn:'إغلاق الموعد',cls:'primary'});

