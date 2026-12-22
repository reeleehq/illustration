"""NASA Image and Video Library source (``nasa_video``): keyless search, lazy renditions.

``GET https://images-api.nasa.gov/search?q=...&media_type=video`` needs no key. A search
hit carries the title, description, centre, keywords, photographer and preview images but
**not** the playable files or the duration: those take one more call per chosen item
(``/asset/{nasa_id}`` for the file list, the ``metadata.json`` it lists for the length), so
they live in :meth:`NasaVideoSource.resolve`, called only for a shortlisted result. A
search result's ``url`` is therefore its page (never a media link) until it is resolved.

Licence. NASA material is generally not copyrighted, but there is no per-item licence
field. Every hit is recorded as :data:`NASA_LICENSE` (``PD-USGov``, shown as a US
Government work in the public domain) **with conditions the code cannot enforce**:
acknowledge NASA as the source, imply no NASA endorsement, do not use the NASA insignia
(logo, "meatball", "worm") without permission, and get permission to use an identifiable
person's likeness commercially. A record that marks a third party (a ``copyright`` field or
a copyright line in the description) is recorded with **no** licence and not cacheable, so
it fails the gate. ``PD-USGov`` is deliberately not in the default licence allowlist: a
caller opts in with ``license_allow``, and takes the conditions with it.

Terms (NASA Images and Media Usage Guidelines, as recorded in
``misc/docs/research/video_footage_sources.md``, read 2026-09-24; **not read live** when
this adapter was written, so re-read before relying on a clause).
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Mapping
from urllib.parse import urlsplit

from illustration.base import RetrievalSource, SourceInfo
from illustration.errors import ProviderError
from illustration.schema import MediaResult, Rendition, VideoResult

__all__ = ["NasaVideoSource", "NASA_LICENSE"]

#: The licence code a NASA-made item is recorded under (see the module docstring).
NASA_LICENSE = "PD-USGov"
#: NASA's own rules: they come with the source, not with the licence code, which other
#: agencies' works share.
_NASA_CONDITIONS = (
    "no-implied-endorsement",
    "no-official-insignia",
    "likeness-permission",
    "no-agency-staff-in-promotion",
)
_USAGE_URL = "https://www.nasa.gov/nasa-brand-center/images-and-media/"
_ASSET_ENDPOINT = "https://images-api.nasa.gov/asset/{id}"
_NASA_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._~ -]{0,199}")
# NASA's rendition files, best first; the ``~preview`` clip is a watermarked proxy.
_TIERS = ("orig", "large", "medium", "small", "mobile")
# What NASA's own records use to mark material that is not NASA's to license: a copyright
# line, or a courtesy / credit line naming someone else. Errs toward "third party" (no
# licence): a false positive costs a hit at the gate, a false negative a copyright breach.
_THIRD_PARTY_RE = re.compile(
    r"©|\(c\)\s*\d|\bcopyright(?:ed)?\b(?!-free)|\bcourtesy\b",
    re.I,
)
# A credit line anywhere in the text ("Credit: ...", "Credits - ...", "Image: ...",
# "Source: ...", "Photo by ..."): what it names is weighed like a credited creator
# (:func:`_names_third_party`). The capture stops at a sentence end, so a later sentence
# naming NASA cannot make someone else's credit look like NASA's.
_CREDIT_LINE_RE = re.compile(
    r"(?:\bcr[eé]dits?|(?:^|\n)[^\S\n]*(?:image|photo|source)s?)\s*[:\-–—]\s*"
    r"(?P<a>[^\n;]+?)(?=\.\s|\.$|[\n;]|$)"
    r"|\b(?:image|photo|video|footage)s?\s+by\s+(?P<b>[^\n;]+?)(?=\.\s|\.$|[\n;]|$)",
    re.I,
)
# What NASA's own credits are made of, one party at a time: NASA (and "NASA ..."), its
# centres and JPL. Anything else in a credit is someone else's, except a person's name
# after a NASA party ("NASA/Bill Ingalls": NASA's photographer). An allowlist, so an owner
# no list foresaw (a firm, a university, a lab) is third party: it errs toward no licence.
_NASA_CENTRE = (
    r"(?:goddard|johnson|kennedy|marshall|langley|ames|glenn|armstrong|stennis|wallops)"
    r"(?:\s(?:space flight|space|research|flight research|flight)\s+(?:center|facility))?"
)
# "NASA" alone, or followed only by words of NASA's own (a centre, HQ, TV, its studios):
# "NASA ESA" or "NASA SpaceX" is a co-credit, not NASA's.
_NASA_PARTY_RE = re.compile(
    r"^(?:nasa(?:'s)?(?:\s+(?:hq|headquarters|tv|television|jpl|svs|cil|sdo|"
    r"scientific visualization studio|conceptual image lab|" + _NASA_CENTRE + r"))*"
    r"|jpl|jpl-caltech|gsfc|jsc|ksc|msfc|arc|grc|larc|afrc|ssc|wff|svs|cil|sdo|"
    r"conceptual image lab|scientific visualization studio|" + _NASA_CENTRE + r")$",
    re.I,
)
# One way to match each name, whatever it is ("McDonald", "O'Connell", "Jean-Luc"), so a
# long run of capitalised words cannot make the match backtrack exponentially.
_NAME = r"(?:(?:Mc|Mac|O')?[A-Z][a-z]+(?:-[A-Z][a-z]+)?)"
_PERSON_RE = re.compile(rf"^(?:{_NAME}|[A-Z]\.)(?:\s[A-Z]\.)?(?:\s{_NAME})+$")
_ORG_WORD_RE = re.compile(
    r"\b(?:aerospace|labs?|images?|technolog(?:y|ies)|universit(?:y|é)|institute|agency|"
    r"space|inc|corp|corporation|ltd|llc|gmbh|films?|studios?|productions?|news|press|"
    r"systems|observatory|foundation|media|group|martin|grumman|origin|alliance|machines|"
    r"now|dynamics|industries|robotics|launch|airbus|boeing|maxar|ventures|partners|"
    r"company|co|team|project|mission|center|centre)\b",
    re.I,
)
_PARTY_SPLIT_RE = re.compile(r"[/,;&+]|\band\b", re.I)


def _names_third_party(credit: "str | None") -> bool:
    """Whether a credit (a photographer, a secondary creator, a credit line) names anyone
    besides NASA: every party in it must be NASA's (:data:`_NASA_PARTY_RE`), or a person's
    name after a NASA party.

    >>> [_names_third_party(c) for c in ("NASA/Bill Ingalls", "NASA HQ", "NASA/JPL-Caltech",
    ...      "NASA Goddard", "ESA/NASA", "NASA, ESA, CSA, STScI", "SpaceX HQ", "NASA/Maxar",
    ...      "NASA/Ball Aerospace", "NASA/European Space Agency", "JPL-Caltech/MSSS", None)]
    [False, False, False, False, True, True, True, True, True, True, True, False]
    """
    if not credit:
        return False
    parties = [x.strip().strip(" .()[]") for x in _PARTY_SPLIT_RE.split(str(credit))]
    parties = [x for x in parties if x]
    if not parties:
        return False
    seen_nasa = False
    for party in parties:
        if _NASA_PARTY_RE.match(party):
            seen_nasa = True
        elif not (
            seen_nasa and _PERSON_RE.match(party) and not _ORG_WORD_RE.search(party)
        ):
            return True
    return not seen_nasa


def _credit_lines(texts: "list[str]") -> "list[str]":
    """Every credit a text states (see :data:`_CREDIT_LINE_RE`)."""
    return [
        (m.group("a") or m.group("b") or "").strip()
        for t in texts
        for m in _CREDIT_LINE_RE.finditer(t)
    ]


_CLOCK_RE = re.compile(r"^(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)$")
_SECONDS_RE = re.compile(r"^(\d+(?:\.\d+)?) ?s$")


def _https(url: str) -> str:
    """NASA's asset links come back as ``http://``; the hosts serve ``https://``."""
    return "https://" + url[len("http://") :] if url[:7].lower() == "http://" else url


def _tier(href: str) -> "str | None":
    """The rendition a ``...~medium.mp4`` link names, or ``None`` for any other file."""
    m = re.search(r"~(\w+)\.mp4$", href)
    return m.group(1) if m and m.group(1) in _TIERS else None


def _duration_s(meta: Mapping[str, Any]) -> "float | None":
    """The length in seconds from a ``metadata.json`` (exiftool-style keys), or ``None``."""
    xmp = meta.get("XMP:Duration")
    if isinstance(xmp, Mapping):
        try:
            return round(float(xmp["Value"]) * float(xmp["Scale"]), 3)
        except (KeyError, TypeError, ValueError):
            pass
    for key in ("QuickTime:Duration", "QuickTime:MediaDuration"):
        text = str(meta.get(key) or "").strip()
        if m := _SECONDS_RE.match(text):
            return float(m.group(1))
        if m := _CLOCK_RE.match(text):
            h, mi, sec = m.groups()
            return int(h or 0) * 3600 + int(mi) * 60 + float(sec)
    return None


def _float(value: Any) -> "float | None":
    try:
        return float(value) if value else None
    except (TypeError, ValueError):
        return None


def _size_px(meta: Mapping[str, Any]) -> "tuple[int | None, int | None]":
    frame = meta.get("XMP:VideoFrameSize")
    try:
        if isinstance(frame, Mapping):
            return int(frame["W"]), int(frame["H"])
        return int(meta["QuickTime:ImageWidth"]), int(meta["QuickTime:ImageHeight"])
    except (KeyError, TypeError, ValueError):
        return None, None


class NasaVideoSource(RetrievalSource):
    """Search adapter for the NASA Image and Video Library, videos only (``nasa_video``)."""

    name = "nasa_video"
    endpoint = "https://images-api.nasa.gov/search"
    query_param = "q"
    page_param = "page"
    per_page_param = "page_size"
    max_per_page = 100
    fixed_params = {"media_type": "video"}
    # the asset store holds the ``metadata.json`` files (no key is sent to either host)
    extra_hosts = frozenset({"images-assets.nasa.gov"})
    param_map = {
        "orientation": None,
        "size": None,
        "safe": None,
        "license_type": None,
        "color": None,
        "content_type": None,
    }
    info = SourceInfo(
        name="nasa_video",
        description="NASA's video library: space and aeronautics, public domain with conditions.",
        requires_key=False,
        homepage="https://images.nasa.gov",
        default_cacheable=True,
        license_note=(
            "US Government work (generally not copyrighted): acknowledge NASA, imply no "
            "endorsement, no NASA insignia, permission for identifiable people (commercial)."
        ),
        rate_limit="undocumented (anonymous); deep paging stops at 10,000 results",
        tags=("archival", "space", "public-domain", "keyless", "lazy-resolve"),
        media_type="video",
    )

    def _items(self, response: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
        return (response.get("collection") or {}).get("items") or []

    def _normalize(self, item: Mapping[str, Any], *, query: str) -> VideoResult:
        data = (item.get("data") or [{}])[0]
        nasa_id = str(data["nasa_id"])
        previews = [
            link
            for link in item.get("links") or []
            if link.get("render") == "image" and link.get("href")
        ]
        # the ``preview`` link (a representative frame) is the poster; else the first
        poster = next(
            (p for p in previews if p.get("rel") == "preview"),
            previews[0] if previews else None,
        )
        poster_url = _https(poster["href"]) if poster else None
        description = data.get("description")
        author = data.get("photographer") or data.get("secondary_creator") or None
        # every text the record carries about the item, where a copyright or a credit
        # line can sit (errs toward "third party": no licence)
        keywords = data.get("keywords") or []
        if isinstance(
            keywords, str
        ):  # one string, not a list: its words, not its letters
            keywords = [k.strip() for k in keywords.split(",") if k.strip()]
        texts = [
            str(t)
            for t in (
                description,
                data.get("description_508"),
                data.get("title"),
                *keywords,
            )
            if t
        ]
        credits = _credit_lines(texts)
        third_party = (
            bool(data.get("copyright"))
            or any(_THIRD_PARTY_RE.search(t) for t in texts)
            # a credited creator or credit line that is not NASA's alone
            or any(
                _names_third_party(v)
                for v in (data.get("photographer"), data.get("secondary_creator"))
            )
            or any(_names_third_party(c) for c in credits)
        )
        foreign = next((c for c in credits if _names_third_party(c)), None)
        page = f"https://images.nasa.gov/details/{nasa_id}"
        return VideoResult(
            provider=self.name,
            id=nasa_id,
            url=page,  # no playable link at search time: resolve() lists the files
            thumbnail_url=poster_url,
            poster_url=poster_url,
            title=data.get("title"),
            description=description,
            tags=[str(k) for k in keywords],
            license=None if third_party else NASA_LICENSE,
            license_url=None if third_party else _USAGE_URL,
            license_conditions=None if third_party else list(_NASA_CONDITIONS),
            # someone else's work is credited to them, not co-credited to NASA
            attribution=(
                (
                    f"Credit: {author}"
                    if author and _names_third_party(author)
                    else f"Credit: {foreign}"
                    if foreign
                    else "Credit: see the source page"
                )
                if third_party
                else (f"Credit: {author} / NASA" if author else "Credit: NASA")
                + (f" ({data['center']})" if data.get("center") else "")
            ),
            source_page_url=page,
            author=author,
            cacheable=not third_party,
            query=query,
            raw=dict(data),
        )

    def resolve(self, result: MediaResult) -> MediaResult:
        """Add the renditions (and the length, when the metadata gives it) of one item.

        Two keyless calls: the asset list (``/asset/{nasa_id}``), then the
        ``metadata.json`` it names for the duration and frame size. ``url`` becomes the
        best progressive file. A result that is not a video of this source, or whose id
        is not a NASA id, is returned as it is; an item with no ``.mp4`` is too.
        """
        if not isinstance(result, VideoResult) or result.provider != self.name:
            return result
        if not _NASA_ID_RE.fullmatch(result.id):
            return result
        listing = self._get({}, url=_ASSET_ENDPOINT.format(id=result.id))
        hrefs = [
            _https(i["href"])
            for i in (listing.get("collection") or {}).get("items") or []
            if i.get("href")
        ]
        by_tier = {t: h for h in hrefs if (t := _tier(h)) and self._owns(h)}
        renditions = [
            Rendition(url=by_tier[t], mime_type="video/mp4", quality_label=t)
            for t in _TIERS
            if t in by_tier
        ]
        if not renditions:
            return result
        update: dict[str, Any] = {"renditions": renditions, "url": renditions[0].url}
        meta_url = next((h for h in hrefs if h.endswith("/metadata.json")), None)
        meta = self._metadata(meta_url) if meta_url else {}
        if meta:
            width, height = _size_px(meta)
            fps = _float(meta.get("QuickTime:VideoFrameRate"))
            update.update(
                duration_s=_duration_s(meta),
                width=width or result.width,
                height=height or result.height,
                fps=fps,
                has_audio=True if meta.get("QuickTime:AudioFormat") else None,
            )
            update["renditions"][0] = renditions[0].model_copy(
                update={"width": width, "height": height, "fps": fps}
            )
        return result.model_copy(update=update)

    def _owns(self, url: str) -> bool:
        """Whether ``url`` is on this API's own hosts (a listing may not point elsewhere)."""
        host = urlsplit(url).netloc
        return host == urlsplit(self.endpoint).netloc or host in self.extra_hosts

    def _metadata(self, url: str) -> Mapping[str, Any]:
        """The ``metadata.json`` of an item, or ``{}``: the renditions stand without it."""
        if not self._owns(url):
            return {}
        try:
            return self._get({}, url=url)
        except ProviderError:
            return {}
