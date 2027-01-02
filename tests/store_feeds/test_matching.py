"""Tests for matching soaps to store listings."""

import pytest

from sotd.store_feeds.client import FetchError, Response
from sotd.store_feeds.db import Listing, Product
from sotd.store_feeds.matching import Matcher, link_status


def listing(title, vendor="", *, store="shop.com", product_type="", gone=False, image="", at=""):
    handle = title.lower().replace(" ", "-")
    product = Product(handle, title, vendor, product_type, at, image)
    return Listing(store, product, "2026-12-01", "2026-12-02", gone)


def test_finds_listing_that_keeps_a_parenthetical_in_its_name():
    # "Mûir(e) Wood": the "(e)" is part of the name, and the store's title
    # keeps it, so the stripped phrase "muir wood" never appears in it.
    [match] = Matcher([listing("Mûir(e) Wood Shaving Soap", "Barrister and Mann")]).find(
        "Barrister and Mann", "Mûir(e) Wood"
    )
    assert (match.is_shave_soap, match.is_exact_scent) == (True, True)
    # "(Desas)sossego": the listing was found, but the kept prefix word sat
    # next to the stripped scent and counted as a foreign neighbor.
    [match] = Matcher([listing("WestMan (Desas)sossego Shaving Soap", "WestMan")]).find(
        "WestMan", "(Desas)sossego"
    )
    assert (match.is_shave_soap, match.is_exact_scent) == (True, True)


def test_still_finds_listing_that_drops_the_parenthetical():
    # "Raudr Reyk (Red Smoke)": the parenthetical is a gloss, and the
    # store's title omits it.
    [match] = Matcher([listing("Maker Raudr Reyk Shaving Soap", "Maker")]).find(
        "Maker", "Raudr Reyk (Red Smoke)"
    )
    assert (match.is_shave_soap, match.is_exact_scent) == (True, True)


@pytest.mark.parametrize(
    ("brand", "scent", "title", "vendor"),
    [
        (
            "Little Sugar Soap Co.",
            "Fougère aux Arcs",
            "Little Sugar Soap Co. Fougere aux Arcs Shaving Soap 4oz",
            "",
        ),
        (
            "Hendrix Classics & Co",
            "Urban Cowboy",
            "Hendrix Classics and Co Urban Cowboy Shave Soap",
            "",
        ),
        ("MacDuff's Soap Company", "Bad Santa", "MacDuffs Soap Company Bad Santa", ""),
        ("Stirling Soap Co.", "Yue", "Yue Shave Soap 3oz", "Stirling Soap Company"),
        ("DentonMajik", "Seagoer", "Denton Majik Seagoer Shave Soap", ""),
        ("Eufros", "Tobacco", "Jabonman Tobacco Shaving Soap", "Eufros"),
    ],
)
def test_finds_listing(brand, scent, title, vendor):
    assert len(Matcher([listing(title, vendor)]).find(brand, scent)) == 1


@pytest.mark.parametrize(
    ("brand", "scent", "title", "vendor"),
    [
        ("Park Avenue", "Classic", "Parker Wood Shaving Soap Bowl Classic Mango", "Parker"),
        ("Stirling Soap Co.", "Yue", "Yuengling Shave Soap", "Stirling Soap Company"),
        ("Noble Otter", "Barbershop", "Eleven Barbershop Shaving Soap", "Eleven"),
        ("Stirling Soap Co.", "Yue", "Something Else", "Stirling Soap Company"),
        ("The Art of Shaving", "Lavender", "Art Naturals Lavender Shaving Soap", "Art Naturals"),
        ("The Razor Company", "Lime", "Razor Emporium Lime Shaving Soap", "Razor Emporium"),
        ("Soap Commander", "Hope", "Commander Hope Shaving Soap", "Commander"),
    ],
)
def test_rejects_listing(brand, scent, title, vendor):
    assert Matcher([listing(title, vendor)]).find(brand, scent) == []


def test_makers_own_store_counts_as_brand():
    row = listing("Parish Reserve - Acadia", "", store="thecajunbladestore.com")
    assert len(Matcher([row]).find("The Cajun Blade", "Parish Reserve - Acadia")) == 1


@pytest.mark.parametrize(
    ("title", "product_type", "expected"),
    [
        ("X Yue Shave Soap", "", True),
        ("X Yue Shaving Cream", "", True),
        ("X Yue", "Shaving Soap", True),
        ("X Yue Shaving Soap & Aftershave Set", "", True),
        ("X Yue Aftershave Splash", "", False),
        ("X Yue Aftershave", "Shaving Soap", False),
        ("X Yue Eau de Toilette", "", False),
        ("X Yue Balm", "", False),
        ("X Yue Bath Soap", "", False),
        ("X Yue Shaving Soap Bowl", "", False),
        ("X Yue", "", False),
    ],
)
def test_is_shave_soap(title, product_type, expected):
    [match] = Matcher([listing(title, "X", product_type=product_type)]).find("X", "Yue")
    assert match.is_shave_soap is expected


def test_best_listing_first():
    rows = [
        listing("X Yue Aftershave", "X", image="i", at="2026-12"),
        listing("X Yue Shave Soap gone", "X", image="i", at="2026-12", gone=True),
        listing("X Yue Shave Soap plain", "X", at="2026-12"),
        listing("X Yue Shave Soap old", "X", image="i", at="2025-01"),
        listing("X Yue Shave Soap new", "X", image="i", at="2026-11"),
    ]
    titles = [m.listing.product.title for m in Matcher(rows).find("X", "Yue")]
    assert titles == [
        "X Yue Shave Soap new",
        "X Yue Shave Soap old",
        "X Yue Shave Soap plain",
        "X Yue Shave Soap gone",
        "X Yue Aftershave",
    ]


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (200, "ok"),
        (404, "gone"),
        (410, "gone"),
        (403, "unknown"),
        (429, "unknown"),
        (500, "unknown"),
    ],
)
def test_link_status(status, expected):
    assert link_status("https://a.com/x", get=lambda url: Response(status, "", "")) == expected


def test_link_status_timeout_is_unknown():
    def get(url):
        raise FetchError("timed out")

    assert link_status("https://a.com/x", get=get) == "unknown"


def test_retailers_own_name_does_not_claim_other_makers_soaps():
    row = listing("Shannon's Lavender Shaving Soap", "Shannon's Soaps", store="maggardrazors.com")
    assert Matcher([row]).find("Maggard Razors", "Lavender") == []


@pytest.mark.parametrize(
    ("scent", "exact", "other"),
    [
        ("Sandalwood", "X - Sandalwood Shaving Soap", "X Vanilla Sandalwood Shaving Soap"),
        ("Lime", "Shaving soap, Lime, 148 ml", "X West Indies Lime Shave Soap"),
        ("Costa", "X Shave Soap Costa", "X Costa Rica Shave Soap"),
    ],
)
def test_exact_scent_beats_longer_scent_name(scent, exact, other):
    rows = [listing(other, "X", image="i", at="2026-12"), listing(exact, "X", gone=True)]
    found = Matcher(rows).find("X", scent)
    assert [(m.listing.product.title, m.is_exact_scent) for m in found] == [
        (exact, True),
        (other, False),
    ]


def test_shop_that_uses_the_vendor_field_for_the_kind_of_product():
    product = Product("xenios", "Xenios - Shave Soap and Aftershave Set", "Shave Soap", "", "", "")
    listing = Listing("hearthandaltarshop.com", product, "", "", False)
    (match,) = Matcher([listing]).find("Hearth and Altar", "Xenios")
    assert match.is_shave_soap and match.is_exact_scent
    assert Matcher([listing]).find("Shave Soap Co.", "Xenios") == []
