"""Check the links that proposed products cite as proof.

Opens each link once and reports whether the page names the scent. A shaving soap that a store
lists in the local store index counts as confirmed whatever its own link does.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from functools import partial
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urljoin, urlsplit

import yaml

from sotd.match.tools.proposed_soaps_to_yaml import SKIP_STATUSES, load_proposals
from sotd.store_feeds.client import FetchError, Response, fetch
from sotd.store_feeds.db import FeedIndex
from sotd.store_feeds.matching import Matcher, is_shave_soap_title, normalize
from sotd.store_feeds.run import latest_path

LINK_SECONDS = 20
PER_SITE = 2  # links opened at once on one site
WORKERS = 12
WSDB = "wetshavingdatabase.com"  # user-submitted, so it proves nothing

Status = Literal["found", "wsdb", "mentioned", "not_mentioned", "gone", "unknown", "no_link"]

_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)
_META = re.compile(r"<meta\b[^>]*>", re.I)
_ATTRIBUTE = re.compile(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_HIDDEN = re.compile(r"<(script|style|noscript|template)\b.*?</\1\s*>|<!--.*?-->", re.I | re.S)
_OPTION = re.compile(r'"public_title":"([^"]+)"')  # a Shopify product's own options
_TAG = re.compile(r"<[^>]+>")

_open = partial(fetch, max_seconds=LINK_SECONDS, user_agent="sotd-link-check")


@dataclass(frozen=True)
class LinkCheck:
    status: Status
    title: str = ""
    image_url: str = ""
    detail: str = ""
    listed_title: str = ""
    listed_url: str = ""
    listed_last_seen: str = ""

    @property
    def confirmed(self) -> bool:
        return self.status == "found" or bool(self.listed_url)

    def proof(self, source_url: str) -> str:
        """The link worth keeping once the soap is accepted, or an empty string."""
        if self.status != "found" and self.listed_url:
            return self.listed_url
        # Accepting a page that could not be checked means that someone opened it
        return source_url if self.status in ("found", "mentioned", "unknown") else ""


def check_link(scent: str, url: str, *, get: Callable[[str], Response] | None = None) -> LinkCheck:
    """Open a link and look for the scent, first in the page title and then in its text."""
    url = https_url(url)
    if not url:
        return LinkCheck("no_link")
    return _judge(scent, url, _answer(url, get or _open))


def check_links(
    proposals: Sequence[dict[str, Any]], *, get: Callable[[str], Response] | None = None
) -> list[LinkCheck]:
    """Check every proposal's link, opening each address only once."""
    get = get or _open
    urls = [https_url(p.get("source_url") or "") for p in proposals]
    by_site: dict[str, list[str]] = {}
    for url in dict.fromkeys(filter(None, urls)):
        by_site.setdefault(urlsplit(url).netloc, []).append(url)
    # At most PER_SITE queues per site, so that no store gets a burst of requests
    queues = [site[i::PER_SITE] for site in by_site.values() for i in range(PER_SITE)]
    answers: dict[str, Response | str] = {}

    def work(queue: list[str]) -> None:
        for url in queue:
            answers[url] = _answer(url, get)

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(work, queues))
    return [
        (
            _with_seen_listing(p, url, _judge(p.get("model") or "", url, answers[url]))
            if url
            else LinkCheck("no_link")
        )
        for p, url in zip(proposals, urls)
    ]


def _with_seen_listing(proposal: dict[str, Any], url: str, check: LinkCheck) -> LinkCheck:
    """Accept a dropped listing whose title (``seen_title``) a web search still showed."""
    title = proposal.get("seen_title") or ""
    if (
        check.status == "gone"
        and not _is_wsdb(url)
        and is_shave_soap_title(title)
        and _names(proposal.get("model") or "", title)
    ):
        return replace(check, listed_title=title, listed_url=url)
    return check


def add_listings(
    data_dir: Path, proposals: Sequence[dict[str, Any]], checks: Sequence[LinkCheck]
) -> list[LinkCheck]:
    """Add the store listing of each soap that its own link does not confirm."""
    path = latest_path(data_dir)
    unconfirmed = [p.get("field") == "soap" and not c.confirmed for p, c in zip(proposals, checks)]
    if not any(unconfirmed) or not path.is_file():
        return list(checks)
    with FeedIndex(path) as index:
        matcher = Matcher(index.listings())
    result = []
    for proposal, check, wanted in zip(proposals, checks, unconfirmed):
        if wanted:
            for match in matcher.find(proposal.get("brand") or "", proposal.get("model") or ""):
                if match.is_shave_soap and match.is_exact_scent:
                    listing = match.listing
                    check = replace(
                        check,
                        image_url=listing.product.image_url or check.image_url,
                        listed_title=listing.product.title,
                        listed_url=listing.url,
                        listed_last_seen=listing.last_seen,
                    )
                    break
        result.append(check)
    return result


def in_catalog(catalog: dict[str, Any], brand: str, scent: str) -> bool:
    """Whether the soap catalog has the scent, ignoring case, accents and punctuation."""
    brand, scent = normalize(brand), normalize(scent)
    return any(
        normalize(str(name)) == scent
        for catalog_brand, entry in catalog.items()
        if normalize(str(catalog_brand)) == brand
        for name in (entry or {}).get("scents") or {}
    )


def https_url(url: str) -> str:
    """The address to open, or an empty string if it is not a web address."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return ""
    return parts._replace(scheme="https").geturl()


def _answer(url: str, get: Callable[[str], Response]) -> Response | str:
    try:
        return get(url)
    except FetchError as e:
        return str(e)


def _judge(scent: str, url: str, answer: Response | str) -> LinkCheck:
    if isinstance(answer, str):
        return LinkCheck("unknown", detail=answer)
    code = answer.status_code
    if code in (404, 410):
        return LinkCheck("gone", detail=f"HTTP {code}")
    if not 200 <= code < 300:
        return LinkCheck("unknown", detail=f"HTTP {code}")
    page_title, meta = _head(answer.text)
    social_title = meta.get("og:title", "")
    image = urljoin(url, meta.get("og:image", ""))
    if image == url or urlsplit(image).scheme not in ("http", "https"):
        image = ""
    status: Status = "not_mentioned"
    if any(_names(scent, title) for title in (page_title, social_title)):
        status = "found"
    elif _names(scent, _TAG.sub(" ", _HIDDEN.sub(" ", answer.text))) or any(
        _names(scent, option.replace(r"\u0026", "&")) for option in _OPTION.findall(answer.text)
    ):
        status = "mentioned"
    if status != "not_mentioned" and _is_wsdb(url):
        status = "wsdb"
    return LinkCheck(status, social_title or page_title, image)


def _is_wsdb(url: str) -> bool:
    return urlsplit(url).netloc.removeprefix("www.") == WSDB


def _head(text: str) -> tuple[str, dict[str, str]]:
    meta: dict[str, str] = {}
    for tag in _META.findall(text):
        attributes = {name.lower(): a or b for name, a, b in _ATTRIBUTE.findall(tag)}
        key = attributes.get("property") or attributes.get("name")
        if key:
            meta.setdefault(key.lower(), _unescape(attributes.get("content", "")))
    title = _TITLE.search(text)
    return _unescape(title[1]) if title else "", meta


def _unescape(text: str) -> str:
    """Decode HTML entities; some sites escape them twice."""
    return " ".join(html.unescape(html.unescape(text)).split())


def _names(scent: str, text: str) -> bool:
    words = _words(re.sub(r"\(.*?\)", "", scent)) or _words(scent)
    # A parenthetical can be part of the name ("Mûir(e) Wood"), and the page
    # may keep it, so the scent as written is a second phrase to look for.
    phrases = {words, _words(scent)}
    text = f" {_words(_unescape(text))} "
    return any(phrase and f" {phrase} " in text for phrase in phrases)


def _words(text: str) -> str:
    """Normalized words without "and", which some write as a sign or leave out."""
    return " ".join(word for word in normalize(text).split() if word != "and")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--month", required=True, help="Month (YYYY-MM)")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--json", action="store_true", help="Print JSON")
    args = parser.parse_args(argv)
    try:
        proposals = load_proposals(args.data_dir / "proposed" / f"{args.month}.json")
        catalog = yaml.safe_load((args.data_dir / "soaps.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, ValueError) as e:
        print(e, file=sys.stderr)
        return 1
    pending = [
        (index, p)
        for index, p in enumerate(proposals)
        if p.get("field") == "soap"
        and p.get("type") == "new_scent"
        and p.get("_status") not in SKIP_STATUSES
        and not in_catalog(catalog, p.get("brand") or "", p.get("model") or "")
    ]
    soaps = [p for _, p in pending]
    checks = add_listings(args.data_dir, soaps, check_links(soaps))
    needs_search = [
        {
            "index": index,
            "brand": p.get("brand"),
            "model": p.get("model"),
            "source_url": p.get("source_url"),
        }
        | asdict(check)
        for (index, p), check in zip(pending, checks)
        if not check.confirmed and check.status in ("wsdb", "not_mentioned", "gone", "no_link")
    ]
    if args.json:
        report = {"checked": len(pending), "needs_search": needs_search}
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    for item in needs_search:
        print(f"{item['status']:<13} {item['brand']} - {item['model']}\n  {item['source_url']}")
    print(f"{len(needs_search)} of {len(pending)} soaps need another search")
    return 0


if __name__ == "__main__":
    sys.exit(main())
