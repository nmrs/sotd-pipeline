"""Tests for checking the links that new soap proposals cite."""

import json
from datetime import datetime, timezone

import pytest

from sotd.match.tools import proposal_links
from sotd.match.tools.proposal_links import add_listings, check_link, check_links, in_catalog
from sotd.store_feeds.client import FetchError, Response
from sotd.store_feeds.db import FeedIndex, Product
from sotd.store_feeds.run import latest_path


def page(title="", *, og_title="", image="", body=""):
    og = f'<meta property="og:title" content="{og_title}">' if og_title else ""
    og += f"<meta content='{image}' property='og:image'>" if image else ""
    return f"<html><head><title>{title}</title>{og}</head><body>{body}</body></html>"


def serve(text="", status=200):
    return lambda _url: Response(status, text)


NOW = datetime(2026, 12, 30, tzinfo=timezone.utc)
URL = "https://store.example/products/yue"


def test_scent_in_title_is_found_with_photo():
    html = page("Yue &ndash; Shave Soap", image="//cdn.example/yue.jpg?a=1&amp;b=2")
    check = check_link("Yue", URL, get=serve(html))
    assert (check.status, check.title) == ("found", "Yue – Shave Soap")
    assert check.image_url == "https://cdn.example/yue.jpg?a=1&b=2"


def test_title_comparison_ignores_accents_apostrophes_and_double_escaping():
    html = page("WSDB | MacDuff&amp;#39;s - Santa&amp;#39;s Fougere")
    assert check_link("Santa’s Fougère", URL, get=serve(html)).status == "found"


def test_social_title_counts_too():
    assert check_link("Yue", URL, get=serve(page("Shop", og_title="Yue soap"))).status == "found"


def test_scent_only_in_page_text_is_mentioned():
    html = page("Shave Soaps", body="<p>New: <b>Stockyard</b> Barber</p>")
    assert check_link("Stockyard Barber", URL, get=serve(html)).status == "mentioned"


def test_scent_only_in_a_script_is_not_mentioned():
    html = page("Home", body='<script>var x = "Yue"</script><style>.yue{}</style>')
    assert check_link("Yue", URL, get=serve(html)).status == "not_mentioned"


def test_part_of_a_word_does_not_count():
    assert check_link("Ash", URL, get=serve(page("Wash", body="washing"))).status == "not_mentioned"


def test_parenthetical_that_is_part_of_the_name_is_found():
    # "Mûir(e) Wood": the "(e)" is part of the name, and the page's title
    # keeps it.
    assert (
        check_link("Mûir(e) Wood", URL, get=serve(page("Mûir(e) Wood Shaving Soap"))).status
        == "found"
    )


def test_parenthetical_the_page_drops_is_still_found():
    # "Raudr Reyk (Red Smoke)": the parenthetical is a gloss, and the
    # page's title omits it.
    assert (
        check_link("Raudr Reyk (Red Smoke)", URL, get=serve(page("Raudr Reyk Shaving Soap"))).status
        == "found"
    )


@pytest.mark.parametrize("status", [404, 410])
def test_missing_page_is_gone_and_shows_no_photo(status):
    check = check_link("Yue", URL, get=serve(page("Yue 404", image="/logo.png"), status))
    assert (check.status, check.image_url) == ("gone", "")


@pytest.mark.parametrize("status", [403, 429, 500])
def test_refused_page_is_unknown(status):
    check = check_link("Yue", URL, get=serve(page("Yue"), status))
    assert (check.status, check.detail) == ("unknown", f"HTTP {status}")


def test_no_answer_is_unknown():
    def get(_url):
        raise FetchError("timed out")

    check = check_link("Yue", URL, get=get)
    assert (check.status, check.detail) == ("unknown", "timed out")


@pytest.mark.parametrize("url", ["", "ftp://x.example/a", "javascript:alert(1)", "n/a"])
def test_unusable_link_is_never_opened(url):
    def get(_url):
        raise AssertionError("opened")

    assert check_link("Yue", url, get=get).status == "no_link"


def test_plain_http_link_is_opened_over_https():
    seen = []

    def get(url):
        seen.append(url)
        return Response(200, page("Yue"))

    check_link("Yue", "http://store.example/yue", get=get)
    assert seen == ["https://store.example/yue"]


@pytest.mark.parametrize("image", ["javascript:alert(1)", "data:image/png;base64,AA"])
def test_only_web_images_are_shown(image):
    assert check_link("Yue", URL, get=serve(page("Yue", image=image))).image_url == ""


def test_same_link_is_opened_once():
    seen = []

    def get(url):
        seen.append(url)
        return Response(200, page("Yue and Mellon"))

    proposals = [{"model": m, "source_url": URL} for m in ("Yue", "Mellon", "Brutish")]
    checks = check_links(proposals, get=get)
    assert [c.status for c in checks] == ["found", "found", "not_mentioned"]
    assert seen == [URL]


def test_in_catalog_ignores_case_and_accents():
    catalog = {"Stirling Soap Co.": {"scents": {"Fougère": {"patterns": ["x"]}}}, "Bare": {}}
    assert in_catalog(catalog, "stirling soap co", "FOUGERE")
    assert not in_catalog(catalog, "Stirling Soap Co.", "Yue")
    assert not in_catalog(catalog, "Bare", "Yue")


def proposal(model, **extra):
    base = {"type": "new_scent", "field": "soap", "brand": "B", "model": model, "source_url": URL}
    return base | extra


@pytest.fixture
def data_dir(tmp_path):
    (tmp_path / "proposed").mkdir()
    proposals = [
        proposal("Dead"),
        proposal("Yue"),
        proposal("Added"),
        proposal("Rejected", _status="rejected"),
        proposal("Pattern", type="new_pattern"),
        proposal("Razor", field="razor"),
    ]
    path = tmp_path / "proposed" / "2026-12.json"
    path.write_text(json.dumps({"proposals": proposals}))
    (tmp_path / "soaps.yaml").write_text("B:\n  patterns: [b]\n  scents:\n    Added: {}\n")
    return tmp_path


def test_cli_lists_links_that_need_another_search(data_dir, monkeypatch, capsys):
    monkeypatch.setattr(proposal_links, "_open", serve(page("Yue")))
    args = ["--month", "2026-12", "--data-dir", str(data_dir), "--json"]
    assert proposal_links.main(args) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["checked"] == 2
    assert [(p["index"], p["model"], p["status"]) for p in out["needs_search"]] == [
        (0, "Dead", "not_mentioned")
    ]


def test_cli_missing_month(tmp_path, capsys):
    assert proposal_links.main(["--month", "2020-01", "--data-dir", str(tmp_path)]) == 1
    assert "2020-01" in capsys.readouterr().err


@pytest.fixture
def store_index(data_dir):
    path = latest_path(data_dir)
    path.parent.mkdir()
    names = {"dead": "B Dead Shaving Soap", "splash": "B Yue Aftershave Splash"}
    with FeedIndex(path) as index:
        products = [
            Product(handle, title, "B", "", "", f"https://cdn.example/{handle}")
            for handle, title in names.items()
        ]
        index.save_store("shop.example", products, error=None, now=NOW)
    return data_dir


def test_store_listing_confirms_a_soap_whose_link_is_dead(store_index):
    soaps = [proposal("Dead"), proposal("Yue")]
    checks = add_listings(store_index, soaps, check_links(soaps, get=serve("", 404)))
    assert [(c.status, c.listed_url) for c in checks] == [
        ("gone", "https://shop.example/products/dead"),
        ("gone", ""),  # an aftershave does not prove a soap
    ]
    assert [c.confirmed for c in checks] == [True, False]
    assert [c.image_url for c in checks] == ["https://cdn.example/dead", ""]


def test_without_a_store_index_nothing_is_listed(data_dir):
    soaps = [proposal("Dead")]
    checks = check_links(soaps, get=serve("", 404))
    assert add_listings(data_dir, soaps, checks) == checks


def test_cli_does_not_search_again_for_a_listed_soap(store_index, monkeypatch, capsys):
    monkeypatch.setattr(proposal_links, "_open", serve("", 404))
    proposal_links.main(["--month", "2026-12", "--data-dir", str(store_index), "--json"])
    needs = json.loads(capsys.readouterr().out)["needs_search"]
    assert [p["model"] for p in needs] == ["Yue"]


def test_wsdb_page_alone_does_not_confirm():
    """Anyone can add an entry to the Wet Shaving Database."""
    url = "https://www.wetshavingdatabase.com/software/b-yue-soap/"
    check = check_link("Yue", url, get=serve(page("WSDB | B - Yue")))
    assert (check.status, check.confirmed) == ("wsdb", False)


def test_wsdb_page_that_names_the_soap_only_in_its_text_is_still_wsdb():
    url = "https://wetshavingdatabase.com/brand/b/"
    assert check_link("Yue", url, get=serve(page("WSDB | B", body="Yue"))).status == "wsdb"


def test_cli_searches_again_for_a_soap_only_wsdb_knows(data_dir, monkeypatch, capsys):
    path = data_dir / "proposed" / "2026-12.json"
    wsdb = proposal("Yue", source_url="https://wetshavingdatabase.com/software/b-yue-soap/")
    path.write_text(json.dumps({"proposals": [wsdb]}))
    monkeypatch.setattr(proposal_links, "_open", serve(page("WSDB | B - Yue")))
    proposal_links.main(["--month", "2026-12", "--data-dir", str(data_dir), "--json"])
    needs = json.loads(capsys.readouterr().out)["needs_search"]
    assert [(p["model"], p["status"]) for p in needs] == [("Yue", "wsdb")]


def test_a_store_listing_replaces_a_dead_link_as_proof(store_index):
    soaps = [proposal("Dead")]
    (check,) = add_listings(store_index, soaps, check_links(soaps, get=serve("", 404)))
    assert check.proof(URL) == "https://shop.example/products/dead"


SEEN = "B Yue F Base Shave Soap"


def test_dropped_listing_that_a_search_showed_confirms_the_soap():
    (check,) = check_links([proposal("Yue", seen_title=SEEN)], get=serve("", 404))
    assert (check.status, check.confirmed, check.listed_title) == ("gone", True, SEEN)
    assert check.proof(URL) == URL


@pytest.mark.parametrize(
    "extra",
    [
        {"seen_title": "B Mellon Shave Soap"},
        {"seen_title": "B Yue Aftershave Splash"},
        {"seen_title": SEEN, "source_url": "https://wetshavingdatabase.com/software/b-yue-soap/"},
    ],
)
def test_seen_title_must_be_a_store_listing_of_the_soap(extra):
    (check,) = check_links([proposal("Yue", **extra)], get=serve("", 404))
    assert not check.confirmed


def test_seen_title_does_not_vouch_for_a_page_that_opens_without_the_soap():
    (check,) = check_links([proposal("Yue", seen_title=SEEN)], get=serve(page("Home")))
    assert (check.status, check.confirmed) == ("not_mentioned", False)


def test_product_option_is_mentioned():
    for option in ("Bamboo + Teakwood", r"Bamboo \u0026 Teakwood"):
        script = f'<script>{{"id":4,"public_title":"{option}"}}</script>'
        check = check_link("Bamboo & Teakwood", URL, get=serve(page("Shave Soaps", body=script)))
        assert check.status == "mentioned", option


def test_and_in_a_scent_may_be_written_as_a_sign():
    for title in ("Oak + Moss", "Oak & Moss", "Oak and Moss", "Oak, Moss"):
        assert check_link("Oak & Moss", URL, get=serve(page(title))).status == "found", title
    assert check_link("Sandalwood", URL, get=serve(page("Sand and wood"))).status != "found"
