"""Long lists: the first rows, then a button for more."""
from tests.test_clients import create as create_client
from tests.test_frontend_smoke import pytestmark, run_smoke  # noqa: F401


def test_every_row_of_a_long_list_can_be_reached(admin_client):
    for number in range(205):
        create_client(admin_client, name=f"client {number:03}")
    run_smoke([{"route": "#clients", "expect": ["client 099", "عرض المزيد"], "run": r"""
        const out=[],list=async()=>LIST.clients(),button={classList:{add(){}}};
        const check=(name,ok)=>{if(!ok)out.push(name)};
        let html=await list();
        check('first part',!html.includes('client 100'));
        await ACT.moreRows({p:'clients'},button);
        html=await list();
        check('second part',html.includes('client 199')&&!html.includes('client 200')&&html.includes('عرض المزيد'));
        await ACT.moreRows({p:'clients'},button);
        html=await list();
        check('all rows',html.includes('client 204')&&!html.includes('عرض المزيد'));
        ui.f.clients.q='client 1';
        html=await list();
        check('a search starts from the first rows',html.includes('client 100'));
        ui.f.clients.q='';
        html=await list();
        check('back to the first rows',!html.includes('client 100'));
        check('selects hold everything',(await loadClients()).length===205);
        return out;"""}])
