"""The public pages (/site/) and the owner page (/owner/): what they load and what they say."""
import re

import pytest

PUBLIC = ("", "trial.html", "privacy.html", "terms.html")


def links(html):
    return [link for link in re.findall(r'(?:href|src)="([^"#]+)"', html) if not link.startswith(("tel:", "http"))]


@pytest.mark.parametrize("page", PUBLIC)
def test_every_file_and_link_of_a_public_page_exists(anon, page):
    response = anon.get(f"/site/{page}")
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/html")
    assert 'lang="ar" dir="rtl"' in response.text
    found = links(response.text)
    assert "site.css" in found and "site.js" in found
    for link in found:
        assert anon.get(link if link.startswith("/") else f"/site/{link}").status_code == 200, link


def test_nothing_unfinished_on_the_selling_pages(anon):
    for page in ("", "trial.html"):
        assert "[" not in re.sub(r"<[^>]+>", "", anon.get(f"/site/{page}").text)
    # these two say themselves that they are drafts, until a lawyer has completed them
    for page in ("privacy.html", "terms.html"):
        text = anon.get(f"/site/{page}").text
        assert ("مسودة" in text) == ("[" in re.sub(r"<[^>]+>", "", text))


def test_the_form_sends_what_the_api_expects(anon):
    from app.platform.schemas import TrialRequestIn

    names = set(re.findall(r'<(?:input|select) name="(\w+)"', anon.get("/site/trial.html").text))
    assert names == set(TrialRequestIn.model_fields)


def test_the_owner_page_is_apart(anon):
    response = anon.get("/owner/")
    assert response.status_code == 200 and "noindex" in response.text
    assert set(links(response.text)) == {"../css/style.css", "../js/02-core.js", "owner.js"}
    script = anon.get("/owner/owner.js").text
    assert set(re.findall(r"/api/\w+", script)) == {"/api/platform"}
    assert "/owner" not in anon.get("/site/").text  # the public pages do not point at it
