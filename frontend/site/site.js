'use strict';
/* What is still to be decided, in one place. An empty phone is not shown. The name is also written in the
   HTML files, for search engines: change it there too. */
const SITE={name:'نظام إدارة مكاتب المحاماة',phone:''};
for(const el of document.querySelectorAll('[data-site=name]'))el.textContent=SITE.name;
if(SITE.phone)for(const el of document.querySelectorAll('[data-site=phone]')){
 el.innerHTML='<bdi dir="ltr"></bdi>';el.firstChild.textContent=SITE.phone;el.href='tel:'+SITE.phone.replace(/[^+0-9]/g,'');el.hidden=false}
/* ===== the trial form ===== */
const form=document.querySelector('#trial');
const CHECKS={name:[v=>v,'اكتب اسمك'],office_name:[v=>v,'اكتب اسم المكتب'],phone:[v=>/^[+0-9٠-٩()\-\s]{7,}$/.test(v),'اكتب رقم هاتف صحيحاً، مثل 0599123456'],
 city:[v=>v,'اكتب المدينة'],email:[v=>/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v),'اكتب بريداً إلكترونياً صحيحاً، مثل name@example.com']};
function showError(name,text){
 const input=form.elements[name],box=input.closest('.f');box.querySelector('.err')?.remove();
 input.toggleAttribute('aria-invalid',false);input.removeAttribute('aria-describedby');
 if(!text)return;
 const el=document.createElement('span');el.className='err';el.id='err-'+name;el.textContent=text;box.append(el);
 input.setAttribute('aria-invalid','true');input.setAttribute('aria-describedby',el.id)}
if(form){
 const message=form.querySelector('.formmsg'),button=form.querySelector('.btn');
 form.addEventListener('input',e=>{if(CHECKS[e.target.name])showError(e.target.name,'')});
 form.addEventListener('submit',async e=>{e.preventDefault();
  const v=Object.fromEntries([...new FormData(form)].map(([k,x])=>[k,x.trim()]));
  const wrong=Object.keys(CHECKS).filter(k=>{const bad=!CHECKS[k][0](v[k]);showError(k,bad?CHECKS[k][1]:'');return bad});
  message.hidden=true;
  if(wrong.length)return form.elements[wrong[0]].focus();
  button.disabled=true;
  let text='تعذّر الاتصال. تحقق من الإنترنت ثم أعد المحاولة.';
  try{
   const res=await fetch('/api/trial-requests',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(v)});
   if(res.ok){form.hidden=true;const done=document.querySelector('#done');done.hidden=false;done.focus();return}
   text=res.status===429?'وصلتنا طلبات كثيرة من هذا العنوان. أعد المحاولة بعد بضع دقائق.':res.status===422?'بعض البيانات غير صحيحة. راجعها ثم أعد المحاولة.':'حدث خطأ لدينا ولم يصل الطلب. أعد المحاولة بعد قليل.';
  }catch{}
  finally{button.disabled=false}
  message.textContent=text;message.hidden=false})}
