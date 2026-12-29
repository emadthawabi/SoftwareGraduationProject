"""B-3: an id that does not exist is answered like another office's id (422), never with a crash."""
import uuid

from tests.test_frontend_smoke import post


def test_unknown_and_foreign_ids_give_the_same_answer(admin_client, seed):
    case = post(admin_client, "/api/cases", title="t", internal_no="U-1")
    stage = post(admin_client, f"/api/cases/{case['id']}/stages", level="first_instance")["id"]
    records = {
        "stages": stage,
        "sessions": post(admin_client, f"/api/stages/{stage}/sessions", scheduled_at="2026-05-01T08:00:00Z")["id"],
        "judgments": post(admin_client, f"/api/stages/{stage}/judgments", kind="judgment", issued_on="2026-05-01")["id"],
        "deadlines": post(admin_client, f"/api/matters/{case['id']}/deadlines", kind="appeal")["id"],
        "procedures": post(admin_client, f"/api/matters/{case['id']}/procedures", text="t", done_on="2026-05-01")["id"],
        "required": post(admin_client, f"/api/matters/{case['id']}/required", text="t")["id"],
        "tasks": post(admin_client, f"/api/matters/{case['id']}/tasks", text="t")["id"],
    }
    fields = [("stages", "previous_stage_id"), ("sessions", "attending_lawyer_id"), ("sessions", "previous_session_id"),
              ("sessions", "minutes_attachment_id"), ("judgments", "copy_attachment_id"), ("deadlines", "judgment_id"),
              ("procedures", "stage_id"), ("required", "attachment_id"), ("tasks", "attachment_id"),
              ("tasks", "assignee_id")]
    foreign = str(seed["other_admin"].id)
    for kind, field in fields:
        url = f"/api/{kind}/{records[kind]}"
        response = admin_client.patch(url, json={field: str(uuid.uuid4())})
        assert response.status_code == 422, f"{kind}.{field}: {response.status_code} {response.text}"
        if field in ("attending_lawyer_id", "assignee_id"):
            assert admin_client.patch(url, json={field: foreign}).json() == response.json()
    both = {"attending_lawyer_id": str(seed["admin"].id), "substituting_for_id": str(uuid.uuid4())}
    assert admin_client.patch(f"/api/sessions/{records['sessions']}", json=both).status_code == 422
