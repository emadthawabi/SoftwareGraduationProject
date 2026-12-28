from tests.test_attachments import add


def test_root_serves_the_frontend(anon):
    response = anon.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<html" in response.text


def test_scripts_and_styles_are_served(anon):
    script = anon.get("/js/02-core.js")
    assert script.status_code == 200 and "javascript" in script.headers["content-type"]
    style = anon.get("/css/style.css")
    assert style.status_code == 200 and style.headers["content-type"].startswith("text/css")


def test_browsers_check_for_new_frontend_files(anon):
    for url in ("/", "/js/02-core.js", "/css/style.css"):
        first = anon.get(url)
        assert first.headers["cache-control"] == "no-cache", url
        again = anon.get(url, headers={"If-None-Match": first.headers["etag"]})
        assert again.status_code == 304 and again.headers["cache-control"] == "no-cache", url
    font = anon.get("/fonts/ibm-plex-sans-arabic-arabic-400-normal.woff2")
    assert font.status_code == 200 and "cache-control" not in font.headers


def test_api_still_answers_json(anon):
    assert anon.get("/api/health").json() == {"status": "ok"}
    assert anon.get("/api/nope").status_code == 404


def test_security_headers_on_api_and_static(anon):
    for url in ("/api/health", "/", "/js/02-core.js", "/api/nope"):
        headers = anon.get(url).headers
        assert headers["x-content-type-options"] == "nosniff", url
        assert headers["x-frame-options"] == "DENY", url
        assert headers["referrer-policy"] == "same-origin", url
        assert "script-src 'self';" in headers["content-security-policy"], url


def test_attachment_download_has_nosniff_once(lawyer_client):
    item = add(lawyer_client)
    response = lawyer_client.get(f"/api/attachments/{item['id']}/file")
    assert response.status_code == 200
    assert response.headers.get_list("x-content-type-options") == ["nosniff"]


def test_tests_and_notes_are_not_served(anon):
    for url in ("/tests/render_smoke.mjs", "/tests/README.md", "/README.md"):
        assert anon.get(url).status_code == 404, url


def test_swagger_pages_skip_the_content_policy(anon):
    docs = anon.get("/docs")
    assert docs.status_code == 200 and "content-security-policy" not in docs.headers
    assert docs.headers["x-frame-options"] == "DENY"
    assert "content-security-policy" in anon.get("/api/health").headers


def test_attachment_file_may_be_framed_by_our_own_pages(lawyer_client):
    from tests.test_attachments import add

    item = add(lawyer_client)
    headers = lawyer_client.get(f"/api/attachments/{item['id']}/file?inline=true").headers
    assert headers["x-frame-options"] == "SAMEORIGIN"
    assert headers["content-security-policy"] == "frame-ancestors 'self'"
    assert lawyer_client.get("/api/health").headers["x-frame-options"] == "DENY"
