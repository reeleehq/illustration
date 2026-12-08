"""Library of Congress National Screening Room source (``loc_video``): keyless film history.

``GET https://www.loc.gov/collections/national-screening-room/?fo=json&q=...`` needs no
key, and one search response already carries each film's progressive MP4, its length,
frame size and poster, so there is no second call and no ``resolve``.

**Licence: none is recorded.** The collection has one blanket rights statement, not a
licence per item: the Library "is not aware of any U.S. copyright or other restrictions in
the vast majority" of these films, some are available by special permission for
educational use only, and "rights assessment is your responsibility". So every hit has
``license=None`` and ``cacheable=False``: it fails a licence gate (``license_allow``), and
a caller who wants one reads the item's page (``source_page_url``) first. For the same
reason it is not one of the default video sources: name it, ``source="loc_video"``.

Operations (``misc/docs/research/video_footage_sources.md`` §5.3): 20 requests a minute,
with an hour's block beyond it, and some hosts are refused with a Cloudflare challenge
(a :class:`~illustration.errors.ProviderError` here). The response shape was checked
against a live call on 2026-12-08.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping
from urllib.parse import urlsplit

from illustration.base import RetrievalSource, SourceInfo
from illustration.schema import Rendition, VideoResult

__all__ = ["LocVideoSource"]

_MEDIA_HOST = "tile.loc.gov"
_ITEM_PREFIX = "https://www.loc.gov/"
#: The most requests one search makes (the Library allows 20 a minute).
_MAX_REQUESTS = 4
_CREDIT = (
    "Library of Congress, Motion Picture, Broadcasting, and Recorded Sound Division"
)


def _https(url: str) -> str:
    return "https://" + url[len("http://") :] if url.startswith("http://") else url


def _media_url(url: Any) -> "str | None":
    """``url`` as ``https``, only when it is on the Library's media host."""
    if not isinstance(url, str) or not url:
        return None
    url = "https:" + url if url.startswith("//") else _https(url)
    parts = urlsplit(url)
    return url if (parts.scheme, parts.netloc) == ("https", _MEDIA_HOST) else None


def _first(value: Any) -> "str | None":
    """The first string of a field the API sends as a list."""
    if isinstance(value, list):
        value = value[0] if value else None
    return str(value) if value else None


class LocVideoSource(RetrievalSource):
    """Search adapter for the National Screening Room (``loc_video``)."""

    name = "loc_video"
    endpoint = "https://www.loc.gov/collections/national-screening-room/"
    query_param = "q"
    page_param = "sp"
    per_page_param = "c"
    # a page larger than most asks, so a skipped item does not cost another request
    min_per_page = 25
    max_per_page = 100
    fixed_params = {"fo": "json", "at": "results,pagination"}
    param_map = {
        "orientation": None,
        "size": None,
        "safe": None,
        "license_type": None,
        "color": None,
        "content_type": None,
    }
    info = SourceInfo(
        name="loc_video",
        description="Library of Congress National Screening Room: historical film.",
        requires_key=False,
        homepage="https://www.loc.gov/collections/national-screening-room/",
        default_cacheable=False,
        license_note=(
            "No per-item licence: mostly free of known restrictions, but rights "
            "assessment is yours. Credit the Library of Congress."
        ),
        rate_limit="20 requests/minute, one-hour block beyond it",
        tags=("archival", "history", "keyless"),
        media_type="video",
    )

    def _next_page_params(self, response: Mapping[str, Any]) -> "dict | None":
        """``None`` after the last page, and after :data:`_MAX_REQUESTS`: a run of
        skipped items must not spend the minute's allowance."""
        paging = response.get("pagination") or {}
        more = paging.get("next") and (paging.get("current") or 0) < _MAX_REQUESTS
        return {} if more else None

    def _items(self, response: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
        return response.get("results") or []

    def _normalize(self, item: Mapping[str, Any], *, query: str) -> VideoResult:
        if item.get("access_restricted"):
            raise ValueError("restricted item")  # skipped by the search
        resource, video = next(
            (r, url)
            for r in item.get("resources") or []
            if (url := _media_url(r.get("video")))
        )
        page = _https(str(item["id"]))
        if not page.startswith(_ITEM_PREFIX):
            raise ValueError("not a Library item page")
        duration = resource.get("duration")
        poster = _media_url(resource.get("poster"))
        width, height = resource.get("width"), resource.get("height")
        return VideoResult(
            provider=self.name,
            id=page.rstrip("/").rsplit("/", 1)[-1],
            url=video,
            thumbnail_url=poster,
            poster_url=poster,
            title=item.get("title"),
            description=_first(item.get("description")),
            tags=[str(s) for s in item.get("subject") or []],
            license=None,
            license_url=None,
            attribution=_CREDIT,
            source_page_url=page,
            author=_first(item.get("contributor")),
            cacheable=False,
            duration_s=duration
            if isinstance(duration, (int, float)) and duration > 0
            else None,
            width=width,
            height=height,
            renditions=[
                Rendition(url=video, mime_type="video/mp4", width=width, height=height)
            ],
            query=query,
            raw=dict(item),
        )
