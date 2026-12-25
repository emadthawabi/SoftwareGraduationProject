from tests.conftest import login, make_user, new_client


def test_directory_needs_login(anon):
    assert anon.get("/api/users/directory").status_code == 401


def test_any_user_sees_active_colleagues_sorted_by_name(lawyer_client, db_session, seed):
    make_user(db_session, seed["office"], "zaid@example.com", "lawyer")
    make_user(db_session, seed["office"], "bara@example.com", "secretary")
    gone = make_user(db_session, seed["office"], "gone@example.com", "lawyer")
    gone.is_active = False
    db_session.commit()

    response = lawyer_client.get("/api/users/directory")
    assert response.status_code == 200
    people = response.json()
    assert [p["name"] for p in people] == ["admin", "bara", "lawyer", "zaid"]
    assert all(set(p) == {"id", "name", "role"} for p in people)


def test_directory_needs_changed_password(db_session, seed):
    make_user(db_session, seed["office"], "new@example.com", "lawyer", must_change_password=True)
    db_session.commit()
    client = new_client()
    assert login(client, "new@example.com").status_code == 200
    assert client.get("/api/users/directory").status_code == 403
