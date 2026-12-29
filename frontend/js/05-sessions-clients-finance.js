'use strict';
/* ===== sessions (the case page and #sessions) ===== */
const SESSION_CLS={postponed:'warn',cancelled:'off'};
const stageLabel=s=>`${lbl('StageLevel',s.level)}${s.court?'، '+lbl('Court',s.court):''}${s.case_no?'، '+s.case_no:''}${s.status==='ended'?' (منتهية)':''}`;
const sessionWhen={h:'الموعد',f:s=>`<div>${dueTag(localDate(s.scheduled_at),s.status!=='scheduled')}</div><div class="muted"><bdi class="num">${localTime(s.scheduled_at)}</bdi></div>`};
const sessionCase={h:'القضية',f:s=>`<div class="cell-title">${esc(s.case_title)}</div><div class="muted">${[s.case_no?'رقم الدعوى '+bdi(s.case_no):'',s.court?esc(lbl('Court',s.court)):''].filter(Boolean).join('، ')}</div>`};
const sessionStage={h:'المرحلة',f:s=>`${esc(lbl('StageLevel',s.stage_level))}<div class="muted"><bdi class="num">${esc(s.case_no||'')}</bdi></div>`};
function sessionNotes(s){
 const sub=s.substituting_for_id?' بالإنابة عن '+esc(userName(s.substituting_for_id)):'';
 return esc(s.notes||'')+(s.decision?`<div><b>القرار:</b> ${esc(s.decision)}</div>`:'')+
  (s.attending_lawyer_id?`<div class="muted">الحاضر: ${esc(userName(s.attending_lawyer_id))}${sub}</div>`:'')+
  (s.minutes_attachment_id?`<div>${attLink(s.minutes_attachment_id,'المحضر')}</div>`:'');
}
const sessionButtons=s=>rowBtns('editSession','delSession',s.id,s.status==='scheduled'?`<button class="btn ghost sm" data-act="postponeSession" data-id="${esc(s.id)}">تأجيل</button>`:'');
/* caseCol: the list of all sessions, where a row opens its case; stageCol: inside a case, unless the card is one stage */
function sessionTable(rows,{caseCol=false,stageCol=true,group,emptyText='لا توجد جلسات'}={}){
 return table([sessionWhen,...(caseCol?[sessionCase]:stageCol?[sessionStage]:[]),
  {h:'الحالة',f:s=>state(lbl('SessionStatus',s.status),SESSION_CLS[s.status])},
  {h:'ملاحظات',f:sessionNotes,cls:'hide-m'},
  {h:'سبب التأجيل',f:s=>s.postponement_reason?esc(s.postponement_reason):dash},
  {h:'',f:sessionButtons}],rows,{group,emptyText,go:s=>caseCol?'case-'+s.case_id:''});
}
/* the drawer of a session: a case (from "جديد"), a stage (from a case) or neither (editing) */
function sessionFields({stages,cases}){
 return [...(cases?[{k:'case_id',l:'القضية',type:'select',opts:()=>[['','اختر'],...sessionCases().map(c=>[c.id,`${c.title} (${c.internal_no})`])],req:1,full:1}]:[]),
  ...(stages?[{k:'stage_id',l:'المرحلة',type:'select',opts:stages.map(s=>[s.id,stageLabel(s)]),req:1,full:1}]:[]),
  {k:'date',l:'تاريخ الجلسة',type:'date',req:1},{k:'time',l:'الوقت',type:'time',def:'10:00'},
  {k:'status',l:'الحالة',type:'select',opts:()=>opts('SessionStatus')},
  {k:'attending_lawyer_id',l:'المحامي الحاضر',type:'select',opts:()=>userOpts()},
  {k:'substituting_for_id',l:'بالإنابة عن',type:'select',opts:()=>userOpts()},
  {k:'postponement_reason',l:'سبب التأجيل (إن وُجد)',full:1},{k:'decision',l:'قرار الجلسة',type:'textarea',full:1},
  {k:'notes',l:'ملاحظات',type:'textarea',full:1},{k:'minutes',l:'محضر الجلسة (ملف)',type:'file',accept:'.pdf,image/*',full:1}];
}
/* a session belongs to the case's current stage */
const sessionCases=()=>(CACHE.cases||[]).filter(c=>c.current_stage);
const newSessionDrawer=(fields,vals,attrs='')=>openDrawer('جلسة جديدة','saveSession',fields,{date:today(),status:'scheduled',...vals},attrs,{btn:'إضافة الجلسة'});
ACT.newSession=async d=>{
 try{
  if(d.stage){await loadDirectory();return newSessionDrawer(sessionFields({}),{},`data-stage="${esc(d.stage)}" data-case="${esc(d.case)}"`)}
  if(d.case){
   const [stages]=await Promise.all([api('GET',`/api/cases/${d.case}/stages`),loadDirectory()]);
   if(!stages.length)return toast('أضف مرحلة للقضية أولاً (تبويب المراحل والأطراف)','error');
   const cur=stages.find(s=>s.status==='ongoing')||stages[stages.length-1];
   return newSessionDrawer(sessionFields({stages}),{stage_id:cur.id},`data-case="${esc(d.case)}"`);
  }
  await Promise.all([loadCaseOpts(),loadDirectory()]);
  if(!CACHE.cases.length)return needFirst('لا توجد قضايا بعد','كل جلسة تتبع قضية. أضف القضية أولاً، ثم أضف جلساتها.',[['newCase','قضية جديدة']]);
  if(!sessionCases().length)return needFirst('لا توجد مرحلة جارية','كل جلسة تتبع المرحلة الجارية في قضيتها. افتح القضية وأضف مرحلة من تبويب «المراحل والأطراف»، أو أضف قضية جديدة.',[['newCase','قضية جديدة']]);
  newSessionDrawer(sessionFields({cases:true}),{});
 }catch(e){fail(e)}
};
ACT.editSession=async d=>{const s=ROWS.get(d.id);
 try{await loadDirectory()}catch(e){return fail(e)}
 openDrawer('تعديل الجلسة','saveSession',sessionFields({}),{...s,date:localDate(s.scheduled_at),time:localTime(s.scheduled_at)},`data-id="${esc(s.id)}" data-case="${esc(s.case_id)}"`)};
FORM.saveSession=async(v,d,f)=>{
 const forCase=v.case_id||d.case;
 let stageId=v.stage_id||d.stage;
 if(!d.id&&!stageId){
  stageId=(CACHE.cases||[]).find(x=>x.id===forCase)?.current_stage?.id;
  if(!stageId)return toast('لا توجد مرحلة جارية لهذه القضية؛ أضف مرحلة من صفحة القضية','error');
 }
 busy(f,true);
 try{
  const text=k=>v[k]?.trim()||null;
  const body={scheduled_at:toIso(v.date,v.time),status:v.status||'scheduled',attending_lawyer_id:v.attending_lawyer_id||null,
   substituting_for_id:v.substituting_for_id||null,postponement_reason:text('postponement_reason'),decision:text('decision'),notes:text('notes')};
  if(v.minutes instanceof File&&v.minutes.size)body.minutes_attachment_id=(await upload(`/api/matters/${forCase}/attachments`,v.minutes)).id;
  await api(d.id?'PATCH':'POST',d.id?`/api/sessions/${d.id}`:`/api/stages/${stageId}/sessions`,{body});
  dropCache('cases');d.id||d.case?say('تم حفظ الجلسة'):created('تمت إضافة الجلسة','sessions');closeOverlay();refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
const sessionQuestion=s=>s?`حذف جلسة ${fmtDate(localDate(s.scheduled_at))}${s.case_title?` في «${s.case_title}»`:''}؟`:'حذف هذه الجلسة؟';
ACT.delSession=d=>confirmDlg(sessionQuestion(ROWS.get(d.id)),async()=>{
 try{await api('DELETE',`/api/sessions/${d.id}`);dropCache('cases');say('تم الحذف');refresh()}catch(e){fail(e)}});
ACT.postponeSession=d=>{const s=ROWS.get(d.id);
 openDrawer('تأجيل الجلسة','postponeSession',[{k:'date',l:'موعد الجلسة الجديدة',type:'date',req:1},{k:'time',l:'الوقت',type:'time',def:localTime(s.scheduled_at)},{k:'postponement_reason',l:'سبب التأجيل',req:1,full:1}],
  {date:today()},`data-id="${esc(s.id)}" data-stage="${esc(s.stage_id)}"`,{btn:'تأجيل الجلسة'})};
/* two records: the old session becomes "postponed" and a new one is scheduled after it */
FORM.postponeSession=async(v,d,f)=>{const s=ROWS.get(d.id);busy(f,true);
 try{
  await api('PATCH',`/api/sessions/${d.id}`,{body:{status:'postponed',postponement_reason:v.postponement_reason}});
  await api('POST',`/api/stages/${d.stage}/sessions`,{body:{scheduled_at:toIso(v.date,v.time),status:'scheduled',previous_session_id:d.id,attending_lawyer_id:s.attending_lawyer_id||null}});
  dropCache('cases');say('تم تأجيل الجلسة وإضافة الموعد الجديد');closeOverlay();refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
/* upcoming sessions are grouped by how soon they are */
function sessionGroups(rows){
 const n=s=>daysTo(localDate(s.scheduled_at));
 const groups=[['اليوم وغداً',rows.filter(s=>n(s)<=1)],['خلال 7 أيام',rows.filter(s=>n(s)>1&&n(s)<=7)],['لاحقاً',rows.filter(s=>n(s)>7)]];
 const title=new Map(groups.flatMap(([t,a])=>a.map(s=>[s,`${t} (${a.length}${rows.more&&a.at(-1)===rows.at(-1)?' أو أكثر':''})`])));
 return sessionTable(groups.flatMap(g=>g[1]),{caseCol:true,group:s=>title.get(s)});
}
LIST.sessions=async()=>{const f=ui.f.sessions;
 const rows=await pageRows('sessions','/api/sessions',{when:f.when,status:f.status});
 if(!rows.length)return empty(emptyList('لا توجد جلسات','sessions'));
 return (f.when==='upcoming'?sessionGroups(rows):sessionTable(rows,{caseCol:true}))+moreRows('sessions',rows)};
PAGES.sessions=async()=>{await loadDirectory();const list=await LIST.sessions();
 const toolbar=seg('sessWhen',[['upcoming','القادمة'],['past','السابقة'],['all','الكل']],ui.f.sessions.when)+filterSelect('sessions','status',optsBlank('SessionStatus','كل الحالات'));
 return head({title:'الجلسات',actions:`<button class="btn primary" data-act="newSession">${icon('plus',16)} جلسة جديدة</button>`})+`<section class="card"><div class="toolbar">${toolbar}</div><div id="list">${list}</div></section>`};
ACT.sessWhen=(d,btn)=>{press(btn);ui.f.sessions.when=d.v;refresh()};
/* ===== clients ===== */
Object.assign(ERR_DETAIL,{'Client is linked to a file; unlink it first':'لا يمكن حذف عميل مرتبط بقضايا أو ملفات. أزله من الملفات أولاً.','Client not found':'العميل غير موجود'});
SCH.client=[{k:'name',l:'اسم العميل',req:1,full:1},{k:'type',l:'نوع العميل',type:'select',opts:()=>opts('ClientType'),req:1},{k:'national_id',l:'رقم الهوية / رقم التسجيل'},{k:'phone',l:'الهاتف',type:'tel'},{k:'email',l:'البريد الإلكتروني',type:'email'},{k:'address',l:'العنوان',full:1},{k:'notes',l:'ملاحظات',type:'textarea',full:1}];
const CLIENT_COLS=[{h:'العميل',f:c=>`<div class="cell-title">${esc(c.name)}</div><div class="muted">${esc(lbl('ClientType',c.type))}</div>`},
 {h:'التواصل',f:c=>`<div><bdi class="num">${esc(c.phone||'')}</bdi></div><div class="muted">${esc(c.email||'')}</div>`,cls:'hide-m'},
 {h:'القضايا',f:c=>c.cases,cls:'n'},
 {h:'الأتعاب المتفق عليها',f:c=>money(c.agreed_fees),cls:'n'},
 {h:'المستحق',f:c=>money(c.invoice_due),cls:'n'},
 {h:'',f:c=>rowBtns('editClient','delClient',c.id)}];
LIST.clients=async()=>{const rows=await pageRows('clients','/api/clients',{q:ui.f.clients.q});return table(CLIENT_COLS,rows,{go:c=>'client-'+c.id,emptyText:emptyList('لا يوجد عملاء مطابقون','clients')})+moreRows('clients',rows)};
PAGES.clients=async()=>{const list=await LIST.clients();
 return head({title:'العملاء',actions:`<button class="btn primary" data-act="newClient">${icon('plus',16)} عميل جديد</button>`})+`<section class="card"><div class="toolbar"><input type="search" placeholder="ابحث بالاسم أو الهاتف أو رقم الهوية" value="${esc(ui.f.clients.q)}" data-input="filter" data-p="clients" data-key="q"></div><div id="list">${list}</div></section>`};
ACT.newClient=()=>openDrawer('عميل جديد','saveClient',SCH.client,{type:'individual'},'',{btn:'إضافة العميل'});
ACT.editClient=d=>openDrawer('تعديل العميل','saveClient',SCH.client,ROWS.get(d.id),`data-id="${esc(d.id)}"`);
FORM.saveClient=async(v,d,f)=>{busy(f,true);
 try{
  await api(d.id?'PATCH':'POST',d.id?`/api/clients/${d.id}`:'/api/clients',{body:clean(v)});
  dropCache('clients');d.id?say('تم حفظ العميل'):created('تمت إضافة العميل','clients');closeOverlay();refresh();
 }catch(e){fail(e)}
 busy(f,false)};
ACT.delClient=d=>confirmDlg(delQuestion(ROWS.get(d.id)?.name,'حذف هذا العميل؟'),async()=>{
 try{await api('DELETE',`/api/clients/${d.id}`);dropCache('clients');say('تم الحذف');go('clients')}catch(e){fail(e)}});
/* client detail: one table per tab */
const clientCases=rows=>table([{h:'القضية',f:x=>`<div class="cell-title">${esc(x.title)}</div><div class="muted">${esc(x.internal_no)}</div>`},{h:'المرحلة',f:x=>x.current_stage?esc(lbl('StageLevel',x.current_stage.level)):dash},{h:'الأتعاب',cls:'n',f:x=>moneyOr(x.agreed_fee)},{h:'الحالة',f:x=>statusBadge(x.status)}],rows,{go:x=>'case-'+x.id,emptyText:'لا توجد قضايا'});
const clientInvoices=rows=>table([{h:'التاريخ',f:i=>dt(i.issued_on)},{h:'الرقم',f:i=>`<bdi class="num">${esc(i.number)}</bdi>`},{h:'القضية',f:i=>esc(i.matter_title||'—')},{h:'القيمة',cls:'n',f:i=>money(i.total)},{h:'المسدَّد',cls:'n',f:i=>money(i.paid)},{h:'الحالة',f:i=>invoiceBadge(i)}],rows,{go:i=>'invoice-'+i.id,emptyText:'لا توجد فواتير'});
const clientExecs=rows=>table([{h:'الملف',f:x=>`<div class="cell-title">${esc(x.exec_no||x.title)}</div>`},{h:'المدين',f:x=>esc(x.debtors.map(p=>p.name).join('، ')||'—')},{h:'القيمة',cls:'n',f:x=>moneyOr(x.value)},{h:'المقبوض',cls:'n',f:x=>money(x.collected)}],rows,{go:x=>'exec-'+x.id,emptyText:'لا توجد ملفات تنفيذية'});
const clientOffice=rows=>table([{h:'الملف',f:x=>`<div class="cell-title">${esc(x.title)}</div>`},{h:'النوع',f:x=>esc(lbl('OfficeFileKind',x.kind))},{h:'الحالة',f:x=>statusBadge(x.status)}],rows,{go:x=>'office-'+x.id,emptyText:'لا توجد ملفات'});
const clientStats=f=>strip([{l:'الأتعاب المتفق عليها',v:money(f.agreed_fees)},{l:'المفوتر',v:money(f.invoiced),s:`المسدَّد ${money(f.invoice_paid)}`},
 {l:'المستحق',v:money(f.invoice_due),s:num(f.unallocated)>0?'مقبوض غير مخصّص '+money(f.unallocated):''}]);
const clientReceiptsCard=(c,f,rows)=>card('مقبوضات العميل',
 `<div class="cb muted">المقبوض ${money(f.received)}، غير المخصّص ${money(f.unallocated)}</div>`+receiptTable(rows,{clientCol:false}),
 {pad:false,actions:`<button class="btn sm" data-act="newReceipt" data-client="${esc(c.id)}">${icon('plus',14)} مقبوض جديد</button>`});
async function loadClient(id){
 const q={client_id:id},base=`/api/clients/${id}`;
 return Promise.all([api('GET',base),api('GET',base+'/finance'),allRows('/api/cases',q),allRows('/api/invoices',q),
  allRows('/api/execs',q),allRows('/api/office-files',q),api('GET',base+'/attachments'),allRows('/api/receipts',q)]);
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
 return head({parent:['العملاء','clients'],title:esc(c.name),sub:[esc(lbl('ClientType',c.type)),c.phone&&bdi(c.phone),esc(c.email||'')],actions:`<button class="btn" data-act="editClient" data-id="${esc(c.id)}">${icon('edit',16)} تعديل</button>`})+
 clientStats(finance)+tabsBar('client',[['cases','القضايا',cases.length],['invoices','الفواتير',invoices.length],['receipts','المقبوضات',receipts.length],['exec','التنفيذ',execs.length],['office','ملفات المكتب',offices.length],['files','المرفقات',files.length]],tab)+body};
/* ===== money pages: shared ===== */
Object.assign(ui.f,{invoices:{status:'',payment_status:'',client_id:'',matter_id:'',q:''},
 receipts:{client_id:'',method:'',status:'',unallocated:'',from:'',to:''},
 expenses:{q:'',category_id:'',kind:'',from:'',to:''}});
TABS_DEFAULT.expenses='office';   // #expenses keeps its tab in ui.tab.expenses ('office' | 'matters')
/* every open file (cases, enforcement files, office files) for the file selects; loaded each time a
   drawer/list needs it, so a file created a minute ago is offered (cases come from the shared 'cases' cache) */
let MATTER_CHOICES=[];  // [{id,type,label}]
async function loadMatterChoices(){
 const [cases,execs,offices]=await Promise.all([loadCaseOpts(),allRows('/api/execs'),allRows('/api/office-files')]);
 const row=type=>m=>({id:m.id,type,label:`${m.title} (${m.internal_no})`});
 MATTER_CHOICES=[...cases.map(row('case')),...execs.map(row('enforcement')),...offices.map(row('office'))];
 return MATTER_CHOICES;
}
const matterChoiceOpts=blank=>(blank?[['',blank]]:[]).concat(MATTER_CHOICES.map(m=>[m.id,`${lbl('MatterType',m.type)}: ${m.label}`]));
/* false after asking for a file first: an invoice, or an expense on a file, needs one */
const haveFiles=what=>MATTER_CHOICES.length>0||(needFirst('لا توجد ملفات بعد',`${what} على ملف. أضف قضية أو ملفاً أولاً.`,
 [['newCase','قضية جديدة'],['newExec','ملف تنفيذي'],['newOffice','ملف مكتب']]),false);
/* replaces the options of a select in the open drawer */
const setSelect=(name,options,value='')=>{const s=$(`#overlay [name="${name}"]`);
 if(s)s.innerHTML=options.map(([a,b])=>`<option value="${esc(a)}" ${String(a)===String(value)?'selected':''}>${esc(b)}</option>`).join('')};
/* a date filter in a toolbar; CHG.filter (04) stores it in ui.f[page][key] and reloads #list */
const filterDate=(page,key,label)=>`<label class="muted">${label} <input type="date" value="${esc(ui.f[page][key])}" data-change="filter" data-p="${page}" data-key="${key}"></label>`;
Object.assign(ERR_DETAIL,{
 'Invoice not found':'الفاتورة غير موجودة',
 'Invoice number already used':'رقم الفاتورة مستخدم من قبل. اكتب رقماً آخر أو اتركه فارغاً.',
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
 'This name is already in the list':'الاسم موجود في القائمة من قبل. اكتب اسماً آخر.',
 'List item not found':'العنصر غير موجود في القائمة'});
ERR_PATTERNS.push([/^Only ([\d.]+) of this receipt is left to allocate$/,m=>`المتبقي غير المخصّص من المقبوض ${money(m[1])} فقط`],
 [/^Only ([\d.]+) is owed on this target$/,m=>`المستحق على هذا البند ${money(m[1])} فقط`]);
/* ===== invoices list ===== */
const INVOICE_LIST_COLS=[
 {h:'العميل',f:i=>`<a data-go="client-${esc(i.client_id)}" class="cell-title">${esc(i.client_name||'—')}</a><div class="muted">${esc(i.matter_title||'—')}</div>`},
 {h:'الرقم',f:i=>`<bdi class="num">${esc(i.number)}</bdi>`},
 {h:'التاريخ',f:i=>dt(i.issued_on),cls:'hide-m'},
 {h:'القيمة',cls:'n',f:i=>money(i.total)},
 {h:'المسدَّد',cls:'n',f:i=>money(i.paid)},
 {h:'المتبقي',cls:'n',f:i=>money(i.remaining)},
 {h:'الحالة',f:i=>invoiceBadge(i)}];
LIST.invoices=async()=>{const f=ui.f.invoices;
 // a payment-status filter shows issued invoices only: drafts and cancelled ones are not owed
 const rows=await pageRows('invoices','/api/invoices',{status:f.payment_status?'issued':f.status,payment_status:f.payment_status,client_id:f.client_id,matter_id:f.matter_id,q:f.q});
 return table(INVOICE_LIST_COLS,rows,{go:i=>'invoice-'+i.id,emptyText:emptyList('لا توجد فواتير مطابقة','invoices')})+moreRows('invoices',rows)};
PAGES.invoices=async()=>{
 const [s,list]=await Promise.all([api('GET','/api/invoices/summary'),LIST.invoices(),loadClients(),loadMatterChoices()]);
 const f=ui.f.invoices;
 const toolbar=seg('invPay',[['','الكل'],['unpaid','غير مسدّدة'],['partial','جزئياً'],['paid','مسدّدة']],f.payment_status)+
  `<input type="search" placeholder="ابحث برقم الفاتورة" value="${esc(f.q)}" data-input="filter" data-p="invoices" data-key="q">`+
  filterSelect('invoices','status',optsBlank('InvoiceStatus','كل الحالات'))+
  filterSelect('invoices','client_id',clientOpts('كل العملاء'))+
  filterSelect('invoices','matter_id',matterChoiceOpts('كل الملفات'));
 return head({title:'الفواتير',actions:`<button class="btn primary" data-act="newInvoice">${icon('plus',16)} فاتورة جديدة</button>`})+
  strip([{l:'إجمالي الفواتير الصادرة',v:money(s.total)},{l:'المحصّل',v:money(s.collected)},{l:'المستحق',v:money(s.due)}],true)+
  `<section class="card"><div class="toolbar">${toolbar}</div><div id="list">${list}</div></section>`};
ACT.invPay=(d,btn)=>{press(btn);ui.f.invoices.payment_status=d.v;refresh()};
/* ===== invoice page ===== */
function invoiceHead(inv){
 const btn=(act,cls,label,extra='')=>`<button class="btn ${cls}" data-act="${act}" data-id="${esc(inv.id)}" ${extra}>${label}</button>`;
 const edit=btn('editInvoice','',icon('edit',16)+' تعديل');
 let actions;
 if(inv.status==='draft')actions=edit+btn('issueInvoice','primary','إصدار الفاتورة')+btn('delInvoice','danger',icon('trash',16)+' حذف');
 else if(inv.status==='issued')actions=edit+(num(inv.remaining)>0?btn('newReceipt','primary','تسجيل دفعة',`data-client="${esc(inv.client_id)}" data-invoice="${esc(inv.id)}" data-amount="${esc(inv.remaining)}"`):'')+btn('cancelInvoice','danger','إلغاء الفاتورة');
 else actions=btn('editInvoice','',icon('edit',16)+' تعديل الملاحظات');
 const status=inv.status==='issued'?esc(lbl('InvoiceStatus','issued')):'';
 return head({parent:['الفواتير','invoices'],title:`فاتورة ${bdi(inv.number)}`,sub:[status,invoiceBadge(inv)],actions});
}
function invoiceStrip(inv){
 const client=`<a data-go="client-${esc(inv.client_id)}">${esc(inv.client_name||'—')}</a>`;
 const file=`<a data-go="${esc(matterGo(inv.matter_type,inv.matter_id))}">${esc(inv.matter_title||'—')}</a> ${bdi(inv.internal_no)}`;
 const due=inv.status==='issued'?dueTag(inv.due_on,inv.payment_status==='paid'):dt(inv.due_on);
 return strip([{l:'العميل',v:client},{l:'الملف',v:file},{l:'تاريخ الإصدار',v:dt(inv.issued_on)},{l:'الاستحقاق',v:due},{l:'الإجمالي',v:money(inv.total)},{l:'المسدَّد',v:money(inv.paid)},{l:'المتبقي',v:money(inv.remaining)}]);
}
function invoiceNotice(inv){
 let out='';
 if(inv.status==='draft')out='<div class="callout gap-below">بعد إصدار الفاتورة لا يمكن تعديل بنودها، ويمكن تسجيل الدفعات عليها.</div>';
 if(inv.status==='cancelled')out='<div class="callout warn gap-below">هذه الفاتورة ملغاة ولا تُحتسب في المستحقات.</div>';
  return out;
}
function invoiceLinesCard(inv){
 const draft=inv.status==='draft';
 const cols=[{h:'البيان',f:l=>esc(l.description)},{h:'النوع',f:l=>esc(lbl('InvoiceLineKind',l.kind))},
  {h:'المبلغ',cls:'n',f:l=>money(l.amount)},{h:'المسدَّد',cls:'n',f:l=>money(l.paid)},
  ...(draft?[{h:'',f:l=>itemBtns('invoiceLines',l.id)}]:[])];
 const form=draft?inl('itemAdd',[{k:'description',l:'بيان البند',req:1,wide:1},{k:'kind',l:'النوع',type:'select',opts:()=>opts('InvoiceLineKind'),def:'fees'},{k:'amount',l:'المبلغ (₪)',type:'number',req:1}],itemAttrs('invoiceLines',inv.id),'إضافة بند'):'';
 return card('بنود الفاتورة',table(cols,inv.lines,{emptyText:'لا توجد بنود. أضف بنداً واحداً على الأقل.'})+form,{pad:false});
}
ITEM.invoiceLines={add:id=>`/api/invoices/${id}/lines`,one:i=>`/api/invoice-lines/${i}`,title:'تعديل البند',
 sch:()=>[{k:'description',l:'البيان',req:1,full:1},{k:'kind',l:'النوع',type:'select',opts:()=>opts('InvoiceLineKind')},{k:'amount',l:'المبلغ (₪)',type:'number',req:1}]};
PAGES.invoice=async id=>{
 let inv;
 try{inv=await api('GET',`/api/invoices/${id}`)}catch(e){if(isMissing(e))return notFound('الفاتورة غير موجودة','invoices','العودة للفواتير');throw e}
 keep(inv,inv.lines);
 return invoiceHead(inv)+invoiceStrip(inv)+invoiceNotice(inv)+invoiceLinesCard(inv)+(inv.notes?card('ملاحظات',esc(inv.notes)):'')};
/* ===== invoice drawers and actions ===== */
const fileClientOpts=(rows,hasMatter)=>rows.length?rows.map(x=>[x.client_id,x.client_name+(x.is_principal?' (رئيسي)':'')])
 :[['',hasMatter?'لا يوجد موكلون مرتبطون بهذا الملف':'اختر الملف أولاً']];
const principalOf=rows=>(rows.find(x=>x.is_principal)||rows[0])?.client_id||'';
function invoiceNewFields(rows,hasMatter){
 const lineFields=[1,2,3].flatMap(n=>[
  {k:`l${n}_description`,l:`بيان البند ${n}`,full:1,req:n===1},
  {k:`l${n}_kind`,l:`نوع البند ${n}`,type:'select',opts:()=>opts('InvoiceLineKind')},
  {k:`l${n}_amount`,l:`مبلغ البند ${n} (₪)`,type:'number',req:n===1}]);
 return [{k:'matter_id',l:'الملف',type:'select',opts:matterChoiceOpts('اختر'),chg:'invoiceMatter',req:1,full:1},
  {k:'client_id',l:'العميل',type:'select',opts:fileClientOpts(rows,hasMatter),full:1},
  {k:'number',l:'رقم الفاتورة',ph:'اتركه فارغاً للترقيم التلقائي'},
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
  if(!d.matter&&!haveFiles('تُنشأ الفاتورة'))return;
  openDrawer('فاتورة جديدة','saveInvoice',invoiceNewFields(rows,!!d.matter),
   {matter_id:d.matter||'',client_id:principalOf(rows),l1_kind:'fees',l2_kind:'fees',l3_kind:'fees'},'',{btn:'إنشاء مسودة الفاتورة'});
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
 openDrawer('تعديل الفاتورة','saveInvoice',invoiceEditFields(inv,rows),inv,`data-id="${esc(inv.id)}"`)};
async function updateInvoice(v,d,f){
 busy(f,true);
 try{
  const body=pick(clean(v),['client_id','number','due_on','notes']);
  if(body.client_id===null)delete body.client_id;
  await api('PATCH',`/api/invoices/${d.id}`,{body});
  say('تم حفظ الفاتورة');closeOverlay();refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}
}
FORM.saveInvoice=async(v,d,f)=>{
 if(d.id)return updateInvoice(v,d,f);
 const lines=[1,2,3].map(n=>({description:(v[`l${n}_description`]||'').trim(),kind:v[`l${n}_kind`]||'fees',amount:(v[`l${n}_amount`]||'').trim()}));
 if(lines.some(l=>!l.description!==!l.amount))return toast('أكمل البيان والمبلغ لكل بند، أو اترك البند فارغاً','error');
 const filled=lines.filter(l=>l.description);
 if(!filled.length)return toast('أضف بنداً واحداً على الأقل','error');
 busy(f,true);
 try{
  const inv=await api('POST','/api/invoices',{body:{matter_id:v.matter_id,client_id:v.client_id||null,
   number:v.number.trim()||null,due_on:v.due_on||null,notes:v.notes.trim()||null,lines:filled}});
  say('تم إنشاء الفاتورة كمسودة');closeOverlay();go('invoice-'+inv.id);
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.issueInvoice=d=>openDrawer('إصدار الفاتورة','issueInvoice',[{k:'issued_on',l:'تاريخ الإصدار',type:'date'}],{issued_on:today()},`data-id="${esc(d.id)}"`,{btn:'إصدار الفاتورة',note:'بعد الإصدار لا يمكن تعديل بنود الفاتورة أو حذفها.'});
FORM.issueInvoice=async(v,d,f)=>{busy(f,true);
 try{await api('POST',`/api/invoices/${d.id}/issue`,{body:{issued_on:v.issued_on||null}});say('تم إصدار الفاتورة');closeOverlay();refresh()}
 catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.cancelInvoice=d=>confirmDlg(`لن تُحتسب الفاتورة ${ROWS.get(d.id)?.number||''} في المستحقات، ويُفكّ ربط أقساط الأتعاب المرتبطة ببنودها. لا يمكن التراجع.`,async()=>{
 try{await api('POST',`/api/invoices/${d.id}/cancel`);say('تم إلغاء الفاتورة');refresh()}catch(e){fail(e)}},
 {title:'إلغاء الفاتورة؟',btn:'إلغاء الفاتورة'});
ACT.delInvoice=d=>confirmDlg(`حذف الفاتورة المسودة ${ROWS.get(d.id)?.number||''}؟`,async()=>{
 try{await api('DELETE',`/api/invoices/${d.id}`);say('تم حذف الفاتورة');go('invoices')}catch(e){fail(e)}});
/* ===== receipts list ===== */
const RECEIPT_CLS={voided:'warn'};
const receiptBadge=r=>state(lbl('ReceiptEntryStatus',r.entry_status),RECEIPT_CLS[r.entry_status]);
/* shared by the receipts list and the client page */
function receiptTable(rows,{clientCol=true,emptyText='لا توجد مقبوضات'}={}){
 return table([{h:'التاريخ',f:r=>dt(r.received_on)},
  ...(clientCol?[{h:'العميل',f:r=>`<a data-go="client-${esc(r.client_id)}" class="cell-title">${esc(r.client_name||'—')}</a>`}]:[]),
  {h:'المبلغ',cls:'n',f:r=>money(r.amount)},
  {h:'الطريقة',f:r=>esc(lbl('PaymentMethod',r.method))+(r.reference?`<div class="muted">${bdi(r.reference)}</div>`:'')},
  {h:'المخصّص',cls:'n',f:r=>money(r.allocated)},
  {h:'غير المخصّص',cls:'n',f:r=>money(r.unallocated)},
  {h:'المستلم',f:r=>esc(r.received_by_name||'—'),cls:'hide-m'},
  {h:'الحالة',f:receiptBadge}],rows,{go:r=>'receipt-'+r.id,emptyText});
}
LIST.receipts=async()=>{const rows=await pageRows('receipts','/api/receipts',ui.f.receipts);
 return receiptTable(rows,{emptyText:emptyList('لا توجد مقبوضات مطابقة','receipts')})+moreRows('receipts',rows)};
PAGES.receipts=async()=>{
 const [list]=await Promise.all([LIST.receipts(),loadClients()]);
 const toolbar=filterSelect('receipts','client_id',clientOpts('كل العملاء'))+
  filterSelect('receipts','method',optsBlank('PaymentMethod','كل الطرق'))+
  filterSelect('receipts','status',optsBlank('ReceiptEntryStatus','كل الحالات'))+
  filterSelect('receipts','unallocated',[['','الكل'],['true','فيها مبلغ غير مخصّص']])+
  filterDate('receipts','from','من')+filterDate('receipts','to','إلى');
 return head({title:'المقبوضات',actions:`<button class="btn primary" data-act="newReceipt">${icon('plus',16)} مقبوض جديد</button>`})+
  `<section class="card"><div class="toolbar">${toolbar}</div><div id="list">${list}</div></section>`};
/* ===== receipt page ===== */
function receiptHead(r){
 const posted=r.entry_status==='posted';
 return head({parent:['المقبوضات','receipts'],title:'مقبوض من '+esc(r.client_name||'—'),
  sub:[receiptBadge(r)],
  actions:posted?`<button class="btn" data-act="editReceipt" data-id="${esc(r.id)}">${icon('edit',16)} تعديل</button><button class="btn danger" data-act="voidReceipt" data-id="${esc(r.id)}">إلغاء المقبوض</button>`:''});
}
const receiptStrip=r=>strip([{l:'المبلغ',v:money(r.amount)},{l:'المخصّص',v:money(r.allocated)},{l:'غير المخصّص',v:money(r.unallocated)}]);
function receiptInfoCard(r){
 return card('بيانات المقبوض',dl([['العميل',`<a data-go="client-${esc(r.client_id)}">${esc(r.client_name||'—')}</a>`],
  ['تاريخ القبض',dt(r.received_on)],['طريقة الدفع',esc(lbl('PaymentMethod',r.method))],
  ['المرجع',r.reference?bdi(r.reference):''],['المستلم',esc(r.received_by_name||'')],
  ['ملف السند',attLink(r.receipt_attachment_id,'عرض السند')]]));
}
/* files: the client's files, for the file column */
function allocationsCard(r,files){
 const posted=r.entry_status==='posted';
 const fileCell=a=>{const m=files.find(x=>x.id===a.matter_id);
  return m?`<a data-go="${esc(matterGo(m.type,m.id))}">${esc(m.title)}</a><div class="muted">${bdi(m.internal_no)}</div>`:dash};
 const cols=[{h:'التاريخ',f:a=>dt(localDate(a.created_at))},{h:'البند',f:a=>esc(a.description||'—')},
  {h:'الفاتورة',f:a=>a.invoice_id?`<a data-go="invoice-${esc(a.invoice_id)}">${bdi(a.invoice_number)}</a>`:dash},
  {h:'الملف',f:fileCell},{h:'المبلغ',cls:'n',f:a=>money(a.amount)},
  ...(posted?[{h:'',f:a=>`<div class="rowact"><button class="btn ghost sm" data-act="releaseAllocation" data-id="${esc(a.id)}">إلغاء التخصيص</button></div>`}]:[])];
 const actions=posted&&num(r.unallocated)>0?`<button class="btn sm" data-act="allocateReceipt" data-id="${esc(r.id)}">${icon('plus',14)} تخصيص المبلغ</button>`:'';
 return card('تخصيص المقبوض',table(cols,r.allocations,{emptyText:posted?'لم يُخصَّص هذا المقبوض بعد':'لا توجد تخصيصات'}),{pad:false,actions});
}
PAGES.receipt=async id=>{
 let r;
 try{r=await api('GET',`/api/receipts/${id}`)}catch(e){if(isMissing(e))return notFound('المقبوض غير موجود','receipts','العودة للمقبوضات');throw e}
 const files=await api('GET',`/api/clients/${r.client_id}/matters`);
 keep(r,r.allocations);
 const voided=r.entry_status==='posted'?'':'<div class="callout warn gap-below">هذا المقبوض ملغى: لا يُحتسب، وأُلغيت تخصيصاته، ولا يمكن تعديله. أدخل مقبوضاً جديداً عند الحاجة.</div>';
 return receiptHead(r)+receiptStrip(r)+voided+`<div class="grid g23"><div class="stack">${allocationsCard(r,files)}</div><div class="stack">${receiptInfoCard(r)}</div></div>`};
/* ===== receipt drawers and actions ===== */
const NO_TARGET=['','بدون تخصيص الآن'];
/* what this client still owes: issued invoices (and their lines when there are several) and untied instalments */
async function loadTargets(client){
 const [invs,files]=await Promise.all([allRows('/api/invoices',{client_id:client,status:'issued'}),
  api('GET',`/api/clients/${client}/matters`)]);
 const inst=(await Promise.all(files.map(m=>api('GET',`/api/matters/${m.id}/fee-installments`)
  .then(rows=>rows.map(x=>({...x,file:m})))))).flat();
 const out=[];
 for(const i of invs.filter(i=>num(i.remaining)>0)){
  out.push([`invoice:${i.id}`,`فاتورة ${i.number}${i.matter_title?'، '+i.matter_title:''}، المتبقي ${money(i.remaining)}`]);
  if(i.lines.length>1)for(const l of i.lines){const left=num(l.amount)-num(l.paid);
   if(left>0)out.push([`line:${l.id}`,`بند من فاتورة ${i.number}: ${l.description}، المتبقي ${money(left)}`])}
 }
 for(const x of inst.filter(x=>!x.invoice_line_id&&num(x.remaining)>0))
  out.push([`inst:${x.id}`,`قسط أتعاب، ${x.file.title}، ${fmtDate(x.due_on)||'بلا موعد'}، المتبقي ${money(x.remaining)}`]);
 return out;
}
const ALLOC_KEY={invoice:'invoice_id',line:'invoice_line_id',inst:'fee_installment_id'};
/* "line:<uuid>" + "250" -> {invoice_line_id:"<uuid>", amount:"250"}; a blank amount means as much as possible */
function allocationBody(target,amount){const i=target.indexOf(':');
 return {[ALLOC_KEY[target.slice(0,i)]]:target.slice(i+1),amount:(amount||'').trim()||null}}
/* field names are the API's, except file, target and alloc_amount */
function receiptFields(create,targets=[]){
 return [...(create?clientFields('العميل',{chg:'receiptClient'}).map((x,i)=>i?x:{...x,full:1}):[]),
  {k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'received_on',l:'تاريخ القبض',type:'date',req:1},
  {k:'method',l:'طريقة الدفع',type:'select',opts:()=>opts('PaymentMethod'),req:1},
  {k:'reference',l:'المرجع (رقم الشيك / الحوالة)'},
  {k:'received_by_id',l:'المستلم',type:'select',opts:()=>userOpts()},
  {k:'file',l:create?'ملف السند (اختياري)':'استبدال ملف السند (اختياري)',type:'file',accept:'.pdf,image/*'},
  ...(create?[{k:'target',l:'تخصيص المبلغ على (اختياري)',type:'select',opts:[NO_TARGET,...targets],full:1},
   {k:'alloc_amount',l:'مبلغ التخصيص (اختياري)',ph:'أقصى مبلغ ممكن',type:'number'}]:[])];
}
/* d.client / d.invoice / d.amount are set by the invoice page and the client page */
ACT.newReceipt=async d=>{
 try{
  const [,,targets]=await Promise.all([loadClients(),loadDirectory(),d.client?loadTargets(d.client):[]]);
  openDrawer('مقبوض جديد','saveReceipt',receiptFields(true,targets),
   {...(d.client?{client_id:d.client}:{}),amount:d.amount||'',received_on:today(),method:'cash',received_by_id:ME.id,target:d.invoice?`invoice:${d.invoice}`:''},
   d.client?'data-stay="1"':'',{btn:'تسجيل المقبوض'});
 }catch(e){fail(e)}
};
let _targetSeq=0;
CHG.receiptClient=async(d,el)=>{const seq=++_targetSeq;pickClient(el);
 if(!el.value||el.value===NEW)return setSelect('target',[NO_TARGET]);
 setSelect('target',[NO_TARGET]);  // never keep the previous client's targets while loading
 try{const targets=await loadTargets(el.value);
  if(seq===_targetSeq)setSelect('target',[NO_TARGET,...targets])}catch(e){fail(e)}};
ACT.editReceipt=async d=>{const r=ROWS.get(d.id);
 try{await loadDirectory()}catch(e){return fail(e)}
 openDrawer('تعديل المقبوض','saveReceipt',receiptFields(false),r,`data-id="${esc(r.id)}" data-client="${esc(r.client_id)}"`)};
FORM.saveReceipt=async(v,d,f)=>{busy(f,true);
 try{
  const client=d.id?d.client:await clientFor(v,f);
  const body=pick(clean(v),['amount','received_on','method','reference','received_by_id']);
  // the API wants a client (or general office) attachment here, not a file's attachment
  if(v.file instanceof File&&v.file.size)body.receipt_attachment_id=(await upload(`/api/clients/${client}/attachments`,v.file)).id;
  if(d.id){
   if(!body.received_on)delete body.received_on;
   await api('PATCH',`/api/receipts/${d.id}`,{body});say('تم حفظ المقبوض');closeOverlay();refresh();
  }else{
   const r=await api('POST','/api/receipts',{body:{...body,client_id:client,allocations:v.target?[allocationBody(v.target,v.alloc_amount)]:[]}});
   say('تم تسجيل المقبوض');closeOverlay();
   if(d.stay)refresh();else go('receipt-'+r.id);
  }
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.allocateReceipt=async d=>{const r=ROWS.get(d.id);let targets;
 try{targets=await loadTargets(r.client_id)}catch(e){return fail(e)}
 if(!targets.length)return toast('لا توجد فواتير صادرة أو أقساط أتعاب مستحقة على هذا العميل','error');
 openDrawer('تخصيص المقبوض','allocateReceipt',[{k:'target',l:'التخصيص على',type:'select',opts:[['','اختر'],...targets],req:1,full:1},
  {k:'amount',l:`المبلغ (المتاح ${money(r.unallocated)})`,ph:'أقصى مبلغ ممكن',type:'number'}],{},`data-id="${esc(r.id)}"`,{btn:'تخصيص المبلغ'})};
FORM.allocateReceipt=async(v,d,f)=>{busy(f,true);
 try{await api('POST',`/api/receipts/${d.id}/allocations`,{body:allocationBody(v.target,v.amount)});say('تم التخصيص');closeOverlay();refresh()}
 catch(e){fail(e)}
 finally{busy(f,false)}};
const allocationName=x=>x?` (${money(x.amount)}${x.description?'، '+x.description:''})`:'';
ACT.releaseAllocation=d=>confirmDlg(`يعود المبلغ${allocationName(ROWS.get(d.id))} إلى رصيد المقبوض غير المخصّص.`,async()=>{
 try{await api('DELETE',`/api/allocations/${d.id}`);say('تم إلغاء التخصيص');refresh()}catch(e){fail(e)}},
 {title:'إلغاء التخصيص؟',btn:'إلغاء التخصيص'});
/* the drawer itself carries the warning, so no second dialog follows it */
ACT.voidReceipt=d=>{const r=ROWS.get(d.id);
 openDrawer('إلغاء المقبوض','voidReceipt',[{k:'reason',l:'سبب الإلغاء',type:'textarea',full:1,ph:'مثال: أُدخل مرتين'}],{},`data-id="${esc(d.id)}"`,
  {btn:'إلغاء المقبوض',cls:'danger',note:`سيُلغى مقبوض ${money(r.amount)} من ${r.client_name||'—'} نهائياً ولا يمكن التراجع. تُلغى كل تخصيصاته، فتعود الفواتير والأقساط غير مسدّدة بقدرها.`})};
FORM.voidReceipt=async(v,d,f)=>{busy(f,true);
 try{await api('POST',`/api/receipts/${d.id}/void`,{body:{reason:v.reason.trim()||null}});say('تم إلغاء المقبوض');closeOverlay();refresh()}
 catch(e){fail(e)}
 finally{busy(f,false)}};
/* ===== expenses ===== */
function expenseCols(tab){
 const fileCol={h:'الملف',f:x=>`<div class="cell-title">${esc(x.matter_title||'—')}</div><div class="muted">${esc(lbl('MatterType',x.matter_type))}، ${bdi(x.internal_no)}</div>`};
 return [{h:'التاريخ',f:x=>dt(x.spent_on)},...(tab==='matters'?[fileCol]:[]),
  {h:'التصنيف',f:x=>x.category_name?esc(x.category_name):dash},
  {h:'النوع',f:x=>esc(lbl('ExpenseKind',x.kind))},
  {h:'البيان',f:x=>esc(x.description)},
  {h:'المبلغ',cls:'n',f:x=>money(x.amount)},
  {h:'السند',f:x=>attLink(x.voucher_attachment_id,'السند')||dash,cls:'hide-m'},
  {h:'',f:x=>rowBtns('editExpense','delExpense',x.id)}];
}
const expenseTab=()=>ui.tab.expenses==='matters'?'matters':'office';
LIST.expenses=async()=>{const tab=expenseTab(),f=ui.f.expenses;
 const rows=await pageRows('expenses','/api/expenses',{scope:tab,q:f.q,category_id:f.category_id,kind:f.kind,from:f.from,to:f.to});
 return table(expenseCols(tab),rows,{go:x=>tab==='matters'?matterGo(x.matter_type,x.matter_id):'',emptyText:emptyList(tab==='office'?'لا توجد مصاريف للمكتب':'لا توجد مصاريف على الملفات','expenses')})+moreRows('expenses',rows)};
PAGES.expenses=async()=>{
 const [s,list]=await Promise.all([api('GET','/api/expenses/summary'),LIST.expenses(),loadLists('expense_category')]);
 const tab=expenseTab(),f=ui.f.expenses;
 const toolbar=seg('tab',[['office','مصاريف المكتب'],['matters','مصاريف الملفات']],tab,'data-k="expenses"')+
  `<input type="search" placeholder="ابحث في البيان" value="${esc(f.q)}" data-input="filter" data-p="expenses" data-key="q">`+
  filterSelect('expenses','category_id',[['','كل التصنيفات'],...(CACHE['list:expense_category']||[]).map(x=>[x.id,x.name])])+
  filterSelect('expenses','kind',optsBlank('ExpenseKind','كل الأنواع'))+
  filterDate('expenses','from','من')+filterDate('expenses','to','إلى');
 const stats=strip([{l:'مصاريف المكتب',v:money(s.office_total),s:'هذا الشهر '+money(s.office_this_month)},{l:'مصاريف الملفات',v:money(s.matters_total),s:'هذا الشهر '+money(s.matters_this_month)},
  {l:'إجمالي المصاريف',v:money(s.total),s:'هذا الشهر '+money(s.this_month)}],true);
 return head({title:'المصاريف',actions:`<button class="btn primary" data-act="newExpense" data-scope="${tab}">${icon('plus',16)} ${tab==='office'?'مصروف للمكتب':'مصروف على ملف'}</button>`})+
  stats+
  `<section class="card"><div class="toolbar">${toolbar}</div><div id="list">${list}</div></section>`};
/* the file of an expense cannot change after it is created, so only a new one has the file select */
function expenseFields({create,onFile}){
 return [...(create?[{k:'matter_id',l:'الملف',type:'select',opts:matterChoiceOpts(onFile?'اختر':'مصروف عام للمكتب (بلا ملف)'),req:onFile,full:1}]:[]),
  {k:'description',l:'البيان',req:1,full:1},{k:'amount',l:'المبلغ (₪)',type:'number',req:1},{k:'spent_on',l:'التاريخ',type:'date'},
  {k:'kind',l:'النوع',type:'select',opts:()=>opts('ExpenseKind')},
  {k:'category_id',l:'التصنيف',type:'select',opts:()=>listOpts('expense_category')},
  {k:'file',l:create?'السند (اختياري)':'استبدال السند (اختياري)',type:'file',accept:'.pdf,image/*',full:1}];
}
/* also used by the "new" menu, which has no data-scope */
ACT.newExpense=async d=>{
 try{await Promise.all([loadLists('expense_category'),loadMatterChoices()])}catch(e){return fail(e)}
 const onFile=d.scope==='matters';
 if(onFile&&!d.matter&&!haveFiles('يُسجَّل هذا المصروف'))return;
 openDrawer(onFile?'مصروف على ملف':'مصروف جديد','saveExpense',expenseFields({create:true,onFile}),{spent_on:today(),kind:'expense',matter_id:d.matter||''},'',{btn:'إضافة المصروف'})};
ACT.editExpense=async d=>{const x=ROWS.get(d.id);
 try{await loadLists('expense_category')}catch(e){return fail(e)}
 openDrawer('تعديل المصروف','saveExpense',expenseFields({}),x,`data-id="${esc(x.id)}" data-matter="${esc(x.matter_id)}"`)};
FORM.saveExpense=async(v,d,f)=>{busy(f,true);
 try{
  const matter=d.id?(d.matter||''):(v.matter_id||'');
  const body=pick(clean(v),['description','amount','spent_on','kind','category_id']);
  // a file expense's voucher is that file's attachment; an office expense's voucher is a general office document
  if(v.file instanceof File&&v.file.size)body.voucher_attachment_id=(await upload(matter?`/api/matters/${matter}/attachments`:'/api/attachments',v.file)).id;
  if(d.id){if(!body.spent_on)delete body.spent_on;await api('PATCH',`/api/expenses/${d.id}`,{body})}
  else await api('POST','/api/expenses',{body:{...body,matter_id:matter||null}});
  const shown=d.id||expenseTab()===(matter?'matters':'office')&&listShows('expenses');
  if(shown)say('تم حفظ المصروف');else toast('تمت إضافة المصروف','success');
  closeOverlay();refresh();
 }catch(e){fail(e)}
 finally{busy(f,false)}};
ACT.delExpense=d=>confirmDlg(delQuestion(ROWS.get(d.id)?.description,'حذف هذا المصروف؟'),async()=>{
 try{await api('DELETE',`/api/expenses/${d.id}`);say('تم حذف المصروف');refresh()}catch(e){fail(e)}});
