'use strict';
/* ===== sessions ===== */
function sessionsFiltered(){const w=ui.f.sessions.when;return db.sessions.filter(s=>w==='all'||(w==='upcoming'?daysTo(s.date)>=0:daysTo(s.date)<0)).sort((a,b)=>w==='past'?(b.date+b.time).localeCompare(a.date+a.time):(a.date+a.time).localeCompare(b.date+b.time))}
const sessTable=l=>table([{h:'الموعد',f:s=>`<div>${dueTag(s.date)}</div><div class="small muted"><bdi class="num">${esc(s.time)}</bdi></div>`},{h:'القضية',f:s=>{const c=C(s.caseId);return `<a data-go="case-${c.id}" class="cell-title">${esc(c.title)}</a><div class="small muted">رقم الدعوى <bdi class="num">${esc(c.courtNo)}</bdi> · ${esc(c.court)}</div>`}},{h:'ملاحظات',f:s=>esc(s.notes),cls:'hide-m'},{h:'سبب التأجيل',f:s=>s.postpone?badge(s.postpone,'warn'):'<span class="faint">لا يوجد</span>'},{h:'',f:s=>rowBtns('editSession','delSession',s.id)}],l);
LIST.sessions=()=>{const w=ui.f.sessions.when,l=sessionsFiltered();if(!l.length)return empty('لا توجد جلسات','calendar');if(w!=='upcoming')return sessTable(l);
 const g=[['اليوم وغداً',l.filter(s=>daysTo(s.date)<=1)],['خلال 7 أيام',l.filter(s=>daysTo(s.date)>1&&daysTo(s.date)<=7)],['لاحقاً',l.filter(s=>daysTo(s.date)>7)]];return g.filter(x=>x[1].length).map(([t,a])=>`<div class="group-title">${t} (${a.length})</div>${sessTable(a)}`).join('')};
PAGES.sessions=()=>head({title:'الجلسات',sub:'مواعيد الجلسات ورقم الدعوى والمحكمة وأسباب التأجيل',actions:`<button class="btn primary" data-act="newSession">${icon('plus',16)} جلسة جديدة</button>`})+`<section class="card"><div class="toolbar">${seg('sessWhen',[['upcoming','القادمة'],['past','السابقة'],['all','الكل']],ui.f.sessions.when)}</div><div id="list">${LIST.sessions()}</div></section>`;
ACT.sessWhen=d=>{ui.f.sessions.when=d.v;refresh()};
ACT.newSession=d=>openDrawer('جلسة جديدة','saveSession',SCH.session,{caseId:d.case||db.cases[0]?.id,date:today(),time:'10:00'});
ACT.editSession=d=>openDrawer('تعديل الجلسة','saveSession',SCH.session,byId(db.sessions,d.id),`data-id="${d.id}"`);
FORM.saveSession=(v,d)=>{const o=castForm(v);if(d.id)Object.assign(byId(db.sessions,d.id),o);else db.sessions.push({id:nid(),...o});toast('تم حفظ الجلسة');closeOverlay();refresh()};
ACT.delSession=d=>confirmDlg('حذف هذه الجلسة؟',()=>{removeId(db.sessions,d.id);toast('تم الحذف');refresh()});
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
async function loadClient(id){
 const q={query:{client_id:id,limit:200}},base=`/api/clients/${id}`;
 return Promise.all([api('GET',base),api('GET',base+'/finance'),api('GET','/api/cases',q),api('GET','/api/invoices',q),
  api('GET','/api/execs',q),api('GET','/api/office-files',q),api('GET',base+'/attachments')]);
}
PAGES.client=async id=>{
 let data;
 try{data=await loadClient(id)}catch(e){if(isMissing(e))return notFound('العميل غير موجود','clients','العودة للعملاء');throw e}
 const [c,finance,cases,invoices,execs,offices,files]=data,tab=ui.tab.client;
 keep(c,files);
 let body='';
 if(tab==='cases')body=card('',clientCases(cases),{pad:false});
 if(tab==='invoices')body=card('',clientInvoices(invoices),{pad:false});
 if(tab==='exec')body=card('',clientExecs(execs),{pad:false});
 if(tab==='office')body=card('',clientOffice(offices),{pad:false});
 if(tab==='files')body=filesCard('مرفقات العميل',`/api/clients/${c.id}/attachments`,files,'لا توجد مرفقات للعميل.');
 return head({crumbs:[{t:'العملاء',go:'clients'},{t:c.name}],title:esc(c.name),sub:`${badge(lbl('ClientType',c.type))} <bdi class="num">${esc(c.phone||'')}</bdi>${c.email?' · '+esc(c.email):''}`,actions:`<button class="btn" data-act="editClient" data-id="${c.id}">${icon('edit',16)} تعديل</button>`})+
 clientStats(cases.length,finance)+tabsBar('client',[['cases','القضايا',cases.length],['invoices','الفواتير',invoices.length],['exec','التنفيذ',execs.length],['office','ملفات المكتب',offices.length],['files','المرفقات',files.length]],tab)+body};
CONNECTED.add('clients');CONNECTED.add('client');
/* ===== invoices ===== */
LIST.invoices=()=>{const s=ui.f.invoices.status,l=db.invoices.filter(i=>!s||(s==='paid'?i.paid>=i.amount:s==='partial'?i.paid>0&&i.paid<i.amount:i.paid===0));return table([{h:'العميل',f:i=>`<a data-go="client-${i.clientId}" class="cell-title">${esc(clientName(i.clientId))}</a><div class="small muted">${esc(C(i.caseId)?.title||'بدون قضية')}</div>`},{h:'التاريخ',f:i=>dt(i.date),cls:'hide-m'},{h:'القيمة',f:i=>money(i.amount)},{h:'المسدَّد',f:i=>`${money(i.paid)}<div style="width:90px;margin-top:4px">${progress(i.amount?i.paid/i.amount*100:0)}</div>`},{h:'المتبقي',f:i=>money(i.amount-i.paid)},{h:'الحالة',f:invBadge},{h:'',f:i=>rowBtns('editInvoice','delInvoice',i.id)}],l,{emptyText:'لا توجد فواتير'})};
PAGES.invoices=()=>{const t=sum(db.invoices,i=>i.amount),p=sum(db.invoices,i=>i.paid);return head({title:'الفواتير',sub:'متابعة الفواتير والمدفوعات والمبالغ المستحقة',actions:`<button class="btn primary" data-act="newInvoice">${icon('plus',16)} فاتورة جديدة</button>`})+`<div class="grid g3" style="margin-bottom:16px">${stat({l:'إجمالي الفواتير',v:money(t)})}${stat({l:'المحصّل',v:money(p),cls:'ok'})}${stat({l:'المستحق',v:money(t-p),cls:t-p?'bad':''})}</div><section class="card"><div class="toolbar">${seg('invFilter',[['','الكل'],['unpaid','غير مسدّدة'],['partial','جزئياً'],['paid','مسدّدة']],ui.f.invoices.status)}</div><div id="list">${LIST.invoices()}</div></section>`};
ACT.invFilter=d=>{ui.f.invoices.status=d.v;refresh()};
ACT.newInvoice=()=>openDrawer('فاتورة جديدة','saveInvoice',SCH.invoice,{date:today(),paid:0});
ACT.editInvoice=d=>openDrawer('تعديل الفاتورة','saveInvoice',SCH.invoice,byId(db.invoices,d.id),`data-id="${d.id}"`);
FORM.saveInvoice=(v,d)=>{const o=castForm(v);if(d.id)Object.assign(byId(db.invoices,d.id),o);else db.invoices.push({id:nid(),...o});toast('تم حفظ الفاتورة');closeOverlay();refresh()};
ACT.delInvoice=d=>confirmDlg('حذف هذه الفاتورة؟',()=>{removeId(db.invoices,d.id);toast('تم الحذف');refresh()});
/* ===== expenses ===== */
const caseExpAll=()=>db.cases.flatMap(c=>c.expenses.map(x=>({...x,caseId:c.id,caseTitle:c.title}))).sort((a,b)=>b.d.localeCompare(a.d));
PAGES.expenses=()=>{const tab=ui.f.expenses.tab,ot=sum(db.officeExpenses,x=>x.amount),ce=caseExpAll(),ct=sum(ce,x=>x.amount),m=today().slice(0,7),om=sum(db.officeExpenses.filter(x=>x.d.slice(0,7)===m),x=>x.amount);
 const body=tab==='office'?card('',table([{h:'التاريخ',f:x=>dt(x.d)},{h:'التصنيف',f:x=>badge(x.cat)},{h:'البيان',f:x=>esc(x.t)},{h:'المبلغ',f:x=>`<b>${money(x.amount)}</b>`},{h:'',f:x=>rowBtns('editOffExp','delOffExp',x.id)}],[...db.officeExpenses].sort((a,b)=>b.d.localeCompare(a.d)),{emptyText:'لا توجد مصاريف'}),{pad:false}):card('',table([{h:'التاريخ',f:x=>dt(x.d)},{h:'القضية',f:x=>`<a data-go="case-${x.caseId}">${esc(x.caseTitle)}</a>`},{h:'البيان',f:x=>esc(x.t)},{h:'المبلغ',f:x=>`<b>${money(x.amount)}</b>`},{h:'',f:x=>`<div class="rowact"><button class="btn ghost icon" data-act="delCaseExp" data-id="${x.caseId}" data-sid="${x.id}">${icon('trash',16)}</button></div>`}],ce,{emptyText:'لا توجد مصاريف على القضايا'}),{pad:false});
 return head({title:'المصاريف',sub:'مصاريف القضايا (مرتبطة بقضية) ومصاريف المكتب العامة (لا علاقة لها بالقضايا)',actions:`<button class="btn primary" data-act="${tab==='office'?'newOffExp':'newCaseExp'}">${icon('plus',16)} مصروف ${tab==='office'?'للمكتب':'على قضية'}</button>`})+`<div class="grid g4" style="margin-bottom:16px">${stat({l:'مصاريف المكتب العامة',v:money(ot)})}${stat({l:'مصاريف المكتب هذا الشهر',v:money(om)})}${stat({l:'مصاريف القضايا',v:money(ct)})}${stat({l:'إجمالي المصاريف',v:money(ot+ct)})}</div><div style="margin-bottom:14px">${seg('expTab',[['office','🏢 مصاريف المكتب العامة'],['case','⚖ مصاريف القضايا']],tab)}</div>${body}`};
ACT.expTab=d=>{ui.f.expenses.tab=d.v;refresh()};
ACT.newExpense=()=>{ui.f.expenses.tab='office';go('expenses');ACT.newOffExp()};
ACT.newOffExp=()=>openDrawer('مصروف مكتب جديد','saveOffExp',SCH.officeExp,{d:today()});
ACT.editOffExp=d=>openDrawer('تعديل المصروف','saveOffExp',SCH.officeExp,byId(db.officeExpenses,d.id),`data-id="${d.id}"`);
FORM.saveOffExp=(v,d)=>{const o=castForm(v);if(d.id)Object.assign(byId(db.officeExpenses,d.id),o);else db.officeExpenses.push({id:nid(),...o});toast('تم حفظ المصروف');closeOverlay();refresh()};
ACT.delOffExp=d=>confirmDlg('حذف هذا المصروف؟',()=>{removeId(db.officeExpenses,d.id);refresh()});
ACT.newCaseExp=()=>openDrawer('مصروف على قضية','saveCaseExp',SCH.caseExp,{d:today(),caseId:db.cases[0]?.id});
FORM.saveCaseExp=v=>{const o=castForm(v);C(o.caseId).expenses.push({id:nid(),d:o.d,t:o.t,amount:o.amount});toast('تم حفظ المصروف');closeOverlay();refresh()};
ACT.delCaseExp=d=>confirmDlg('حذف هذا المصروف؟',()=>{removeId(C(d.id).expenses,d.sid);refresh()});
