"""Security rules of the frontend, run in Node against the real app (see frontend/tests/README.md)."""
from tests.test_frontend_smoke import admin_routes, pytestmark, routes, run_smoke, seed_admin_data, seed_data  # noqa: F401

SOME_ID = "11111111-1111-1111-1111-111111111111"

# press every button of the page that opens a drawer or a dialog, and look at what it wrote
OPEN_OVERLAYS = r"""
 const decode=s=>s.replace(/&quot;/g,'"').replace(/&#39;/g,"'").replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&amp;/g,'&');
 const html=$('#page').innerHTML,found=[],done=new Set();
 for(const [tag] of html.matchAll(/<(?:button|a)\b(?:[^>"]|"[^"]*")*>/g)){
  const data=Object.fromEntries([...tag.matchAll(/\bdata-([a-z]+)="([^"]*)"/g)].map(m=>[m[1],decode(m[2])]));
  const act=data.act;
  if(!/^(new|edit|del|itemEdit|itemDel|void|verify|close(Deadline)$|allocate|release|cancel|issue|postpone|archive|rename|reset|deactivate|remove|viewFile)/.test(act||'')||done.has(act+data.sub))continue;
  done.add(act+data.sub);
  $('#overlay').innerHTML='';
  await ACT[act](data,{closest:()=>null});
  if($('#overlay').innerHTML.includes('<x-inj'))found.push('the overlay of '+act+' holds markup from an id');
 }
 return found;
"""


def test_ids_from_the_api_never_become_markup(admin_client):
    ids = seed_data(admin_client)
    seed_admin_data(admin_client)
    pages = [r["route"] if isinstance(r, dict) else r for r in [*routes(ids), *admin_routes()]]
    run_smoke([{"route": r, "hostile": True, "html_absent": ["<x-inj"], "run": OPEN_OVERLAYS} for r in pages])


def test_search_results_escape_ids(admin_client):
    seed_data(admin_client)
    run_smoke([{"route": "#dashboard", "hostile": True, "html_absent": ["<x-inj"], "run": """
        $('#gs').value='الخالدي';await gsearchNow('الخالدي');
        return $('#gresults').innerHTML.includes('ritem')?[]:['no search results'];"""}])


def test_a_link_with_a_made_up_id_makes_no_request(admin_client):
    run_smoke([{"route": f"#{page}-../attachments/{SOME_ID}/file", "expect": ["ربما حُذف"],
                "no_requests": ["attachments", "/api/invoices/", "/api/receipts/", "/api/cases/", "/api/execs/",
                                "/api/clients/", "/api/office-files/", "/api/matters/"]}
               for page in ("case", "client", "invoice", "receipt", "exec", "office")])


def test_api_refuses_paths_that_go_elsewhere(admin_client):
    run_smoke([{"route": "#dashboard", "run": r"""
        const out=[];
        for(const p of ['/api/matters/../users?x=/tasks','/api/invoices/..%2Fusers','/api/x/%2e%2E/y','/api//users',
          '/api/a\\b','/api/a%5cb','/api/users?x=','/api/.\t./users']){
         const n=requestLog.length;
         try{await api('POST',p,{body:{}});out.push('accepted '+p)}catch(e){}
         if(requestLog.length!==n)out.push('sent '+p);
        }
        const text=new Response('{"id":1}',{headers:{'Content-Type':'text/plain'}});
        if(await readJson(text)!==null)out.push('a text file was read as data');
        return out;"""}])


# the page's fetch is replaced, so the answers come from here
FAKE_SERVER = r"""
 const real=fetch,calls=[],out=[];let script={},locked=0;
 globalThis.navigator={locks:{request:(name,fn)=>{locked++;return fn()}}};
 const answer=([status,data])=>new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json'}});
 globalThis.fetch=async(url)=>{const path=String(url).split('?')[0];calls.push(path);
  const list=script[path];return answer(list.length>1?list.shift():list[0])};
 const run=async s=>{script=s;calls.length=0;try{return await api('GET','/api/clients')}catch(e){return 'error '+e.status}};
 const gone=[401,{detail:'Not authenticated'}],refreshes=()=>calls.filter(p=>p==='/api/auth/refresh').length;
"""


def test_two_tabs_refreshing_do_not_log_out(admin_client):
    run_smoke([{"route": "#dashboard", "run": FAKE_SERVER + r"""
        // another tab renewed the login while this one waited: repeat only
        let got=await run({'/api/clients':[gone,[200,'data']],'/api/auth/me':[[200,ME]]});
        if(got!=='data'||refreshes())out.push('another tab had refreshed: '+got+' '+calls);
        got=await run({'/api/clients':[gone,[200,'data']],'/api/auth/me':[gone],'/api/auth/refresh':[[409,{detail:'Refresh already done'}]]});
        if(got!=='data'||SCREEN)out.push('409 was not treated as success: '+got);
        if(locked!==2)out.push('the refresh did not take the lock');
        got=await run({'/api/clients':[gone],'/api/auth/me':[gone],'/api/auth/refresh':[[409,{}]]});
        if(got!=='error 401'||SCREEN!=='login'||refreshes()!==1||calls.length!==4)out.push('no end: '+got+' '+calls);
        globalThis.fetch=real;return out;"""}])


def test_the_page_reloads_for_logout_and_another_user(admin_client):
    run_smoke([{"route": "#dashboard", "run": f"""
        const out=[],me=ME;
        channel.onmessage({{data:{{user:me.id}}}});
        if(reloadCount())out.push('reloaded for the same user');
        channel.onmessage({{data:{{user:'{SOME_ID}'}}}});
        if(reloadCount()!==1)out.push('no reload when another tab changed the user');
        if(setUser({{...me,id:'{SOME_ID}'}})||reloadCount()!==2)out.push('no reload for another user');
        if(ME.id!==me.id)out.push('the other user was taken over without a reload');
        await ACT.logout();
        if(reloadCount()!==3||channel.posted.at(-1).user!==null)out.push('logout did not reload or tell the other tabs');
        return out;"""}])


def test_password_length_and_new_error_texts(admin_client):
    run_smoke([{"route": "#dashboard", "run": """
        const out=PASSWORD_MIN===10?[]:['minimum is not 10'];
        for(const x of ['Use change password for your own account','The office needs at least one active admin',
          'You cannot activate yourself','Too many attempts, try again later','This file has invoices or payments: archive it instead',
          'This client has invoices or receipts','Request too large','Text contains characters that are not allowed',
          'Some of the values are not valid','Request from another site was refused',
          'The file content does not match its type','The office has no storage space left',
          'The server is out of storage space','Internal server error'])
         if(textOf(x)===x)out.push('not translated: '+x);
        return out;"""}])
