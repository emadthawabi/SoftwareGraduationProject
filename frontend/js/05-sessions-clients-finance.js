'use strict';
/* ===== sessions (the case page and #sessions) ===== */
const SESSION_CLS={scheduled:'info',held:'ok',postponed:'warn',cancelled:'neutral'};
const stageLabel=s=>`${lbl('StageLevel',s.level)}${s.court?' · '+lbl('Court',s.court):''}${s.case_no?' · '+s.case_no:''}${s.status==='ended'?' (منتهية)':''}`;
const sessionWhen={h:'الموعد',f:s=>`<div>${dueTag(localDate(s.scheduled_at),s.status!=='scheduled')}</div><div class="small muted"><bdi class="num">${localTime(s.scheduled_at)}</bdi></div>`};
const sessionCase={h:'القضية',f:s=>`<a data-go="case-${s.case_id}" class="cell-title">${esc(s.case_title)}</a><div class="small muted">رقم الدعوى <bdi class="num">${esc(s.case_no||'—')}</bdi> · ${esc(s.court?lbl('Court',s.court):'—')}</div>`};
const sessionStage={h:'المرحلة',f:s=>`${badge(lbl('StageLevel',s.stage_level))}<div class="small muted"><bdi class="num">${esc(s.case_no||'')}</bdi></div>`};
function sessionNotes(s){
 const sub=s.substituting_for_id?' بالإنابة عن '+esc(userName(s.substituting_for_id)):'';
 return esc(s.notes||'')+(s.decision?`<div class="small"><b>القرار:</b> ${esc(s.decision)}</div>`:'')+
  (s.attending_lawyer_id?`<div class="small muted">الحاضر: ${esc(userName(s.attending_lawyer_id))}${sub}</div>`:'')+
  (s.minutes_attachment_id?`<div>${attLink(s.minutes_attachment_id,'المحضر')}</div>`:'');
}
const sessionButtons=s=>rowBtns('editSession','delSession',s.id,s.status==='scheduled'?`<button class="btn ghost sm" data-act="postponeSession" data-id="${s.id}">تأجيل</button>`:'');
function sessionTable(rows,{caseCol=false,emptyText='لا توجد جلسات'}={}){
 return table([sessionWhen,caseCol?sessionCase:sessionStage,
  {h:'الحالة',f:s=>badge(lbl('SessionStatus',s.status),SESSION_CLS[s.status])},
  {h:'ملاحظات',f:sessionNotes,cls:'hide-m'},
  {h:'سبب التأجيل',f:s=>s.postponement_reason?badge(s.postponement_reason,'warn'):'<span class="faint">لا يوجد</span>'},
  {h:'',f:sessionButtons}],rows,{emptyText});
}
/* the drawer of a session: a case (from "جديد"), a stage (from a case) or neither (editing) */
function sessionFields({stages,cases}){
 return [...(cases?[{k:'case_id',l:'القضية',type:'select',opts:()=>caseOpts('— اختر —'),req:1,full:1}]:[]),
  ...(stages?[{k:'stage_id',l:'المرحلة',type:'select',opts:stages.map(s=>[s.id,stageLabel(s)]),req:1,full:1}]:[]),
  {k:'date',l:'تاريخ الجلسة',type:'date',req:1},{k:'time',l:'الوقت',type:'time',def:'10:00'},
  {k:'status',l:'الحالة',type:'select',opts:()=>opts('SessionStatus')},
  {k:'attending_lawyer_id',l:'المحامي الحاضر',type:'select',opts:()=>userOpts()},
  {k:'substituting_for_id',l:'بالإنابة عن',type:'select',opts:()=>userOpts()},
  {k:'postponement_reason',l:'سبب التأجيل (إن وُجد)',full:1},{k:'decision',l:'قرار الجلسة',type:'textarea',full:1},
  {k:'notes',l:'ملاحظات',type:'textarea',full:1},{k:'minutes',l:'محضر الجلسة (ملف)',type:'file',accept:'.pdf,image/*',full:1}];
}
const newSessionDrawer=(fields,vals,attrs='')=>openDrawer('جلسة جديدة','saveSession',fields,{date:today(),status:'scheduled',...vals},attrs);
ACT.newSession=async d=>{
 try{
  if(d.stage){await loadDirectory();return newSessionDrawer(sessionFields({}),{},`data-stage="${d.stage}" data-case="${d.case}"`)}
  if(d.case){
   const [stages]=await Promise.all([api('GET',`/api/cases/${d.case}/stages`),loadDirectory()]);
   if(!stages.length)return toast('أضف مرحلة للقضية أولاً (تبويب المراحل والأطراف)');
   const cur=stages.find(s=>s.status==='ongoing')||stages[stages.length-1];
   return newSessionDrawer(sessionFields({stages}),{stage_id:cur.id},`data-case="${d.case}"`);
  }
  await Promise.all([loadCaseOpts(),loadDirectory()]);
  newSessionDrawer(sessionFields({cases:true}),{});
 }catch(e){fail(e)}
};
ACT.editSession=async d=>{const s=ROWS.get(d.id);
 try{await loadDirectory()}catch(e){return fail(e)}
 openDrawer('تعديل الجلسة','saveSession',sessionFields({}),{...s,date:localDate(s.scheduled_at),time:localTime(s.scheduled_at)},`data-id="${s.id}" data-case="${s.case_id}"`)};
FORM.saveSession=async(v,d,f)=>{
 const caseId=v.case_id||d.case;
 let stageId=v.stage_id||d.stage;
 if(!d.id&&!stageId){
  stageId=(CACHE.cases||[]).find(x=>x.id===caseId)?.current_stage?.id;
  if(!stageId)return toast('لا توجد مرحلة جارية لهذه القضية؛ أضف مرحلة من صفحة القضية');
 }
 busy(f,true);
 try{
  const text=k=>v[k]?.trim()||null;
  const body={scheduled_at:toIso(v.date,v.time),status:v.status||'scheduled',attending_lawyer_id:v.attending_lawyer_id||null,
   substituting_for_id:v.substituting_for_id||null,postponement_reason:text('postponement_reason'),decision:text('decision'),notes:text('notes')};
  if(v.minutes instanceof File&&v.minutes.size)body.minutes_attachment_id=(await upload(`/api/matters/${caseId}/attachments`,v.minutes)).id;
  await api(d.id?'PATCH':'POST',d.id?`/api/sessions/${d.id}`:`/api/stages/${stageId}/sessions`,{body});
  dropCache('cases');toast('تم حفظ الجلسة');closeOverlay();refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.delSession=d=>confirmDlg('حذف هذه الجلسة؟',async()=>{
 try{await api('DELETE',`/api/sessions/${d.id}`);dropCache('cases');toast('تم الحذف');refresh()}catch(e){fail(e)}});
ACT.postponeSession=d=>{const s=ROWS.get(d.id);
 openDrawer('تأجيل الجلسة','postponeSession',[{k:'date',l:'موعد الجلسة الجديدة',type:'date',req:1},{k:'time',l:'الوقت',type:'time',def:localTime(s.scheduled_at)},{k:'postponement_reason',l:'سبب التأجيل',req:1,full:1}],
  {date:today()},`data-id="${s.id}" data-stage="${s.stage_id}"`)};
/* two records: the old session becomes "postponed" and a new one is scheduled after it */
FORM.postponeSession=async(v,d,f)=>{const s=ROWS.get(d.id);busy(f,true);
 try{
  await api('PATCH',`/api/sessions/${d.id}`,{body:{status:'postponed',postponement_reason:v.postponement_reason}});
  await api('POST',`/api/stages/${d.stage}/sessions`,{body:{scheduled_at:toIso(v.date,v.time),status:'scheduled',previous_session_id:d.id,attending_lawyer_id:s.attending_lawyer_id||null}});
  dropCache('cases');toast('تم تأجيل الجلسة وإضافة الموعد الجديد');closeOverlay();refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
/* upcoming sessions are grouped by how soon they are */
function sessionGroups(rows){
 const n=s=>daysTo(localDate(s.scheduled_at));
 const groups=[['اليوم وغداً',rows.filter(s=>n(s)<=1)],['خلال 7 أيام',rows.filter(s=>n(s)>1&&n(s)<=7)],['لاحقاً',rows.filter(s=>n(s)>7)]];
 return groups.filter(g=>g[1].length).map(([t,a])=>`<div class="group-title">${t} (${a.length})</div>${sessionTable(a,{caseCol:true})}`).join('');
}
LIST.sessions=async()=>{const f=ui.f.sessions;
 const rows=keep(await api('GET','/api/sessions',{query:{when:f.when,status:f.status,limit:200}}));
 if(!rows.length)return empty('لا توجد جلسات','calendar');
 return f.when==='upcoming'?sessionGroups(rows):sessionTable(rows,{caseCol:true})};
PAGES.sessions=async()=>{await loadDirectory();const list=await LIST.sessions();
 const toolbar=seg('sessWhen',[['upcoming','القادمة'],['past','السابقة'],['all','الكل']],ui.f.sessions.when)+filterSelect('sessions','status',optsBlank('SessionStatus','كل الحالات'));
 return head({title:'الجلسات',sub:'مواعيد الجلسات ورقم الدعوى والمحكمة وأسباب التأجيل',actions:`<button class="btn primary" data-act="newSession">${icon('plus',16)} جلسة جديدة</button>`})+`<section class="card"><div class="toolbar">${toolbar}</div><div id="list">${list}</div></section>`};
ACT.sessWhen=d=>{ui.f.sessions.when=d.v;refresh()};
CONNECTED.add('sessions');
/* ===== clients ===== */
Object.assign(ERR_DETAIL,{'Client is linked to a file; unlink it first':'لا يمكن حذف عميل مرتبط بقضايا أو ملفات','Client not found':'العميل غير موجود'});
SCH.client=[{k:'name',l:'اسم العميل',req:1,full:1},{k:'type',l:'نوع العميل',type:'select',opts:()=>opts('ClientType'),req:1},{k:'national_id',l:'رقم الهوية / رقم التسجيل'},{k:'phone',l:'الهاتف',type:'tel'},{k:'email',l:'البريد الإلكتروني',type:'email'},{k:'address',l:'العنوان',full:1},{k:'notes',l:'ملاحظات',type:'textarea',full:1}];
const dash='<span class="faint">—</span>';
const CLIENT_COLS=[{h:'العميل',f:c=>`<div class="cell-title">${esc(c.name)}</div><div class="small muted">${esc(lbl('ClientType',c.type))}</div>`},
 {h:'التواصل',f:c=>`<div><bdi class="num">${esc(c.phone||'')}</bdi></div><div class="small muted">${esc(c.email||'')}</div>`,cls:'hide-m'},
 {h:'القضايا',f:c=>c.cases},
 {h:'الأتعاب المتفق عليها',f:c=>money(c.agreed_fees)},
 {h:'المستحق',f:c=>num(c.invoice_due)>0?`<span class="badge bad">${money(c.invoice_due)}</span>`:dash},
 {h:'',f:c=>rowBtns('editClient','delClient',c.id)}];
LIST.clients=async()=>{const rows=keep(await api('GET','/api/clients',{query:{q:ui.f.clients.q,limit:200}}));return table(CLIENT_COLS,rows,{go:c=>'client-'+c.id,emptyText:'لا يوجد عملاء مطابقون'})};
PAGES.clients=async()=>{const [list]=await Promise.all([LIST.clients(),loadCounts()]);
 return head({title:'العملاء',sub:`${NAV_COUNTS.clients??0} عميل`,actions:`<button class="btn primary" data-act="newClient">${icon('plus',16)} عميل جديد</button>`})+`<section class="card"><div class="toolbar"><input type="search" placeholder="ابحث بالاسم أو الهاتف أو رقم الهوية..." value="${esc(ui.f.clients.q)}" data-input="filter" data-p="clients" data-key="q"></div><div id="list">${list}</div></section>`};
ACT.newClient=()=>openDrawer('عميل جديد','saveClient',SCH.client,{type:'individual'});
ACT.editClient=d=>openDrawer('تعديل العميل','saveClient',SCH.client,ROWS.get(d.id),`data-id="${d.id}"`);
FORM.saveClient=async(v,d,f)=>{busy(f,true);
 try{
  await api(d.id?'PATCH':'POST',d.id?`/api/clients/${d.id}`:'/api/clients',{body:clean(v)});
  dropCache('clients');toast('تم حفظ العميل');closeOverlay();refresh();
 }catch(e){fail(e)}
 busy(f,false)};
ACT.delClient=d=>confirmDlg('حذف هذا العميل؟',async()=>{
 try{await api('DELETE',`/api/clients/${d.id}`);dropCache('clients');toast('تم الحذف');go('clients')}catch(e){fail(e)}});
/* client detail: one table per tab */
const clientCases=rows=>table([{h:'القضية',f:x=>`<div class="cell-title">${esc(x.title)}</div><div class="small muted">${esc(x.internal_no)}</div>`},{h:'المرحلة',f:x=>x.current_stage?badge(lbl('StageLevel',x.current_stage.level)):dash},{h:'الأتعاب',f:x=>moneyOr(x.agreed_fee)},{h:'الحالة',f:x=>statusBadge(x.status)}],rows,{go:x=>'case-'+x.id,emptyText:'لا توجد قضايا'});
const clientInvoices=rows=>table([{h:'التاريخ',f:i=>dt(i.issued_on)},{h:'الرقم',f:i=>`<bdi class="num">${esc(i.number)}</bdi>`},{h:'القضية',f:i=>esc(i.matter_title||'—')},{h:'القيمة',f:i=>money(i.total)},{h:'المسدَّد',f:i=>money(i.paid)},{h:'الحالة',f:i=>invoiceBadge(i)}],rows,{go:PAGES.invoice?i=>'invoice-'+i.id:undefined,emptyText:'لا توجد فواتير'});
const clientExecs=rows=>table([{h:'الملف',f:x=>`<div class="cell-title">${esc(x.exec_no||x.title)}</div>`},{h:'المدين',f:x=>esc(x.debtors.map(p=>p.name).join('، ')||'—')},{h:'القيمة',f:x=>moneyOr(x.value)},{h:'المقبوض',f:x=>money(x.collected)}],rows,{go:x=>'exec-'+x.id,emptyText:'لا توجد ملفات تنفيذية'});
const clientOffice=rows=>table([{h:'الملف',f:x=>`<div class="cell-title">${esc(x.title)}</div>`},{h:'النوع',f:x=>badge(lbl('OfficeFileKind',x.kind))},{h:'الحالة',f:x=>statusBadge(x.status)}],rows,{go:x=>'office-'+x.id,emptyText:'لا توجد ملفات'});
const clientStats=(caseCount,f)=>`<div class="grid g4" style="margin-bottom:16px">${stat({l:'القضايا',v:caseCount})}${stat({l:'الأتعاب المتفق عليها',v:money(f.agreed_fees)})}${stat({l:'المفوتر',v:money(f.invoiced),s:`المسدَّد ${money(f.invoice_paid)}`})}${stat({l:'المستحق',v:money(f.invoice_due),cls:num(f.invoice_due)?'bad':'',s:num(f.unallocated)>0?'مقبوض غير مخصّص '+money(f.unallocated):''})}</div>`;
const clientReceiptsCard=(c,f,rows)=>card('مقبوضات العميل',
 `<div class="cb small muted">المقبوض ${money(f.received)} · غير المخصّص ${money(f.unallocated)}</div>`+receiptTable(rows,{clientCol:false}),
 {pad:false,actions:`<button class="btn primary sm" data-act="newReceipt" data-client="${c.id}">${icon('plus',14)} مقبوض جديد</button>`});
async function loadClient(id){
 const q={query:{client_id:id,limit:200}},base=`/api/clients/${id}`;
 return Promise.all([api('GET',base),api('GET',base+'/finance'),api('GET','/api/cases',q),api('GET','/api/invoices',q),
  api('GET','/api/execs',q),api('GET','/api/office-files',q),api('GET',base+'/attachments'),api('GET','/api/receipts',q)]);
}
PAGES.client=async id=>{
 let data;
 try{data=await loadClient(id)}catch(e){if(isMissing(e))return notFound('العميل غير موجود','clients','العودة للعملاء');throw e}
 const [c,finance,cases,invoices,execs,offices,files,receipts]=data,tab=ui.tab.client;
 keep(c,files);
 let body='';
 if(tab==='cases')body=card('',clientCases(cases),{pad:false});
 if(tab==='invoices')body=card('',clientInvoices(invoices),{pad:false});
 if(tab==='receipts')body=clientReceiptsCard(c,finance,receipts);
 if(tab==='exec')body=card('',clientExecs(execs),{pad:false});
 if(tab==='office')body=card('',clientOffice(offices),{pad:false});
 if(tab==='files')body=filesCard('مرفقات العميل',`/api/clients/${c.id}/attachments`,files,'لا توجد مرفقات للعميل.');
 return head({crumbs:[{t:'العملاء',go:'clients'},{t:c.name}],title:esc(c.name),sub:`${badge(lbl('ClientType',c.type))} <bdi class="num">${esc(c.phone||'')}</bdi>${c.email?' · '+esc(c.email):''}`,actions:`<button class="btn" data-act="editClient" data-id="${c.id}">${icon('edit',16)} تعديل</button>`})+
 clientStats(cases.length,finance)+tabsBar('client',[['cases','القضايا',cases.length],['invoices','الفواتير',invoices.length],['receipts','المقبوضات',receipts.length],['exec','التنفيذ',execs.length],['office','ملفات المكتب',offices.length],['files','المرفقات',files.length]],tab)+body};
CONNECTED.add('clients');CONNECTED.add('client');
/* ===== money pages: shared ===== */
Object.assign(ui.f,{invoices:{status:'',payment_status:'',client_id:'',matter_id:'',q:''},
 receipts:{client_id:'',method:'',status:'',unallocated:'',from:'',to:''},
 expenses:{q:'',category_id:'',kind:'',from:'',to:''}});
TABS_DEFAULT.expenses='office';   // #expenses keeps its tab in ui.tab.expenses ('office' | 'matters')
/* every open file (cases, enforcement files, office files) for the file selects; loaded each time a
   drawer/list needs it, so a file created a minute ago is offered (cases come from the shared 'cases' cache) */
let MATTER_CHOICES=[];  // [{id,type,label}]
async function loadMatterChoices(){
 const [cases,execs,offices]=await Promise.all([loadCaseOpts(),api('GET','/api/execs',{query:{limit:200}}),
  api('GET','/api/office-files',{query:{limit:200}})]);
 const row=type=>m=>({id:m.id,type,label:`${m.title} (${m.internal_no})`});
 MATTER_CHOICES=[...cases.map(row('case')),...execs.map(row('enforcement')),...offices.map(row('office'))];
 return MATTER_CHOICES;
}
const matterChoiceOpts=blank=>(blank?[['',blank]]:[]).concat(MATTER_CHOICES.map(m=>[m.id,`${lbl('MatterType',m.type)} · ${m.label}`]));
/* replaces the options of a select in the open drawer */
const setSelect=(name,options,value='')=>{const s=$(`#overlay [name="${name}"]`);
 if(s)s.innerHTML=options.map(([a,b])=>`<option value="${esc(a)}" ${String(a)===String(value)?'selected':''}>${esc(b)}</option>`).join('')};
/* a date filter in a toolbar; CHG.filter (04) stores it in ui.f[page][key] and reloads #list */
const filterDate=(page,key,label)=>`<label class="small muted">${label} <input type="date" value="${esc(ui.f[page][key])}" data-change="filter" data-p="${page}" data-key="${key}"></label>`;
const progressCell=(part,whole)=>`<div style="width:90px;margin-top:4px">${progress(num(whole)?num(part)/num(whole)*100:0)}</div>`;
Object.assign(ERR_DETAIL,{
 'Invoice not found':'الفاتورة غير موجودة',
 'Invoice number already used':'رقم الفاتورة مستخدم من قبل',
 'Only a draft invoice can change its client':'لا يمكن تغيير عميل الفاتورة بعد إصدارها أو إلغائها',
 'Only a draft invoice can change its number':'لا يمكن تغيير رقم الفاتورة بعد إصدارها أو إلغائها',
 'Only a draft invoice can be deleted; cancel it instead':'لا تُحذف إلا الفاتورة المسودة؛ ألغِ الفاتورة بدلاً من ذلك',
 'Only a draft invoice can be issued':'الفاتورة صادرة أو ملغاة من قبل',
 'Only a draft invoice can get new lines':'لا تُضاف البنود إلا إلى فاتورة مسودة',
 'Only a draft invoice can have its lines changed':'لا تُعدَّل البنود إلا في فاتورة مسودة',
 'Only a draft invoice can have its lines removed':'لا تُحذف البنود إلا من فاتورة مسودة',
 'A cancelled invoice can only get notes':'الفاتورة الملغاة لا يُعدَّل فيها إلا الملاحظات',
 'An invoice needs at least one line':'أضف بنداً واحداً على الأقل قبل إصدار الفاتورة',
 'A paid invoice cannot be cancelled; release its payments first':'لا يمكن إلغاء فاتورة عليها دفعات؛ ألغِ تخصيص الدفعات أولاً من صفحة المقبوض',
 'Invoice line not found':'بند الفاتورة غير موجود',
 'This line is tied to a fee instalment; untie it before changing amount or kind':'البند مربوط بقسط أتعاب؛ فكّ الربط قبل تغيير المبلغ أو النوع',
 'Matter not found':'الملف غير موجود',
 'client_id is required: the file has no principal client':'لا يوجد موكل رئيسي لهذا الملف؛ اختر العميل أو اربط موكلاً بالملف أولاً',
 'Receipt not found':'المقبوض غير موجود',
 'This receipt is voided':'هذا المقبوض ملغى',
 'The invoice was not found':'الفاتورة غير موجودة',
 'Only an issued invoice can be paid':'لا يُسجَّل الدفع إلا على فاتورة صادرة',
 'The invoice belongs to another client':'الفاتورة تخص عميلاً آخر',
 'The invoice line was not found':'بند الفاتورة غير موجود',
 'The fee instalment was not found':'قسط الأتعاب غير موجود',
 'This instalment is tied to an invoice line; pay the invoice line instead':'القسط مربوط ببند فاتورة؛ خصّص المبلغ على الفاتورة',
 "The receipt's client is not a client of this instalment's file":'عميل المقبوض ليس موكلاً في ملف هذا القسط',
 'This receipt is already fully allocated':'المقبوض مخصّص بالكامل',
 'Nothing is owed on this target':'لا يوجد مبلغ مستحق على هذا البند',
 'receipt_attachment_id must be an attachment of this client or a general office document':'ملف السند يجب أن يكون من مرفقات هذا العميل أو مستنداً عاماً للمكتب',
 'The amount cannot be less than what is already allocated; release allocations first':'لا يمكن أن يقل المبلغ عن المخصّص منه؛ ألغِ بعض التخصيصات أولاً',
 'Allocation not found':'التخصيص غير موجود',
 'Fee instalment not found':'قسط الأتعاب غير موجود',
 'invoice_line_id must be a line of an invoice on the same file':'بند الفاتورة يجب أن يكون من فاتورة على الملف نفسه',
 'The invoice is cancelled':'الفاتورة ملغاة',
 'Only a fees line can be tied to a fee instalment':'لا يُربط بالقسط إلا بند أتعاب',
 'The line amount must equal the instalment amount':'مبلغ البند يجب أن يساوي مبلغ القسط',
 'This line is already tied to another instalment':'هذا البند مربوط بقسط آخر',
 'This instalment already has its own payments; it cannot be paid through a line too':'لهذا القسط دفعات مباشرة؛ لا يمكن ربطه ببند فاتورة',
 'The tied invoice line has payments; it cannot be untied':'على بند الفاتورة المربوط دفعات؛ لا يمكن فك الربط',
 'Expense not found':'المصروف غير موجود',
 'category_id must be an expense category of this office':'التصنيف المختار غير موجود',
 'voucher_attachment_id must be a general office document':'سند المصروف العام يجب أن يكون مستنداً عاماً للمكتب',
 'This name is already in the list':'الاسم موجود في القائمة من قبل',
 'List item not found':'العنصر غير موجود في القائمة'});
ERR_PATTERNS.push([/^Only ([\d.]+) of this receipt is left to allocate$/,m=>`المتبقي غير المخصّص من المقبوض ${money(m[1])} فقط`],
 [/^Only ([\d.]+) is owed on this target$/,m=>`المستحق على هذا البند ${money(m[1])} فقط`]);
/* ===== invoices list ===== */
const INVOICE_LIST_COLS=[
 {h:'العميل',f:i=>`<a data-go="client-${i.client_id}" class="cell-title">${esc(i.client_name||'—')}</a><div class="small muted">${esc(i.matter_title||'—')}</div>`},
 {h:'الرقم',f:i=>`<bdi class="num">${esc(i.number)}</bdi>`},
 {h:'التاريخ',f:i=>dt(i.issued_on),cls:'hide-m'},
 {h:'القيمة',f:i=>money(i.total)},
 {h:'المسدَّد',f:i=>money(i.paid)+progressCell(i.paid,i.total)},
 {h:'المتبقي',f:i=>money(i.remaining)},
 {h:'الحالة',f:i=>invoiceBadge(i)}];
LIST.invoices=async()=>{const f=ui.f.invoices;
 // a payment-status filter shows issued invoices only: drafts and cancelled ones are not owed
 const rows=keep(await api('GET','/api/invoices',{query:{status:f.payment_status?'issued':f.status,payment_status:f.payment_status,client_id:f.client_id,matter_id:f.matter_id,q:f.q,limit:200}}));
 return table(INVOICE_LIST_COLS,rows,{go:i=>'invoice-'+i.id,emptyText:'لا توجد فواتير مطابقة'})};
PAGES.invoices=async()=>{
 const [s,list]=await Promise.all([api('GET','/api/invoices/summary'),LIST.invoices(),loadClients(),loadMatterChoices()]);
 const f=ui.f.invoices;
 const toolbar=seg('invPay',[['','الكل'],['unpaid','غير مسدّدة'],['partial','جزئياً'],['paid','مسدّدة']],f.payment_status)+
  `<input type="search" placeholder="ابحث برقم الفاتورة..." value="${esc(f.q)}" data-input="filter" data-p="invoices" data-key="q">`+
  filterSelect('invoices','status',optsBlank('InvoiceStatus','كل الحالات'))+
  filterSelect('invoices','client_id',clientOpts('كل العملاء'))+
  filterSelect('invoices','matter_id',matterChoiceOpts('كل الملفات'));
 return head({title:'الفواتير',sub:'متابعة الفواتير والمدفوعات والمبالغ المستحقة',actions:`<button class="btn primary" data-act="newInvoice">${icon('plus',16)} فاتورة جديدة</button>`})+
  `<div class="grid g3" style="margin-bottom:16px">${stat({l:'إجمالي الفواتير الصادرة',v:money(s.total)})}${stat({l:'المحصّل',v:money(s.collected),cls:'ok'})}${stat({l:'المستحق',v:money(s.due),cls:num(s.due)?'bad':''})}</div>`+
  `<section class="card"><div class="toolbar">${toolbar}</div><div id="list">${list}</div></section>`};
ACT.invPay=d=>{ui.f.invoices.payment_status=d.v;refresh()};
CONNECTED.add('invoices');
/* ===== invoice page ===== */
const INVOICE_CLS={draft:'warn',issued:'info',cancelled:'neutral'};
function invoiceHead(inv){
 const btn=(act,cls,label,extra='')=>`<button class="btn ${cls}" data-act="${act}" data-id="${inv.id}" ${extra}>${label}</button>`;
 const edit=btn('editInvoice','',icon('edit',16)+' تعديل');
 let actions;
 if(inv.status==='draft')actions=edit+btn('issueInvoice','primary','إصدار الفاتورة')+btn('delInvoice','danger',icon('trash',16)+' حذف');
 else if(inv.status==='issued')actions=edit+(num(inv.remaining)>0?btn('newReceipt','primary','تسجيل دفعة',`data-client="${inv.client_id}" data-invoice="${inv.id}" data-amount="${esc(inv.remaining)}"`):'')+btn('cancelInvoice','danger','إلغاء الفاتورة');
 else actions=btn('editInvoice','',icon('edit',16)+' تعديل الملاحظات');
 const sub=badge(lbl('InvoiceStatus',inv.status),INVOICE_CLS[inv.status])+(inv.status==='issued'?' '+payBadge(inv.payment_status):'')+
  ` <span class="muted">· <a data-go="client-${inv.client_id}">${esc(inv.client_name||'—')}</a></span>`;
 return head({crumbs:[{t:'الفواتير',go:'invoices'},{t:'فاتورة '+inv.number}],title:`فاتورة <bdi class="num">${esc(inv.number)}</bdi>`,sub,actions});
}
function invoiceStrip(inv){
 const client=`<a data-go="client-${inv.client_id}">${esc(inv.client_name||'—')}</a>`;
 const file=`<a data-go="${matterGo(inv.matter_type,inv.matter_id)}">${esc(inv.matter_title||'—')}</a> ${bdi(inv.internal_no)}`;
 const due=inv.status==='issued'?dueTag(inv.due_on,inv.payment_status==='paid'):dt(inv.due_on);
 return `<div class="strip">${stripItem('العميل',client)}${stripItem('الملف',file)}${stripItem('تاريخ الإصدار',dt(inv.issued_on))}${stripItem('الاستحقاق',due)}${stripItem('الإجمالي',money(inv.total))}${stripItem('المسدَّد',money(inv.paid))}${stripItem('المتبقي',money(inv.remaining))}</div>`;
}
function invoiceNotice(inv){
 let out='';
 if(inv.status==='draft')out='<div class="callout info" style="margin-bottom:16px">هذه الفاتورة مسودة: يمكن تعديل بنودها أو حذفها. بعد «إصدار الفاتورة» تُثبَّت البنود ويمكن تسجيل الدفعات عليها.</div>';
 if(inv.status==='cancelled')out='<div class="callout warn" style="margin-bottom:16px">هذه الفاتورة ملغاة ولا تُحتسب في المستحقات.</div>';
 if(inv.notes)out+=card('ملاحظات',esc(inv.notes))+'<div style="height:16px"></div>';
 return out;
}
function invoiceLinesCard(inv){
 const draft=inv.status==='draft';
 const cols=[{h:'البيان',f:l=>esc(l.description)},{h:'النوع',f:l=>badge(lbl('InvoiceLineKind',l.kind))},
  {h:'المبلغ',f:l=>`<b>${money(l.amount)}</b>`},{h:'المسدَّد',f:l=>money(l.paid)},
  ...(draft?[{h:'',f:l=>itemBtns('invoiceLines',l.id)}]:[])];
 const form=draft?inl('itemAdd',[{k:'description',l:'بيان البند',req:1,wide:1},{k:'kind',l:'النوع',type:'select',opts:()=>opts('InvoiceLineKind'),def:'fees'},{k:'amount',l:'المبلغ (₪)',type:'number',req:1}],itemAttrs('invoiceLines',inv.id),'إضافة بند'):'';
 return card('بنود الفاتورة',table(cols,inv.lines,{emptyText:'لا توجد بنود. أضف بنداً واحداً على الأقل.'})+
  `<div class="cb row between"><span class="muted">الإجمالي</span><b>${money(inv.total)}</b></div>`+form,{pad:false});
}
ITEM.invoiceLines={add:id=>`/api/invoices/${id}/lines`,one:i=>`/api/invoice-lines/${i}`,title:'تعديل البند',
 sch:()=>[{k:'description',l:'البيان',req:1,full:1},{k:'kind',l:'النوع',type:'select',opts:()=>opts('InvoiceLineKind')},{k:'amount',l:'المبلغ (₪)',type:'number',req:1}]};
PAGES.invoice=async id=>{
 let inv;
 try{inv=await api('GET',`/api/invoices/${id}`)}catch(e){if(isMissing(e))return notFound('الفاتورة غير موجودة','invoices','العودة للفواتير');throw e}
 keep(inv,inv.lines);
 return invoiceHead(inv)+invoiceStrip(inv)+invoiceNotice(inv)+invoiceLinesCard(inv)};
CONNECTED.add('invoice');
/* ===== invoice drawers and actions ===== */
const fileClientOpts=(rows,hasMatter)=>rows.length?rows.map(x=>[x.client_id,x.client_name+(x.is_principal?' (رئيسي)':'')])
 :[['',hasMatter?'— لا يوجد موكلون مرتبطون بهذا الملف —':'— اختر الملف أولاً —']];
const principalOf=rows=>(rows.find(x=>x.is_principal)||rows[0])?.client_id||'';
function invoiceNewFields(rows,hasMatter){
 const lineFields=[1,2,3].flatMap(n=>[
  {k:`l${n}_description`,l:`البند ${n} — البيان`,full:1,req:n===1},
  {k:`l${n}_kind`,l:`نوع البند ${n}`,type:'select',opts:()=>opts('InvoiceLineKind')},
  {k:`l${n}_amount`,l:`مبلغ البند ${n} (₪)`,type:'number',req:n===1}]);
 return [{k:'matter_id',l:'الملف',type:'select',opts:matterChoiceOpts('— اختر —'),chg:'invoiceMatter',req:1,full:1},
  {k:'client_id',l:'العميل',type:'select',opts:fileClientOpts(rows,hasMatter),full:1},
  {k:'number',l:'رقم الفاتورة',ph:'فارغ = ترقيم تلقائي ('+today().slice(0,4)+'/0001)'},
  {k:'due_on',l:'تاريخ الاستحقاق',type:'date'},{k:'notes',l:'ملاحظات',type:'textarea',full:1},...lineFields];
}
function invoiceEditFields(inv,rows){
 const DUE={k:'due_on',l:'تاريخ الاستحقاق',type:'date'},NOTES={k:'notes',l:'ملاحظات',type:'textarea',full:1};
 if(inv.status==='cancelled')return [NOTES];
 if(inv.status==='issued')return [DUE,NOTES];
 return [{k:'client_id',l:'العميل',type:'select',opts:fileClientOpts(rows,true),full:1},{k:'number',l:'رقم الفاتورة',req:1},DUE,NOTES];
}
/* d.matter is set by the case page's money tab; empty from the list and the "new" menu */
ACT.newInvoice=async d=>{
 try{
  const [,rows]=await Promise.all([loadMatterChoices(),d.matter?api('GET',`/api/matters/${d.matter}/clients`):[]]);
  openDrawer('فاتورة جديدة','saveInvoice',invoiceNewFields(rows,!!d.matter),
   {matter_id:d.matter||'',client_id:principalOf(rows),l1_kind:'fees',l2_kind:'fees',l3_kind:'fees'});
 }catch(e){fail(e)}
};
let _fileClientsSeq=0;
CHG.invoiceMatter=async(d,el)=>{const seq=++_fileClientsSeq;
 if(!el.value)return setSelect('client_id',fileClientOpts([],false));
 try{const rows=await api('GET',`/api/matters/${el.value}/clients`);
  if(seq===_fileClientsSeq)setSelect('client_id',fileClientOpts(rows,true),principalOf(rows))}catch(e){fail(e)}};
ACT.editInvoice=async d=>{
 const inv=ROWS.get(d.id);let rows=[];
 if(inv.status==='draft'){try{rows=await api('GET',`/api/matters/${inv.matter_id}/clients`)}catch(e){return fail(e)}}
 openDrawer('تعديل الفاتورة','saveInvoice',invoiceEditFields(inv,rows),inv,`data-id="${inv.id}"`)};
async function updateInvoice(v,d,f){
 busy(f,true);
 try{
  const body=pick(clean(v),['client_id','number','due_on','notes']);
  if(body.client_id===null)delete body.client_id;
  await api('PATCH',`/api/invoices/${d.id}`,{body});
  toast('تم حفظ الفاتورة');closeOverlay();refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}
}
FORM.saveInvoice=async(v,d,f)=>{
 if(d.id)return updateInvoice(v,d,f);
 const lines=[1,2,3].map(n=>({description:(v[`l${n}_description`]||'').trim(),kind:v[`l${n}_kind`]||'fees',amount:(v[`l${n}_amount`]||'').trim()}));
 if(lines.some(l=>!l.description!==!l.amount))return toast('أكمل البيان والمبلغ لكل بند، أو اترك البند فارغاً');
 const filled=lines.filter(l=>l.description);
 if(!filled.length)return toast('أضف بنداً واحداً على الأقل');
 busy(f,true);
 try{
  const inv=await api('POST','/api/invoices',{body:{matter_id:v.matter_id,client_id:v.client_id||null,
   number:v.number.trim()||null,due_on:v.due_on||null,notes:v.notes.trim()||null,lines:filled}});
  toast('تم إنشاء الفاتورة كمسودة');closeOverlay();go('invoice-'+inv.id);
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.issueInvoice=d=>openDrawer('إصدار الفاتورة','issueInvoice',[{k:'issued_on',l:'تاريخ الإصدار',type:'date'}],{issued_on:today()},`data-id="${d.id}"`);
FORM.issueInvoice=async(v,d,f)=>{busy(f,true);
 try{await api('POST',`/api/invoices/${d.id}/issue`,{body:{issued_on:v.issued_on||null}});toast('تم إصدار الفاتورة');closeOverlay();refresh()}
 catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.cancelInvoice=d=>confirmDlg('إلغاء الفاتورة؟ لن تُحتسب في المستحقات، ويُفكّ ربط أقساط الأتعاب المرتبطة ببنودها. لا يمكن التراجع.',async()=>{
 try{await api('POST',`/api/invoices/${d.id}/cancel`);toast('تم إلغاء الفاتورة');refresh()}catch(e){fail(e)}},
 {title:'تأكيد إلغاء الفاتورة',btn:'إلغاء الفاتورة'});
ACT.delInvoice=d=>confirmDlg('حذف هذه الفاتورة المسودة؟',async()=>{
 try{await api('DELETE',`/api/invoices/${d.id}`);toast('تم حذف الفاتورة');go('invoices')}catch(e){fail(e)}});
/* ===== receipts list ===== */
const RECEIPT_CLS={posted:'ok',voided:'neutral'};
const receiptBadge=r=>badge(lbl('ReceiptEntryStatus',r.entry_status),RECEIPT_CLS[r.entry_status]||'');
/* shared by the receipts list and the client page */
function receiptTable(rows,{clientCol=true,emptyText='لا توجد مقبوضات'}={}){
 return table([{h:'التاريخ',f:r=>dt(r.received_on)},
  ...(clientCol?[{h:'العميل',f:r=>`<a data-go="client-${r.client_id}" class="cell-title">${esc(r.client_name||'—')}</a>`}]:[]),
  {h:'المبلغ',f:r=>`<b>${money(r.amount)}</b>`},
  {h:'الطريقة',f:r=>esc(lbl('PaymentMethod',r.method))+(r.reference?`<div class="small muted">${bdi(r.reference)}</div>`:'')},
  {h:'المخصّص',f:r=>money(r.allocated)+progressCell(r.allocated,r.amount)},
  {h:'غير المخصّص',f:r=>num(r.unallocated)>0?badge(money(r.unallocated),'warn'):dash},
  {h:'المستلم',f:r=>esc(r.received_by_name||'—'),cls:'hide-m'},
  {h:'الحالة',f:receiptBadge}],rows,{go:r=>'receipt-'+r.id,emptyText});
}
LIST.receipts=async()=>receiptTable(keep(await api('GET','/api/receipts',{query:{...ui.f.receipts,limit:200}})),{emptyText:'لا توجد مقبوضات مطابقة'});
PAGES.receipts=async()=>{
 const [list]=await Promise.all([LIST.receipts(),loadClients()]);
 const toolbar=filterSelect('receipts','client_id',clientOpts('كل العملاء'))+
  filterSelect('receipts','method',optsBlank('PaymentMethod','كل الطرق'))+
  filterSelect('receipts','status',optsBlank('ReceiptEntryStatus','كل الحالات'))+
  filterSelect('receipts','unallocated',[['','الكل'],['true','فيها مبلغ غير مخصّص']])+
  filterDate('receipts','from','من')+filterDate('receipts','to','إلى');
 return head({title:'المقبوضات',sub:'ما يقبضه المكتب من العملاء وتخصيصه على الفواتير وأقساط الأتعاب',actions:`<button class="btn primary" data-act="newReceipt">${icon('plus',16)} مقبوض جديد</button>`})+
  `<section class="card"><div class="toolbar">${toolbar}</div><div id="list">${list}</div></section>`};
CONNECTED.add('receipts');
/* ===== receipt page ===== */
function receiptHead(r){
 const posted=r.entry_status==='posted';
 return head({crumbs:[{t:'المقبوضات',go:'receipts'},{t:r.client_name||'—'}],title:'مقبوض من '+esc(r.client_name||'—'),
  sub:`${receiptBadge(r)} <span class="muted">· ${dt(r.received_on)} · ${esc(lbl('PaymentMethod',r.method))}</span>`,
  actions:posted?`<button class="btn" data-act="editReceipt" data-id="${r.id}">${icon('edit',16)} تعديل</button><button class="btn danger" data-act="voidReceipt" data-id="${r.id}">إلغاء المقبوض</button>`:''});
}
const receiptStrip=r=>`<div class="strip">${stripItem('المبلغ',money(r.amount))}${stripItem('المخصّص',money(r.allocated))}${stripItem('غير المخصّص',money(r.unallocated))}</div>`;
function receiptInfoCard(r){
 return card('بيانات المقبوض',dl([['العميل',`<a data-go="client-${r.client_id}">${esc(r.client_name||'—')}</a>`],
  ['المبلغ',money(r.amount)],['تاريخ القبض',dt(r.received_on)],['طريقة الدفع',esc(lbl('PaymentMethod',r.method))],
  ['المرجع',r.reference?bdi(r.reference):''],['المستلم',esc(r.received_by_name||'')],
  ['ملف السند',attLink(r.receipt_attachment_id,'ملف السند')],['الحالة',receiptBadge(r)]]));
}
/* files: the client's files, for the file column */
function allocationsCard(r,files){
 const posted=r.entry_status==='posted';
 const fileCell=a=>{const m=files.find(x=>x.id===a.matter_id);
  return m?`<a data-go="${matterGo(m.type,m.id)}">${esc(m.title)}</a><div class="small muted">${bdi(m.internal_no)}</div>`:dash};
 const cols=[{h:'التاريخ',f:a=>dt(localDate(a.created_at))},{h:'البند',f:a=>esc(a.description||'—')},
  {h:'الفاتورة',f:a=>a.invoice_id?`<a data-go="invoice-${a.invoice_id}">${bdi(a.invoice_number)}</a>`:dash},
  {h:'الملف',f:fileCell},{h:'المبلغ',f:a=>`<b>${money(a.amount)}</b>`},
  ...(posted?[{h:'',f:a=>`<div class="rowact"><button class="btn ghost sm" data-act="releaseAllocation" data-id="${a.id}">إلغاء التخصيص</button></div>`}]:[])];
 const actions=posted&&num(r.unallocated)>0?`<button class="btn primary sm" data-act="allocateReceipt" data-id="${r.id}">${icon('plus',14)} تخصيص</button>`:'';
 return card('تخصيص المقبوض',table(cols,r.allocations,{emptyText:posted?'لم يُخصَّص هذا المقبوض بعد':'لا توجد تخصيصات'}),{pad:false,actions});
}
PAGES.receipt=async id=>{
 let r;
 try{r=await api('GET',`/api/receipts/${id}`)}catch(e){if(isMissing(e))return notFound('المقبوض غير موجود','receipts','العودة للمقبوضات');throw e}
 const files=await api('GET',`/api/clients/${r.client_id}/matters`);
 keep(r);
 const voided=r.entry_status==='posted'?'':'<div class="callout warn" style="margin-bottom:16px">هذا المقبوض ملغى: لا يُحتسب، وأُلغيت تخصيصاته، ولا يمكن تعديله. أدخل مقبوضاً جديداً عند الحاجة.</div>';
 return receiptHead(r)+receiptStrip(r)+voided+`<div class="grid g23"><div class="stack">${allocationsCard(r,files)}</div><div class="stack">${receiptInfoCard(r)}</div></div>`};
CONNECTED.add('receipt');
/* ===== receipt drawers and actions ===== */
const NO_TARGET=['','— بدون تخصيص الآن —'];
/* what this client still owes: issued invoices (and their lines when there are several) and untied instalments */
async function loadTargets(clientId){
 const [invs,files]=await Promise.all([api('GET','/api/invoices',{query:{client_id:clientId,status:'issued',limit:200}}),
  api('GET',`/api/clients/${clientId}/matters`)]);
 const inst=(await Promise.all(files.map(m=>api('GET',`/api/matters/${m.id}/fee-installments`)
  .then(rows=>rows.map(x=>({...x,file:m})))))).flat();
 const out=[];
 for(const i of invs.filter(i=>num(i.remaining)>0)){
  out.push([`invoice:${i.id}`,`فاتورة ${i.number} · ${i.matter_title||''} — المتبقي ${money(i.remaining)}`]);
  if(i.lines.length>1)for(const l of i.lines){const left=num(l.amount)-num(l.paid);
   if(left>0)out.push([`line:${l.id}`,`↳ بند: ${l.description} (فاتورة ${i.number}) — المتبقي ${money(left)}`])}
 }
 for(const x of inst.filter(x=>!x.invoice_line_id&&num(x.remaining)>0))
  out.push([`inst:${x.id}`,`قسط أتعاب · ${x.file.title} · ${x.due_on||'بلا موعد'} — المتبقي ${money(x.remaining)}`]);
 return out;
}
const ALLOC_KEY={invoice:'invoice_id',line:'invoice_line_id',inst:'fee_installment_id'};
/* "line:<uuid>" + "250" -> {invoice_line_id:"<uuid>", amount:"250"}; a blank amount means as much as possible */
function allocationBody(target,amount){const i=target.indexOf(':');
 return {[ALLOC_KEY[target.slice(0,i)]]:target.slice(i+1),amount:(amount||'').trim()||null}}
/* field names are the API's, except file, target and alloc_amount */
function receiptFields(create,targets=[]){
 return [...(create?[{k:'client_id',l:'العميل',type:'select',opts:clientOpts('— اختر —'),chg:'receiptClient',req:1,full:1}]:[]),
  {k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'received_on',l:'تاريخ القبض',type:'date',req:1},
  {k:'method',l:'طريقة الدفع',type:'select',opts:()=>opts('PaymentMethod'),req:1},
  {k:'reference',l:'المرجع (رقم الشيك / الحوالة)'},
  {k:'received_by_id',l:'المستلم',type:'select',opts:()=>userOpts()},
  {k:'file',l:create?'ملف السند (اختياري)':'استبدال ملف السند (اختياري)',type:'file',accept:'.pdf,image/*'},
  ...(create?[{k:'target',l:'تخصيص المبلغ على (اختياري)',type:'select',opts:[NO_TARGET,...targets],full:1},
   {k:'alloc_amount',l:'مبلغ التخصيص — فارغ = أقصى مبلغ ممكن',type:'number'}]:[])];
}
/* d.client / d.invoice / d.amount are set by the invoice page and the client page */
ACT.newReceipt=async d=>{
 try{
  const [,,targets]=await Promise.all([loadClients(),loadDirectory(),d.client?loadTargets(d.client):[]]);
  openDrawer('مقبوض جديد','saveReceipt',receiptFields(true,targets),
   {client_id:d.client||'',amount:d.amount||'',received_on:today(),method:'cash',received_by_id:ME.id,target:d.invoice?`invoice:${d.invoice}`:''},
   d.client?'data-stay="1"':'');
 }catch(e){fail(e)}
};
let _targetSeq=0;
CHG.receiptClient=async(d,el)=>{const seq=++_targetSeq;
 if(!el.value)return setSelect('target',[NO_TARGET]);
 setSelect('target',[NO_TARGET]);  // never keep the previous client's targets while loading
 try{const targets=await loadTargets(el.value);
  if(seq===_targetSeq)setSelect('target',[NO_TARGET,...targets])}catch(e){fail(e)}};
ACT.editReceipt=async d=>{const r=ROWS.get(d.id);
 try{await loadDirectory()}catch(e){return fail(e)}
 openDrawer('تعديل المقبوض','saveReceipt',receiptFields(false),r,`data-id="${r.id}" data-client="${r.client_id}"`)};
FORM.saveReceipt=async(v,d,f)=>{busy(f,true);
 try{
  const client=v.client_id||d.client;
  const body=pick(clean(v),['amount','received_on','method','reference','received_by_id']);
  // the API wants a client (or general office) attachment here, not a file's attachment
  if(v.file instanceof File&&v.file.size)body.receipt_attachment_id=(await upload(`/api/clients/${client}/attachments`,v.file)).id;
  if(d.id){
   if(!body.received_on)delete body.received_on;
   await api('PATCH',`/api/receipts/${d.id}`,{body});toast('تم حفظ المقبوض');closeOverlay();refresh();
  }else{
   const r=await api('POST','/api/receipts',{body:{...body,client_id:client,allocations:v.target?[allocationBody(v.target,v.alloc_amount)]:[]}});
   toast('تم تسجيل المقبوض');closeOverlay();
   if(d.stay)refresh();else go('receipt-'+r.id);
  }
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.allocateReceipt=async d=>{const r=ROWS.get(d.id);let targets;
 try{targets=await loadTargets(r.client_id)}catch(e){return fail(e)}
 if(!targets.length)return toast('لا توجد فواتير صادرة أو أقساط أتعاب مستحقة على هذا العميل');
 openDrawer('تخصيص المقبوض','allocateReceipt',[{k:'target',l:'التخصيص على',type:'select',opts:[['','— اختر —'],...targets],req:1,full:1},
  {k:'amount',l:`المبلغ (المتاح ${money(r.unallocated)}) — فارغ = أقصى مبلغ ممكن`,type:'number'}],{},`data-id="${r.id}"`)};
FORM.allocateReceipt=async(v,d,f)=>{busy(f,true);
 try{await api('POST',`/api/receipts/${d.id}/allocations`,{body:allocationBody(v.target,v.amount)});toast('تم التخصيص');closeOverlay();refresh()}
 catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.releaseAllocation=d=>confirmDlg('إلغاء هذا التخصيص؟ يعود المبلغ إلى رصيد المقبوض غير المخصّص.',async()=>{
 try{await api('DELETE',`/api/allocations/${d.id}`);toast('تم إلغاء التخصيص');refresh()}catch(e){fail(e)}},
 {title:'تأكيد',btn:'إلغاء التخصيص'});
ACT.voidReceipt=d=>openDrawer('إلغاء المقبوض','voidReceipt',[{k:'reason',l:'سبب الإلغاء',type:'textarea',full:1,ph:'مثال: أُدخل مرتين'}],{},`data-id="${d.id}"`);
/* the confirm dialog replaces the drawer; the reason is kept by the closure */
FORM.voidReceipt=(v,d)=>confirmDlg('إلغاء المقبوض نهائي ولا يمكن التراجع عنه، وتُلغى كل تخصيصاته فتعود الفواتير والأقساط غير مسدّدة بقدرها. متابعة؟',async()=>{
 try{await api('POST',`/api/receipts/${d.id}/void`,{body:{reason:v.reason.trim()||null}});toast('تم إلغاء المقبوض');refresh()}catch(e){fail(e)}},
 {title:'تأكيد إلغاء المقبوض',btn:'إلغاء المقبوض'});
/* ===== expenses ===== */
function expenseCols(tab){
 const fileCol={h:'الملف',f:x=>`<a data-go="${matterGo(x.matter_type,x.matter_id)}" class="cell-title">${esc(x.matter_title||'—')}</a><div class="small muted">${esc(lbl('MatterType',x.matter_type))} · ${bdi(x.internal_no)}</div>`};
 return [{h:'التاريخ',f:x=>dt(x.spent_on)},...(tab==='matters'?[fileCol]:[]),
  {h:'التصنيف',f:x=>x.category_name?badge(x.category_name):dash},
  {h:'النوع',f:x=>badge(lbl('ExpenseKind',x.kind))},
  {h:'البيان',f:x=>esc(x.description)},
  {h:'المبلغ',f:x=>`<b>${money(x.amount)}</b>`},
  {h:'السند',f:x=>attLink(x.voucher_attachment_id,'السند')||dash,cls:'hide-m'},
  {h:'',f:x=>rowBtns('editExpense','delExpense',x.id)}];
}
const expenseTab=()=>ui.tab.expenses==='matters'?'matters':'office';
LIST.expenses=async()=>{const tab=expenseTab(),f=ui.f.expenses;
 const rows=keep(await api('GET','/api/expenses',{query:{scope:tab,q:f.q,category_id:f.category_id,kind:f.kind,from:f.from,to:f.to,limit:200}}));
 return table(expenseCols(tab),rows,{emptyText:tab==='office'?'لا توجد مصاريف للمكتب':'لا توجد مصاريف على الملفات'})};
PAGES.expenses=async()=>{
 const [s,list]=await Promise.all([api('GET','/api/expenses/summary'),LIST.expenses(),loadLists('expense_category')]);
 const tab=expenseTab(),f=ui.f.expenses;
 const toolbar=`<input type="search" placeholder="ابحث في البيان..." value="${esc(f.q)}" data-input="filter" data-p="expenses" data-key="q">`+
  filterSelect('expenses','category_id',[['','كل التصنيفات'],...(CACHE['list:expense_category']||[]).map(x=>[x.id,x.name])])+
  filterSelect('expenses','kind',optsBlank('ExpenseKind','كل الأنواع'))+
  filterDate('expenses','from','من')+filterDate('expenses','to','إلى');
 const stats=stat({l:'مصاريف المكتب العامة',v:money(s.office_total)})+stat({l:'مصاريف المكتب هذا الشهر',v:money(s.office_this_month)})+
  stat({l:'مصاريف الملفات',v:money(s.matters_total),s:'هذا الشهر '+money(s.matters_this_month)})+
  stat({l:'إجمالي المصاريف',v:money(s.total),s:'هذا الشهر '+money(s.this_month)});
 return head({title:'المصاريف',sub:'مصاريف المكتب العامة (بلا ملف) ومصاريف الملفات: القضايا والتنفيذ وملفات المكتب',actions:`<button class="btn primary" data-act="newExpense" data-scope="${tab}">${icon('plus',16)} ${tab==='office'?'مصروف للمكتب':'مصروف على ملف'}</button>`})+
  `<div class="grid g4" style="margin-bottom:16px">${stats}</div><div style="margin-bottom:14px">${seg('tab',[['office','🏢 مصاريف المكتب العامة'],['matters','⚖ مصاريف الملفات']],tab,'data-k="expenses"')}</div>`+
  `<section class="card"><div class="toolbar">${toolbar}</div><div id="list">${list}</div></section>`};
CONNECTED.add('expenses');
/* the file of an expense cannot change after it is created, so only a new one has the file select */
function expenseFields({create,onFile}){
 return [...(create?[{k:'matter_id',l:'الملف',type:'select',opts:matterChoiceOpts(onFile?'— اختر —':'— مصروف عام للمكتب (بلا ملف) —'),req:onFile,full:1}]:[]),
  {k:'description',l:'البيان',req:1,full:1},{k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'spent_on',l:'التاريخ',type:'date'},
  {k:'kind',l:'النوع',type:'select',opts:()=>opts('ExpenseKind')},
  {k:'category_id',l:'التصنيف',type:'select',opts:()=>listOpts('expense_category')},
  {k:'file',l:create?'السند (اختياري)':'استبدال السند (اختياري)',type:'file',accept:'.pdf,image/*',full:1}];
}
/* also used by the "new" menu, which has no data-scope */
ACT.newExpense=async d=>{
 try{await Promise.all([loadLists('expense_category'),loadMatterChoices()])}catch(e){return fail(e)}
 const onFile=d.scope==='matters';
 openDrawer(onFile?'مصروف على ملف':'مصروف جديد','saveExpense',expenseFields({create:true,onFile}),{spent_on:today(),kind:'expense',matter_id:d.matter||''})};
ACT.editExpense=async d=>{const x=ROWS.get(d.id);
 try{await loadLists('expense_category')}catch(e){return fail(e)}
 openDrawer('تعديل المصروف','saveExpense',expenseFields({}),x,`data-id="${x.id}" data-matter="${x.matter_id||''}"`)};
FORM.saveExpense=async(v,d,f)=>{busy(f,true);
 try{
  const matter=d.id?(d.matter||''):(v.matter_id||'');
  const body=pick(clean(v),['description','amount','spent_on','kind','category_id']);
  // a file expense's voucher is that file's attachment; an office expense's voucher is a general office document
  if(v.file instanceof File&&v.file.size)body.voucher_attachment_id=(await upload(matter?`/api/matters/${matter}/attachments`:'/api/attachments',v.file)).id;
  if(d.id){if(!body.spent_on)delete body.spent_on;await api('PATCH',`/api/expenses/${d.id}`,{body})}
  else await api('POST','/api/expenses',{body:{...body,matter_id:matter||null}});
  toast('تم حفظ المصروف');closeOverlay();refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.delExpense=d=>confirmDlg('حذف هذا المصروف؟',async()=>{
 try{await api('DELETE',`/api/expenses/${d.id}`);toast('تم حذف المصروف');refresh()}catch(e){fail(e)}});
