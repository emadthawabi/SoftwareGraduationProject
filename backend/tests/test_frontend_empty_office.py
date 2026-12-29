"""A new office has no clients and no files: every form must still lead somewhere."""
from tests.test_clients import create as create_client
from tests.test_frontend_smoke import pytestmark, run_smoke  # noqa: F401

OVERLAY = """
 const out=[],check=(name,ok)=>{if(!ok)out.push(name)};
 const open=async(act,data={})=>{$('#overlay').innerHTML='';await ACT[act](data);return $('#overlay').innerHTML};
 const field=(html,name)=>html.match(new RegExp(`<label class="fld[^>]*>(?:(?!</label>).)*name="${name}"[^>]*>`,'s'))?.[0]||'';
"""


def test_forms_offer_a_new_client(admin_client):
    run_smoke([{"route": "#dashboard", "run": OVERLAY + """
        for(const act of ['newCase','newExec','newOffice','newReceipt']){
         const html=await open(act),name=field(html,'new_client');
         check(act+' chooses the new client',/value="new" selected/.test(html));
         check(act+' asks for the name',name&&!name.includes('hidden')&&!name.includes('disabled'));
        }
        return out;"""}])


def test_with_clients_the_new_one_is_only_a_choice(admin_client):
    create_client(admin_client)
    run_smoke([{"route": "#dashboard", "run": OVERLAY + """
        for(const act of ['newCase','newExec','newOffice','newReceipt']){
         const html=await open(act),name=field(html,'new_client');
         check(act+' offers it',/value="new" >/.test(html)&&!/value="new" selected/.test(html));
         // disabled: a hidden required field would stop the form without a message
         check(act+' hides the name',name.includes('hidden')&&name.includes('disabled'));
        }
        return out;"""}])


def test_forms_that_need_a_file_ask_for_it_first(admin_client):
    run_smoke([{"route": "#dashboard", "run": OVERLAY + """
        for(const [act,data] of [['newSession',{}],['newInvoice',{}],['newExpense',{scope:'matters'}]]){
         const html=await open(act,data);
         check(act+' opens no form',!html.includes('<form'));
         check(act+' offers a case',html.includes('data-act="newCase"'));
        }
        check('an expense of the office needs no file',(await open('newExpense')).includes('<form'));
        return out;"""}])


def test_the_buttons_of_a_read_only_office_exist(admin_client):
    """The list names real buttons, and none that changes something."""
    run_smoke([{"route": "#dashboard", "run": """
        const out=[...LOOKING].filter(act=>!ACT[act]).map(act=>act+' does not exist');
        for(const act of Object.keys(ACT))if(/^(new|edit|del|archive|void|issue|cancel|remove|release|verify|item)/.test(act)&&LOOKING.has(act))out.push(act+' changes something');
        return out;"""}])
