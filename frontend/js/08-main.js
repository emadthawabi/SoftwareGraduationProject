'use strict';
/* ===== boot ===== */
/* runs after a successful login (or when the cookies are still valid) */
async function startApp(){
 try{
  if(ME.must_change_password)return showChangePassword();
  await loadMeta();
  buildShell();
  await renderPage();
 }catch(e){fail(e)}
}
async function boot(){
 try{setUser(await api('GET','/api/auth/me'))}
 catch(e){if(!e.handled)showLogin(errorText(e));return}
 await startApp();
}
window.addEventListener('hashchange',()=>{window.__keepScroll=false;renderPage();window.scrollTo(0,0);window.__keepScroll=true});
window.appReady=boot();
