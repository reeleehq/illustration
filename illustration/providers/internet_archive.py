"""Internet Archive source (``internet_archive_video``): keyless, licensed movies only.

``GET https://archive.org/advancedsearch.php?q=...&output=json`` needs no key. A search
hit carries the identifier, title, description, creator, subjects and the item's
``licenseurl``, but **not** its files: those take one more call
(``/metadata/{identifier}``), so they live in
:meth:`InternetArchiveVideoSource.resolve`, called only for a shortlisted result. A search
result's ``url`` is therefore its details page (never a media link) until it is resolved.

**Licence: fails closed.** Rights sit per item in the ``licenseurl`` field, which most
items do not have. An item is kept only when that field is **one** Creative Commons
licence or public-domain tool URL that :func:`illustration.licensing.license_from_url`
reads (``/licenses/by-sa/4.0/``, ``/publicdomain/mark/1.0/``, ``/publicdomain/zero/1.0/``,
with or without ``www``, ``https``, a jurisdiction port or a trailing slash). It is
recorded under the code that URL names, ``nc`` and ``nd`` included, so the licence gate
does with it what it does with any other source's (the default allowlist drops NC and ND).
No ``licenseurl``, two different ones, a URL that is not a CC licence or tool (a
rights statement, a bare ``/licenses/publicdomain/`` with no version, any other page),
or rights in free text only: the item is skipped. ``require_license=False`` keeps such
items instead, with ``license=None`` and ``cacheable=False``, so they fail the gate.

The search asks for ``mediatype:movies AND licenseurl:*`` to spare the skipped items, but
each item is still checked, and :meth:`~InternetArchiveVideoSource.resolve` re-reads the
licence from the item's own metadata (the hit takes that one, or none).

``licenseurl`` is the **uploader's** claim, which the Archive does not verify: a 1940s
feature film marked with the Public Domain Mark may or may not be. The terms of use also
speak of scholarship and research use; both are why this is not a default video source
(name it, ``source="internet_archive_video"``) and why a caller should read the item's
page (``source_page_url``) before publishing a hit.
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Mapping
from urllib.parse import quote

from illustration.base import RetrievalSource, SourceInfo
from illustration.licensing import license_credit, license_from_url, normalize_license
from illustration.schema import MediaResult, Rendition, VideoResult

__all__ = ["InternetArchiveVideoSource", "IA_LICENSE_CODES"]

#: The canonical codes (:func:`~illustration.licensing.normalize_license`) an item may
#: carry: the six Creative Commons licences and the two public-domain tools.
IA_LICENSE_CODES = frozenset(
    {"by", "by-sa", "by-nc", "by-nd", "by-nc-sa", "by-nc-nd", "cc0", "pdm"}
)
#: What every search adds to the caller's query (movies that name a licence URL).
_SEARCH_FILTER = "mediatype:movies AND licenseurl:*"
_FIELDS = (
    "identifier",
    "title",
    "description",
    "creator",
    "licenseurl",
    "subject",
    "date",
)
_SITE = "https://archive.org"
_DETAILS = _SITE + "/details/{id}"
_THUMB = _SITE + "/services/img/{id}"
_DOWNLOAD = _SITE + "/download/{id}/{name}"
_METADATA = _SITE + "/metadata/{id}"
# Archive identifiers: letters, digits, ``.``, ``-`` and ``_`` (never a path of their own).
_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", re.A)
#: File formats the Archive gives its MP4 (H.264) files, derivatives first.
_MP4_FORMATS = ("h.264 HD", "h.264", "h.264 IA", "MPEG4", "512Kb MPEG4")
_TAG_RE = re.compile(r"<[^>]+>")
_CLOCK_RE = re.compile(r"^(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)$")


def _texts(value: Any) -> "list[str]":
    """A field the API sends as a string or a list, as a list of non-empty strings."""
    values = value if isinstance(value, (list, tuple)) else [value]
    return [str(v).strip() for v in values if v is not None and str(v).strip()]


def _plain(value: Any) -> "str | None":
    """The first text of a field, without HTML tags and with whitespace collapsed."""
    text = next(iter(_texts(value)), None)
    return " ".join(_TAG_RE.sub(" ", text).split()) or None if text else None


def _license(licenseurl: Any) -> "tuple[str | None, str | None]":
    """``(code, url)`` for an item's ``licenseurl``, or ``(None, None)`` when it is not
    exactly one licence this source accepts (:data:`IA_LICENSE_CODES`).

    >>> _license("http://creativecommons.org/licenses/by-nc-nd/3.0/us/")
    ('cc-by-nc-nd-3.0', 'http://creativecommons.org/licenses/by-nc-nd/3.0/us/')
    >>> _license("https://creativecommons.org/publicdomain/mark/1.0/")
    ('pdm-1.0', 'https://creativecommons.org/publicdomain/mark/1.0/')
    >>> _license(None), _license("http://rightsstatements.org/vocab/InC/1.0/")
    ((None, None), (None, None))
    """
    urls = set(_texts(licenseurl))
    if len(urls) != 1:  # none, or two that disagree: which governs is not ours to pick
        return None, None
    (url,) = urls
    code = license_from_url(url)
    return (code, url) if normalize_license(code) in IA_LICENSE_CODES else (None, None)


def _attribution(
    creator: "str | None", title: "str | None", license_url: "str | None"
) -> str:
    """Credit the creator, the title (CC BY asks for it), the licence, and the Archive."""
    parts = [
        p
        for p in (
            creator,
            f"“{title}”" if title else None,
            license_credit(license_url),
        )
        if p
    ]
    return (
        " / ".join(parts) + ", via Internet Archive"
        if parts
        else "via Internet Archive"
    )


def _number(value: Any, kind: type = float) -> "Any | None":
    try:
        number = kind(float(value))
    except (TypeError, ValueError, OverflowError):
        return None
    return number if number > 0 else None


def _duration_s(value: Any) -> "float | None":
    """A file's ``length``: seconds (``"35.28"``) or a clock (``"00:16:25"``).

    >>> _duration_s("35.28"), _duration_s("1:02:03"), _duration_s("16:25"), _duration_s("x")
    (35.28, 3723.0, 985.0, None)
    """
    text = str(value or "").strip()
    if m := _CLOCK_RE.match(text):
        h, mi, sec = m.groups()
        return int(h or 0) * 3600 + int(mi) * 60 + float(sec)
    return _number(text)


def _playable(files: "list[Mapping[str, Any]]") -> "list[Mapping[str, Any]]":
    """The MP4 files of the item's **first** video, best first.

    An item can hold several videos (one original each, with its derivatives); the first
    one with an MP4 is the hit's. Within it, an H.264 derivative comes before the
    original, and among derivatives the larger frame first.
    """
    mp4 = [
        f
        for f in files
        if f.get("format") in _MP4_FORMATS
        and str(f.get("name", "")).lower().endswith(".mp4")
    ]
    if not mp4:
        return []

    def video_of(f):
        return f.get("original") if f.get("source") == "derivative" else f.get("name")

    first = video_of(mp4[0])
    same = [f for f in mp4 if video_of(f) == first]
    return sorted(
        same,
        key=lambda f: (
            f.get("source") != "derivative",
            -(
                (_number(f.get("width"), int) or 0)
                * (_number(f.get("height"), int) or 0)
            ),
        ),
    )


class InternetArchiveVideoSource(RetrievalSource):
    """Search adapter for the Internet Archive's licensed movies (``internet_archive_video``).

    ``require_license`` (default ``True``) skips an item whose ``licenseurl`` is not one
    accepted Creative Commons / public-domain URL; ``False`` keeps it with no licence.
    """

    name = "internet_archive_video"
    endpoint = _SITE + "/advancedsearch.php"
    query_param = "q"
    page_param = "page"
    per_page_param = "rows"
    max_per_page = 100
    fixed_params = {"fl[]": list(_FIELDS), "output": "json"}
    param_map = {
        "orientation": None,
        "size": None,
        "safe": None,
        "license_type": None,
        "color": None,
        "content_type": None,
    }
    info = SourceInfo(
        name="internet_archive_video",
        description="Internet Archive movies with a Creative Commons or public-domain licence URL.",
        requires_key=False,
        homepage="https://archive.org/details/movies",
        default_cacheable=True,
        license_note=(
            "Per-item licenseurl, the uploader's unverified claim: only CC licences and "
            "public-domain tools are kept. Terms speak of research use; read the item page."
        ),
        rate_limit="undocumented (anonymous); heavy use may be throttled",
        tags=("archival", "keyless", "lazy-resolve", "uploader-licensed"),
        media_type="video",
    )

    def __init__(self, *, session: Any = None, require_license: bool = True):
        super().__init__(session=session)
        self.require_license = require_license

    def _query_params(self, query: str, *, page: int, per_page: int) -> dict:
        return {
            self.query_param: f"({query}) AND {_SEARCH_FILTER}",
            **self._page_params(page=page, per_page=per_page),
        }

    def _items(self, response: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
        return (response.get("response") or {}).get("docs") or []

    def _normalize(self, item: Mapping[str, Any], *, query: str) -> VideoResult:
        identifier = str(item["identifier"])
        if not _ID_RE.fullmatch(identifier):
            raise ValueError("not an Archive identifier")  # skipped by the search
        code, license_url = _license(item.get("licenseurl"))
        if code is None and self.require_license:
            raise ValueError("no accepted licence")  # skipped by the search
        title = _plain(item.get("title"))
        creator = ", ".join(_texts(item.get("creator"))) or None
        subjects = [
            s.strip()
            for t in _texts(item.get("subject"))
            for s in t.split(";")
            if s.strip()
        ]
        page = _DETAILS.format(id=identifier)
        thumb = _THUMB.format(id=identifier)
        return VideoResult(
            provider=self.name,
            id=identifier,
            url=page,  # no playable link at search time: resolve() lists the files
            thumbnail_url=thumb,
            poster_url=thumb,
            title=title,
            description=_plain(item.get("description")),
            tags=subjects,
            **_rights(code, license_url, creator, title),
            source_page_url=page,
            author=creator,
            query=query,
            raw=dict(item),
        )

    def resolve(self, result: MediaResult) -> MediaResult:
        """Add the playable files (and length and frame size) of one item, and re-read its
        licence from the item's own metadata.

        One keyless call (``/metadata/{identifier}``). ``url`` becomes the best MP4 of the
        item's first video (:func:`_playable`). The licence is the metadata's
        ``licenseurl`` read as in search: when it no longer names an accepted licence the
        hit keeps no licence (and is not cacheable). A result that is not a video of this
        source, or whose id is not an Archive identifier, is returned as it is; an item
        with no MP4 keeps its page as ``url``.
        """
        if not isinstance(result, VideoResult) or result.provider != self.name:
            return result
        if not _ID_RE.fullmatch(result.id):
            return result
        record = self._get({}, url=_METADATA.format(id=result.id))
        meta = record.get("metadata") or {}
        code, license_url = _license(meta.get("licenseurl"))
        update: dict[str, Any] = _rights(code, license_url, result.author, result.title)
        files = _playable(record.get("files") or [])
        renditions = [
            Rendition(
                url=_DOWNLOAD.format(id=result.id, name=quote(str(f["name"]))),
                mime_type="video/mp4",
                width=_number(f.get("width"), int),
                height=_number(f.get("height"), int),
                size_bytes=_number(f.get("size"), int),
                quality_label=f.get("format"),
            )
            for f in files
        ]
        if renditions:
            best = files[0]
            update.update(
                url=renditions[0].url,
                renditions=renditions,
                duration_s=_duration_s(best.get("length")),
                width=renditions[0].width,
                height=renditions[0].height,
            )
        return result.model_copy(update=update)


def _rights(
    code: "str | None",
    license_url: "str | None",
    creator: "str | None",
    title: "str | None",
) -> dict:
    """The licence fields of a hit: a CC / public-domain code, or none (not cacheable)."""
    return {
        "license": code,
        "license_url": license_url,
        "attribution": _attribution(creator, title, license_url),
        "cacheable": code is not None,
    }
