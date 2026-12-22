"""Wikimedia Commons source — 140M+ free media, **no key**, deep file metadata.

Wikimedia Commons (the MediaWiki Action API at
``https://commons.wikimedia.org/w/api.php``) adds breadth and historical /
editorial / fine-art / scientific reference imagery to the no-key default set.
It uses a ``generator=search`` query feeding ``prop=imageinfo`` so each hit
carries the full image URL, a thumbnail, and ``extmetadata`` (license, license
URL, artist, attribution).

This adapter exercises the base's general extension hooks (no per-provider hacks
in the façade): :attr:`fixed_params` (the constant ``action=query`` / ``format``
/ ``generator`` / ``gsrnamespace`` / ``prop`` / ``iiprop`` params) and
:meth:`_page_params` (Wikimedia paginates by ``gsroffset``, not page number).

Quirks handled here: the response's ``query.pages`` is a **dict keyed by
pageid** (sorted here by the search ``index`` to preserve relevance order);
licenses **vary per file** (so pair with the ``license_allow`` gate for
commercial use); the ``Artist`` field is **HTML** (stripped for ``author``,
with the first ``href`` lifted into ``author_url``); the File namespace includes
non-images (PDF/audio/video) which are dropped during normalization by MIME.

It supports **none** of the canonical search-time filters (orientation/size/
safe/license_type/color/content_type) — they degrade gracefully.
"""

from __future__ import annotations

import unicodedata
from urllib.parse import urlsplit

import html
import re
from typing import Any, Iterable, Mapping

from illustration.base import RetrievalSource, SourceInfo
from illustration.config import MAX_PAGES
from illustration.licensing import license_conditions
from illustration.schema import ImageResult, Rendition, VideoResult

__all__ = ["WikimediaSource", "WikimediaVideoSource", "thumbnail_at_width"]

_TAG_RE = re.compile(r"<[^>]+>")
_HREF_RE = re.compile(r'href=["\']([^"\']+)["\']', re.IGNORECASE)
_THUMB_WIDTH = "320"  # px width requested for the generated thumbnail URL
# What actually caps a page at 50 here is `iiurlwidth`: requesting scaled
# thumbnails limits a response to "no more than 50 scaled images". The search
# generator itself (`gsrlimit`) is documented as 1-500 with no anonymous
# distinction — so raising this cap means dropping `iiurlwidth` (and the
# thumbnail URLs it produces), not asking the search API for more.
_SCALED_IMAGE_LIMIT = 50


_UPLOAD_HOST = "upload.wikimedia.org"
# The last path segment of a thumbnail URL: `[lossy-][page1-]320px-Name.jpg`.
_THUMB_SEGMENT_RE = re.compile(r"^((?:(?:lossy|lossless)-)?(?:page\d+-)?)\d+(px-.+)$")


#: The thumbnail widths Wikimedia's upload host serves; a direct request for any
#: other width is rejected (https://www.mediawiki.org/wiki/Common_thumbnail_sizes).
THUMBNAIL_STEPS = (20, 40, 60, 120, 250, 330, 500, 960, 1280, 1920, 3840)
_WEB_IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".gif", ".webp")


def thumbnail_at_width(
    url: "str | None", width: int, *, original_width: "int | None" = None
) -> "str | None":
    """Rewrite a Commons thumbnail URL to render at least ``width`` px wide.

    Fetching the 15 MB original just to downscale it is the slow path; the
    thumbnail service is fast, but only at its standard widths
    (:data:`THUMBNAIL_STEPS`): any other width is rejected (HTTP 400/429), so
    ``width`` is rounded **up** to the next step. When the original is narrower
    than that step (the service also refuses an upscale), the original file's
    URL is returned for a web image, else the largest step it can serve: never
    the small provider thumbnail, which a pipeline would silently upscale. Only
    URLs already in ``/thumb/`` form on the upload host are touched (anything
    else comes back unchanged).

    >>> u = "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/X.jpg/320px-X.jpg"
    >>> thumbnail_at_width(u, 1280)
    'https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/X.jpg/1280px-X.jpg'
    >>> thumbnail_at_width(u, 1600)  # not a standard width: rounded up
    'https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/X.jpg/1920px-X.jpg'
    >>> thumbnail_at_width(u, 1280, original_width=900)  # smaller original: the original
    'https://upload.wikimedia.org/wikipedia/commons/a/ab/X.jpg'
    >>> thumbnail_at_width("https://example.org/a.jpg", 1280)
    'https://example.org/a.jpg'
    """
    if (
        not url
        or width < 1
        or urlsplit(url).netloc != _UPLOAD_HOST
        or "/thumb/" not in url
    ):
        return url
    head, _, last = url.rpartition("/")
    m = _THUMB_SEGMENT_RE.match(last)
    if not m:
        return url
    step = next((s for s in THUMBNAIL_STEPS if s >= width), THUMBNAIL_STEPS[-1])
    if original_width is not None and step > original_width:
        original = head.replace("/thumb/", "/", 1)
        if not m.group(1) and original.lower().endswith(_WEB_IMAGE_EXTS):
            return original
        fit = [s for s in THUMBNAIL_STEPS if s <= original_width]
        if not fit:
            return url
        step = fit[-1]
    return f"{head}/{m.group(1)}{step}{m.group(2)}"


_CATEGORY_PREFIX = "category:"


#: What Commons takes for a space in a title (MediaWiki's own list, and line breaks).
_TITLE_SPACE = (
    r"[ _\t\r\n\u00a0\u1680\u180e\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]"
)
_TITLE_SPACES_RE = re.compile(_TITLE_SPACE + "+")
_FILE_QUERY_RE = re.compile(f"^{_TITLE_SPACE}*file:", re.IGNORECASE | re.ASCII)
#: The namespace before a title, spelled any way Commons reads it (``Image:`` is its old name).
_FILE_NAMESPACE_RE = re.compile(
    f"^{_TITLE_SPACE}*(?:file|image){_TITLE_SPACE}*:", re.IGNORECASE | re.ASCII
)


def _is_file_title(query: str) -> bool:
    """Whether ``query`` names one exact Commons file.

    >>> _is_file_title("File:Alexander Hamilton.jpg")
    True
    >>> _is_file_title("Alexander Hamilton")
    False
    """
    return _FILE_QUERY_RE.match(query) is not None


def _is_category(query: str) -> bool:
    """Whether ``query`` names a Commons category rather than free text.

    >>> _is_category("Category:Elizabeth Schuyler Hamilton")
    True
    >>> _is_category("category:trinity church")   # MediaWiki is case-insensitive here
    True
    >>> _is_category("Elizabeth Schuyler Hamilton")
    False
    """
    return query.strip().lower().startswith(_CATEGORY_PREFIX)


def _category_title(query: str) -> str:
    """Normalise to the canonical ``Category:Name`` title.

    >>> _category_title("category:  Trinity Church (Manhattan) ")
    'Category:Trinity Church (Manhattan)'
    """
    return "Category:" + query.strip()[len(_CATEGORY_PREFIX) :].strip()


def _file_name(title: str) -> str:
    """The name in a ``File:`` title, with its spaces as Commons writes them.

    >>> _file_name("file:  alexander_Hamilton.jpg "), _file_name("Image:A  b.jpg")
    ('alexander Hamilton.jpg', 'A b.jpg')
    """
    return _TITLE_SPACES_RE.sub(" ", _FILE_NAMESPACE_RE.sub("", title, count=1)).strip(
        " "
    )


def _same_file_key(name: str) -> str:
    """Two names with one key are one file: Commons capitalises the first letter.

    Only for telling repeats apart, never sent: Commons leaves some letters as they are
    (Georgian), and would not find the capital.

    >>> _same_file_key("alexander.jpg") == _same_file_key("Alexander.jpg")
    True
    """
    name = unicodedata.normalize("NFC", name)
    capital = name[:1].upper()
    return capital + name[1:] if len(capital) == 1 else name


def _file_titles(query: str) -> list[str]:
    """The distinct titles a ``File:a|File:b`` query names, in order.

    >>> _file_titles("File:A b.jpg|File:C.jpg||file:a_b.jpg")
    ['File:A b.jpg', 'File:C.jpg']
    """
    names: dict[str, str] = {}
    for name in map(_file_name, query.split("|")):
        if name:
            names.setdefault(_same_file_key(name), name)
    return [f"File:{name}" for name in names.values()]


def _strip_html(value: "str | None") -> "str | None":
    """Strip tags + unescape entities from an extmetadata HTML value."""
    if not value:
        return None
    text = html.unescape(_TAG_RE.sub("", value)).strip()
    return text or None


def _first_href(value: "str | None") -> "str | None":
    if not value:
        return None
    m = _HREF_RE.search(value)
    if not m:
        return None
    url = m.group(1)
    return ("https:" + url) if url.startswith("//") else url


class WikimediaSource(RetrievalSource):
    """Pure-search adapter for Wikimedia Commons (MediaWiki Action API)."""

    name = "wikimedia"
    endpoint = "https://commons.wikimedia.org/w/api.php"
    query_param = "gsrsearch"
    max_per_page = _SCALED_IMAGE_LIMIT
    api_user_agent = True  # Wikimedia asks for it, and allows it in preflights
    fixed_params = {
        "action": "query",
        "format": "json",
        # formatversion 2 returns `query.pages` as a LIST in API order. Under
        # version 1 it is a dict keyed by pageid, and a JavaScript consumer
        # loses that order at parse time (integer-like keys are re-sorted), so
        # category members — which carry no `index` — would come back in a
        # different order in the TS twin than here. A list has no such trap.
        "formatversion": "2",
        "generator": "search",
        "gsrnamespace": "6",  # the File namespace
        "prop": "imageinfo",
        "iiprop": "url|extmetadata|size|mime|user",
        "iiurlwidth": _THUMB_WIDTH,  # produces a thumbnail URL
        # MediaWiki sends CORS headers only when the request is marked as
        # anonymous cross-origin by `origin=*`. Harmless server-side, and the
        # TS twin (a browser) reads this same record, so it needs it (#44).
        "origin": "*",
    }
    # param_map left empty: Commons exposes no canonical search-time filters here.
    info = SourceInfo(
        name="wikimedia",
        description="140M+ free media files with deep per-file metadata; no key.",
        requires_key=False,
        homepage="https://commons.wikimedia.org",
        default_cacheable=True,
        license_note="Per-file license varies (CC/PD; some share-alike) — gate for commercial use.",
        rate_limit="etiquette-bound (descriptive User-Agent required)",
        tags=("open", "historical", "editorial", "breadth", "no-key"),
    )

    def _page_params(self, *, page: int, per_page: int) -> dict:
        # offset-based pagination, not page-number based
        return {"gsrlimit": per_page, "gsroffset": (page - 1) * per_page}

    def _query_params(self, query: str, *, page: int, per_page: int) -> dict:
        """Route a ``Category:…`` query to the category-members generator.

        A Commons **category** is a curated list — maintained by people who
        looked at the pictures — where free-text search is a guess at the
        filename and description. The difference is not marginal: searching
        "Hamilton Grange" returns a branch library of that name, while
        ``Category:Hamilton Grange National Memorial`` returns the house. For a
        subject with a category, this is the better door.

        Detected from the query's own namespace prefix rather than a new
        parameter, because that is MediaWiki's own spelling for it and it
        therefore survives the façade, the cache key and the CLI unchanged.
        """
        if _is_file_title(query):
            # Exact titles, not a search. Relevance ranking cannot reliably
            # surface a *generic* filename — "File:Alexander Hamilton.jpg" is not
            # in the top hits for "Alexander Hamilton", because thousands of
            # files match that phrase better than one plainly-named one does.
            # A caller who already knows the file should not have to hope.
            # Multiple titles may be pipe-separated, as the MediaWiki API takes them; a
            # request holds as many as it can (`max_per_page`), whatever was asked for,
            # because any of them may be missing.
            titles, size = _file_titles(query), self.max_per_page
            if len(titles) > MAX_PAGES * size:
                raise ValueError(
                    f"{len(titles)} titles in one lookup: ask for at most "
                    f"{MAX_PAGES * size} at a time"
                )
            return {
                "generator": None,  # dropped by _get; this is a direct lookup
                "titles": "|".join(titles[(page - 1) * size : page * size]),
            }
        if not _is_category(query):
            return super()._query_params(query, page=page, per_page=per_page)
        return {
            "generator": "categorymembers",
            "gcmtitle": _category_title(query),
            "gcmtype": "file",
            "gcmlimit": per_page,  # the next page is named by the response, not a number
        }

    def _next_page_params(self, response: Mapping[str, Any]) -> dict:
        following = (response.get("continue") or {}).get("gcmcontinue")
        return {"gcmcontinue": following} if following else {}

    def _is_last_page(self, query, response, *, page, n_items, per_page) -> bool:
        if _is_file_title(query):  # a page is short when Commons merges two titles
            return page * self.max_per_page >= len(_file_titles(query))
        if _is_category(query):  # without it, a second request would repeat the first
            return not self._next_page_params(response)
        return super()._is_last_page(
            query, response, page=page, n_items=n_items, per_page=per_page
        )

    def _items(self, response: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
        pages = (response.get("query") or {}).get("pages") or []
        # A list under formatversion 2; a dict keyed by pageid under version 1
        # (still accepted, for stored responses). Sort by search `index` for
        # relevance order; category members carry no `index`, so the stable
        # sort keeps their API order.
        items = pages.values() if isinstance(pages, Mapping) else pages
        return sorted(items, key=lambda p: p.get("index", 0))

    def _normalize(self, item: Mapping[str, Any], *, query: str) -> ImageResult:
        info = (item.get("imageinfo") or [{}])[0]
        if not str(info.get("mime", "")).startswith("image/"):
            raise ValueError("not an image file")  # dropped by _safe_normalize
        return ImageResult(**self._media_fields(item, query=query))

    def _media_fields(self, item: Mapping[str, Any], *, query: str) -> dict:
        """The fields every Commons file carries, image or video: title, licence,
        attribution, author, page. One extmetadata reading shared by both sources."""
        info = (item.get("imageinfo") or [{}])[0]
        em = info.get("extmetadata") or {}

        def _em(key: str) -> "str | None":
            v = em.get(key)
            return v.get("value") if isinstance(v, dict) else None

        artist_html = _em("Artist")
        title = item.get("title") or ""
        if title.startswith("File:"):
            title = title[len("File:") :]
        license_short = _em("LicenseShortName")
        license_ = _em("License") or license_short
        return dict(
            provider=self.name,
            id=str(item["pageid"]),  # KeyError -> the item is skipped, not id "None"
            url=info.get("url"),
            thumbnail_url=info.get("thumburl"),
            width=info.get("width"),
            height=info.get("height"),
            title=title or None,
            description=_strip_html(_em("ImageDescription")),
            tags=[],  # Commons categories are noisy/HTML; omitted at this layer
            license=license_,
            license_url=_em("LicenseUrl"),
            license_conditions=_conditions(license_, _em("Restrictions")),
            attribution=_attribution(
                _strip_html(_em("Attribution")),
                _strip_html(artist_html),
                license_short or _em("License") or _em("LicenseUrl"),
                license=license_,
                license_url=_em("LicenseUrl"),
            ),
            source_page_url=info.get("descriptionurl"),
            author=_strip_html(artist_html),
            author_url=_first_href(artist_html),
            cacheable=True,  # free content; preserve attribution (gate per-file license)
            avg_color=None,
            query=query,
            raw=dict(item),
        )


#: What Commons says restricts a file whatever its licence (``Restrictions``, a ``|`` list),
#: as licence conditions. The others (``nazi``, ``currency``, ``costume``...) are laws of one
#: country or another, which no condition says.
COMMONS_RESTRICTIONS = {
    "trademarked": "no-third-party-marks-on-goods",
    "insignia": "no-official-insignia",
    "personality": "likeness-permission",
}


def _conditions(license: "str | None", restrictions: Any) -> "list[str] | None":
    """The licence's conditions and those of the file's own ``Restrictions``; ``None`` when
    either is not known.

    >>> _conditions("pd", "insignia|trademarked"), _conditions("pd", "")
    (['no-official-insignia', 'no-third-party-marks-on-goods'], [])
    >>> _conditions("pd", "insignia|nazi") is None
    True
    """
    conditions = license_conditions(license)
    if restrictions is not None and not isinstance(restrictions, str):
        return None
    named = [r.strip().lower() for r in (restrictions or "").split("|") if r.strip()]
    if conditions is None or not COMMONS_RESTRICTIONS.keys() >= set(named):
        return None
    return list(dict.fromkeys(conditions + [COMMONS_RESTRICTIONS[r] for r in named]))


class WikimediaVideoSource(WikimediaSource):
    """Wikimedia Commons **video** (``wikimedia_video``): the image source's search
    restricted to ``filetype:video``, asking for ``videoinfo`` derivatives.

    Shares the image source's paging, query shapes (``Category:``, ``File:``) and
    metadata reading; only the filter, the extra ``prop`` and the result differ.
    Commons serves WebM/Ogg only (no H.264), so each rendition records its
    ``mime_type`` and codecs and a consumer is expected to transcode. ``url`` is the
    original upload (the best quality); ``renditions`` lists the derivatives.
    ``has_audio`` is read from the original's own tracks (:func:`_has_audio`).
    """

    name = "wikimedia_video"
    # `videoinfo` counts against the same 50 scaled images as `imageinfo`: a page of 50
    # spends them all on thumbnails and comes back with no `videoinfo` at all, so with no
    # renditions and no `has_audio`. One short of it, every file has both.
    max_per_page = _SCALED_IMAGE_LIMIT - 1
    fixed_params = {
        **WikimediaSource.fixed_params,
        "prop": "imageinfo|videoinfo",
        "iiprop": "url|extmetadata|size|mime|user|mediatype",  # `size` carries duration
        # `metadata` is what the uploaded file holds, track by track: about 6 KB more
        # over the wire for a page of 30 files (75 KB unpacked), and no extra request.
        "viprop": "derivatives|metadata",
    }
    info = SourceInfo(
        name="wikimedia_video",
        description="Free video files from Wikimedia Commons (WebM/Ogg); no key.",
        requires_key=False,
        homepage="https://commons.wikimedia.org",
        default_cacheable=True,
        license_note="Per-file license varies (CC/PD; some share-alike) — gate for commercial use.",
        rate_limit="etiquette-bound (descriptive User-Agent required)",
        tags=("open", "historical", "editorial", "archival", "no-key"),
        media_type="video",
    )

    def _is_last_page(self, query, response, *, page, n_items, per_page) -> bool:
        if _is_category(query):  # searched inside, with offset paging (below)
            return n_items < per_page
        return super()._is_last_page(
            query, response, page=page, n_items=n_items, per_page=per_page
        )

    def _query_params(self, query: str, *, page: int, per_page: int) -> dict:
        if _is_category(query):
            # The category-members generator cannot filter by file type, and a page
            # of mostly images would be dropped whole with no way to page on. Search
            # inside the category instead: same members, filtered, with offset paging.
            title = _category_title(query)
            search = f'incategory:"{title.removeprefix("Category:")}" {_VIDEO_FILTER}'
            return {
                self.query_param: search,
                **self._page_params(page=page, per_page=per_page),
            }
        params = super()._query_params(query, page=page, per_page=per_page)
        if "gsrsearch" in params:  # a text search (not a File: lookup)
            params["gsrsearch"] = f"{params['gsrsearch']} {_VIDEO_FILTER}"
        return params

    def _normalize(self, item: Mapping[str, Any], *, query: str) -> VideoResult:
        info = (item.get("imageinfo") or [{}])[0]
        mediatype = str(info.get("mediatype") or "").upper()
        if mediatype:  # Commons' own classification wins (an audio-only .webm is AUDIO)
            is_video = mediatype == "VIDEO"
        else:
            is_video = str(info.get("mime", "")).startswith("video/")
        if not is_video:
            raise ValueError("not a video file")  # dropped by _safe_normalize
        video = (item.get("videoinfo") or [{}])[0]
        derivatives = video.get("derivatives") or []
        duration = info.get("duration")
        return VideoResult(
            **self._media_fields(item, query=query),
            duration_s=float(duration) if duration is not None else None,
            has_audio=_has_audio(video.get("metadata")),
            poster_url=info.get("thumburl"),
            renditions=[
                _rendition(d)
                for d in derivatives
                # playable video only (not a playlist), and not the original again
                if d.get("src")
                and d["src"] != info.get("url")
                and str(d.get("type") or "").startswith("video/")
            ],
        )


#: The Ogg streams Commons' reader names, by whether they are sound. It leaves out a
#: stream it does not know, so a film whose sound is in an odd codec reads as silent.
_OGG_SOUND = frozenset({"Vorbis", "Opus", "Speex", "FLAC"})
_OGG_SILENT = frozenset({"Theora"})

#: The containers whose track list the reader takes whole, so that no ``audio`` entry
#: means no audio track. Of any other, only a found track is believed.
_WHOLE_TRACK_LIST = frozenset({"webm", "matroska"})


#: In the reader's warnings when it leaves a Matroska track out of its list.
_DROPPED_TRACK = "Missing mandatory TrackUID"


def _has_audio(metadata: Any) -> "bool | None":
    """Whether the uploaded file has an audio track; ``None`` when its metadata cannot say.

    ``metadata`` is a ``viprop=metadata`` list. Commons writes one ``audio`` entry for a
    WebM that has a sound track and none for one that has not, and lists the streams of
    an Ogg. A file it could not read to the end, or a track it dropped, is never called
    silent. The derivatives' ``codecs`` say nothing about it: that string belongs to the
    transcoding profile, and reads "vp9, opus" for a silent film too (#88).

    >>> _has_audio([{"name": "fileformat", "value": "webm"}, {"name": "video", "value": []}])
    False
    >>> _has_audio(None) is None
    True
    """
    file = _named(metadata)
    if file.get("audio"):
        return True
    if "streams" in file:
        kinds = {str(_named(s).get("type")) for s in _named(file["streams"]).values()}
        if kinds & _OGG_SOUND:
            return True
        return False if kinds and kinds <= _OGG_SILENT else None
    whole = (
        str(file.get("fileformat")) in _WHOLE_TRACK_LIST
        and "video" in file
        and not file.get("error")
        and _DROPPED_TRACK not in str(file.get("warning"))
    )
    return False if whole else None


def _named(entries: Any) -> dict:
    """MediaWiki's ``[{"name": k, "value": v}, ...]`` as a dict; anything else is empty."""
    if not isinstance(entries, list):
        return {}
    return {
        e["name"]: e.get("value")
        for e in entries
        if isinstance(e, Mapping) and isinstance(e.get("name"), (str, int))
    }


_VIDEO_FILTER = "filetype:video"
_CODECS_RE = re.compile(r'codecs="?([^"]*)"?', re.I)


def _rendition(derivative: Mapping[str, Any]) -> Rendition:
    """One ``videoinfo`` derivative as a :class:`Rendition`: ``type`` is
    ``video/webm; codecs="vp9, opus"``, split into the mime type and the video codec."""
    mime, _, params = str(derivative.get("type") or "").partition(";")
    codecs = _CODECS_RE.search(params)
    video_codec = codecs.group(1).split(",")[0].strip() if codecs else None
    return Rendition(
        url=derivative["src"],
        mime_type=mime.strip() or None,
        video_codec=video_codec or None,
        width=derivative.get("width"),
        height=derivative.get("height"),
        quality_label=derivative.get("shorttitle") or derivative.get("transcodekey"),
    )


def _attribution(
    raw: "str | None",
    author: "str | None",
    license_short: "str | None",
    *,
    license: "str | None" = None,
    license_url: "str | None" = None,
) -> "str | None":
    """The credit sentence, always naming the licence when one is known.

    - The uploader's own ``Attribution`` wording is kept **verbatim as a
      prefix**: it is the rights-holder's stated credit.
    - When that wording does not identify the licence (by the same rule
      :func:`illustration.check_attributions` audits with,
      :func:`illustration.licensing.attribution_names_license`: "© Alice" or a
      different CC code does not count), the licence is appended: ``"Use freely, credit ACME / CC BY 4.0, via
      Wikimedia Commons"``. CC BY / BY-SA require the licence to be
      identified, so rendering the bare wording, as the documented contract
      says to, would breach it (illustration#48, decided 2026-10-12).
    - An ``Attribution`` that is just the ``Artist`` name again
      (illustration#22), or nothing but "via Wikimedia Commons", is replaced by
      the composed author + licence credit.
    - With no licence known, the wording is returned as it is: there is
      nothing to append.
    """
    from illustration.licensing import attribution_names_license

    stem = _VIA_COMMONS_RE.sub("", raw or "").rstrip(" ,;/\u2014\u2013-")
    if not stem or (author and _same_text(raw, author)):
        # No wording of the uploader's own beyond "via Wikimedia Commons": a credit
        # must still name the author (CC BY), so compose it.
        return _build_attribution(author, license_short)
    if not license_short or attribution_names_license(
        raw, license or license_short, license_url=license_url
    ):
        return raw
    return f"{stem} / {license_short}, via Wikimedia Commons"


_VIA_COMMONS_RE = re.compile(
    r"[\s,;/\u2014\u2013-]*\bvia\s+wikimedia(?:\s+commons)?[\s.,;]*$", re.I
)


def _same_text(a: str, b: str) -> bool:
    """Equal once case and surrounding whitespace/punctuation are ignored."""

    def norm(x: str) -> str:
        x = unicodedata.normalize("NFC", x)
        return " ".join(x.split()).strip(" .,;").casefold()

    return norm(a) == norm(b)


def _build_attribution(
    author: "str | None", license_short: "str | None"
) -> "str | None":
    if author and license_short:
        return f"{author} / {license_short}, via Wikimedia Commons"
    if author:
        return f"{author}, via Wikimedia Commons"
    if license_short:
        return f"{license_short}, via Wikimedia Commons"
    return None
