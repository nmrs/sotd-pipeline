"""Match a soap's brand and scent to store listings."""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Literal

from sotd.store_feeds.client import FetchError, fetch
from sotd.store_feeds.db import Listing

# Trailing words that vary between a store's and the catalog's spelling of the same brand
_SUFFIXES = frozenset("soap soaps soapworks co company llc inc and".split())
# Words that may stand next to a scent in a title without being part of its name
_NEUTRAL = _SUFFIXES | frozenset(
    "shave shaving cream puck stick croap tallow vegan artisan base aftershave after splash balm"
    " scent scented edition limited by in with for the set refill oz ml g".split()
)
# A vendor made up of these names a kind of product, not a maker
_KINDS = frozenset(
    "shave shaving bath body bar soap soaps cream aftershave splash balm balms and".split()
)
_SHAVE_SOAP = re.compile(r"\bshav\w* (soap|cream|puck|croap|stick)\b|\bcroap\b")
_ACCESSORY = re.compile(r"\b(bowl|brush|dish|scuttle|stand|holder|mug)\b")
_OTHER_FORMAT = re.compile(
    r"\b(aftershave|after shave|splash|balm|bath|bar soap|hand soap|body|beard|hair|lotion|toner"
    r"|deodorant|candle|cologne|edp|edt|eau de|parfum|perfume|fragrance|oil)\b"
)


@dataclass(frozen=True)
class Match:
    listing: Listing
    is_shave_soap: bool
    is_exact_scent: bool  # False: the title has more words around the scent


@dataclass(frozen=True)
class _Entry:
    listing: Listing
    title: str
    vendor: str


def normalize(text: str) -> str:
    """Lowercase ASCII words: accents and apostrophes dropped, ``&`` spelled out."""
    text = re.sub(r"['’`]", "", text.lower()).replace("&", " and ")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", text))


class Matcher:
    def __init__(self, listings: Iterable[Listing]):
        self._by_word: dict[str, list[_Entry]] = defaultdict(list)
        for listing in listings:
            entry = _Entry(
                listing, normalize(listing.product.title), normalize(listing.product.vendor)
            )
            for word in set(entry.title.split()):
                self._by_word[word].append(entry)

    def find(self, brand: str, scent: str) -> list[Match]:
        """Listings whose title has the whole scent and that belong to the brand, best first."""
        key = _brand_key(normalize(brand))
        words = normalize(re.sub(r"\(.*?\)", "", scent)) or normalize(scent)
        # A parenthetical can be part of the name ("Mûir(e) Wood"), and the
        # title may keep it, so the scent as written is a second phrase to
        # look for. Every word of the stripped phrase is also in the full
        # one, so the rarest stripped word still finds every listing that
        # either phrase matches.
        phrases = {words, normalize(scent)}
        if not key or not words:
            return []
        rarest = min(words.split(), key=lambda word: len(self._by_word.get(word, ())))
        matches = [
            Match(
                entry.listing,
                _is_shave_soap(entry),
                any(_is_exact(phrase, key, entry) for phrase in phrases),
            )
            for entry in self._by_word.get(rarest, ())
            if any(f" {phrase} " in f" {entry.title} " for phrase in phrases)
            and _is_brand(key, entry)
        ]
        return sorted(matches, key=_rank, reverse=True)


def _rank(match: Match) -> tuple[bool, bool, bool, bool, str]:
    product = match.listing.product
    return (
        match.is_shave_soap,
        match.is_exact_scent,
        not match.listing.gone,
        bool(product.image_url),
        product.created_at,
    )


def _brand_key(normalized: str) -> str:
    """The brand without spaces, a leading "the" or trailing company words."""
    full = normalized.removeprefix("the ").split()
    words = list(full)
    while len(words) > 1 and words[-1] in _SUFFIXES:
        words.pop()
    if len(words) == 1 and normalized.startswith("the "):
        words = full  # "The Razor Company" is not just any "Razor"
    return "".join(words)


def _is_brand(key: str, entry: _Entry) -> bool:
    if not _KINDS.issuperset(entry.vendor.split()):
        return _starts_with(key, entry.vendor) or _starts_with(key, entry.title)
    # Only without a maker in the vendor field: a retailer's hostname says nothing about who made a product
    host = entry.listing.store.replace("-", "").removeprefix("www.").removeprefix("the")
    return _starts_with(key, entry.title) or (len(key) >= 4 and host.startswith(key))


def _starts_with(key: str, text: str) -> bool:
    """Whether leading whole words spell the key, however they are spaced."""
    spelled = ""
    for word in text.removeprefix("the ").split():
        spelled += word
        if len(spelled) >= len(key):
            return spelled == key
    return False


def _is_exact(scent: str, key: str, entry: _Entry) -> bool:
    """Whether some mention of the scent has no other name word right before or after it."""
    title, words = entry.title.split(), scent.split()
    vendor = set(entry.vendor.split())

    def neutral(word: str) -> bool:
        return word in _NEUTRAL or word in vendor or word in key or word[0].isdigit()

    for i in range(len(title) - len(words) + 1):
        if title[i : i + len(words)] == words:
            before, after = title[max(i - 1, 0) : i], title[i + len(words) :][:1]
            if all(map(neutral, before + after)):
                return True
    return False


def _is_shave_soap(entry: _Entry) -> bool:
    if _ACCESSORY.search(entry.title):
        return False
    if _SHAVE_SOAP.search(entry.title):
        return True
    product = entry.listing.product
    labels = f"{normalize(product.product_type)} | {normalize(product.handle)}"
    return bool(_SHAVE_SOAP.search(labels)) and not _OTHER_FORMAT.search(entry.title)


def is_shave_soap_title(title: str) -> bool:
    """Whether a listing's title alone says that it is a shaving soap."""
    title = normalize(title)
    return bool(_SHAVE_SOAP.search(title)) and not _ACCESSORY.search(title)


def link_status(url: str, *, get: Callable[[str], Any] = fetch) -> Literal["ok", "gone", "unknown"]:
    """Whether a product page opens now. Anything but a clear answer is ``unknown``."""
    try:
        status = get(url).status_code
    except FetchError:
        return "unknown"
    if status in (404, 410):
        return "gone"
    return "ok" if 200 <= status < 300 else "unknown"
