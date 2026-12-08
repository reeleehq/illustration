"""Europeana video source — archival and cultural footage, **API key required**.

Europeana (``https://api.europeana.eu/record/v2/search.json``) aggregates European
heritage collections (newsreels, broadcast archives; Open Beelden and EUscreen among
them) and is the free source with the cleanest machine-readable rights: every record
carries a ``rights`` **URI**, a Creative Commons licence or a rightsstatements.org
statement. :func:`illustration.licensing.license_from_url` folds the first onto the
package's one licence vocabulary; a rights statement (``InC``, ``NoC-NC``, ...) folds
to its own code, which never passes the allowlist.

The search asks for ``TYPE:VIDEO`` records that are playable (``media=true``) and open
(``reusability=open``). The key is a query parameter, ``wskey``. A search hit carries no
duration: it comes from the record endpoint's ``webResources``, so :meth:`resolve`
fetches it for the items a caller shortlists (and the façade's ``min_duration`` /
``max_duration`` apply to a hit that has one).
"""

from __future__ import annotations

import re
from typing import Any, Iterable, Mapping

from illustration.base import RetrievalSource, SourceInfo
from illustration.credentials import check_requirements
from illustration.licensing import (
    display_license,
    license_from_url,
    license_jurisdiction,
    normalize_license,
)
from illustration.schema import MediaResult, Rendition, VideoResult

__all__ = ["EuropeanaVideoSource"]

#: A record's JSON, by its Europeana id (``/<dataset>/<local id>``).
_RECORD_ENDPOINT = "https://api.europeana.eu/record/v2{id}.json"
#: ``/<dataset>/<local id>``: what may be put in the record URL (never a path of its own).
_RECORD_ID_RE = re.compile(r"/[\w-]+/[\w.-]+", re.A)
#: What Europeana asks callers to keep: pause between calls (see ``rate_limit``).
#: Fields of a search hit that carry the API key (``link`` is ``...json?wskey=KEY``).
_KEYED_FIELDS = frozenset({"link", "apikey", "wskey"})
_CC_CODES = {"by", "by-sa", "by-nc", "by-nd", "by-nc-sa", "by-nc-nd", "cc0", "pdm"}


def _first(value: Any) -> "str | None":
    """Europeana wraps most fields in a list: its first non-empty string."""
    if isinstance(value, (list, tuple)):
        value = next((v for v in value if v), None)
    return str(value) if value else None


class EuropeanaVideoSource(RetrievalSource):
    """Pure-search adapter for Europeana's video records (``europeana_video``)."""

    name = "europeana_video"
    endpoint = "https://api.europeana.eu/record/v2/search.json"
    query_param = "query"
    max_per_page = 100
    fixed_params = {
        "qf": ["TYPE:VIDEO"],
        "media": "true",
        "reusability": "open",
        "profile": "standard",
    }
    info = SourceInfo(
        name="europeana_video",
        description="European archival and cultural video; per-record CC or rights-statement URIs.",
        requires_key=True,
        homepage="https://www.europeana.eu",
        default_cacheable=False,
        license_note="Per-record rights URI (CC / rightsstatements.org): gate with license_allow.",
        rate_limit="no throttling, but pauses between calls are requested",
        tags=("archival", "heritage", "editorial", "keyed", "rights-uris"),
        media_type="video",
    )

    def _auth_params(self, api_key: "str | None") -> dict:
        return {"wskey": api_key} if api_key else {}

    def _page_params(self, *, page: int, per_page: int) -> dict:
        # Cursor paging (`start` + `rows` cannot pass 1000 records): the first page
        # opens the cursor with `*`, every later one sends the previous `nextCursor`
        # (see `_next_page_params`).
        return {"rows": per_page, **({"cursor": "*"} if page == 1 else {})}

    def _next_page_params(self, response: Mapping[str, Any]) -> "dict | None":
        cursor = response.get("nextCursor")
        return {"cursor": cursor} if cursor else None  # absent: the last page

    def _items(self, response: Mapping[str, Any]) -> Iterable[Mapping[str, Any]]:
        return response.get("items") or []

    def _normalize(self, item: Mapping[str, Any], *, query: str) -> VideoResult:
        rights_values = {r for r in item.get("rights") or [] if r}
        # Two different rights on one record: which one governs is not ours to pick,
        # so the licence is unknown (it fails the gate) rather than the first listed.
        rights = next(iter(rights_values)) if len(rights_values) == 1 else None
        license_ = license_from_url(rights)
        creator = _first(item.get("dcCreator"))
        provider = _first(item.get("dataProvider"))
        shown_by = _first(item.get("edmIsShownBy"))
        if not shown_by:
            raise ValueError("no playable media")  # dropped by _safe_normalize
        preview = _first(item.get("edmPreview"))
        return VideoResult(
            provider=self.name,
            id=str(item["id"]),
            url=shown_by,
            thumbnail_url=preview,
            poster_url=preview,
            title=_first(item.get("title")),
            description=_first(item.get("dcDescription")),
            license=license_ or rights,
            license_url=rights,
            attribution=_attribution(
                creator, _first(item.get("title")), provider, rights
            ),
            source_page_url=_first(item.get("edmIsShownAt")) or item.get("guid"),
            author=creator,
            # Only an open Creative Commons / public-domain licence may be downloaded;
            # a rights statement (in copyright, restricted, unknown) may not.
            cacheable=normalize_license(license_ or rights) in _CC_CODES,
            query=query,
            # `link` is the record's API url, with our `wskey` in it; `apikey` echoes it
            raw={k: v for k, v in item.items() if k not in _KEYED_FIELDS},
        )

    def resolve(self, result: MediaResult) -> MediaResult:
        """Add the duration and the renditions the record's ``webResources`` list.

        One call to the record endpoint (``wskey`` as for search). A result that is
        not a video, or a record with no matching web resource, is returned as it is.
        """
        if not isinstance(result, VideoResult):
            return result
        if result.provider != self.name or not _RECORD_ID_RE.fullmatch(result.id):
            return result  # not one of ours: its id is not sent, nor is our key
        key = check_requirements(self.name)
        record = self._get({}, api_key=key, url=_RECORD_ENDPOINT.format(id=result.id))
        resources = [
            w
            for agg in (record.get("object") or {}).get("aggregations") or []
            for w in agg.get("webResources") or []
        ]
        video = [
            w
            for w in resources
            if str(w.get("ebucoreHasMimeType", "")).startswith("video/")
            and _same_rights(w, result)
        ]
        shown = next((w for w in video if w.get("about") == result.url), None)
        update: dict[str, Any] = {
            "renditions": [_rendition(w) for w in video if w.get("about")]
        }
        if shown is None and _is_player_page(resources, result.url):
            # `edmIsShownBy` is sometimes a player page, not a media file: play the
            # best file the record lists (it is then the resource the hit plays)
            shown = _best_file(video)
            if shown:
                update["url"] = shown["about"]
        # the resource the hit plays (after any player-page swap) may carry rights of its
        # own: when they are stricter than the record's, the hit carries them (a
        # restricted file must not keep an open licence); never when they are freer
        played = shown or next(
            (w for w in resources if w.get("about") == result.url), None
        )
        own_rights = _first((played or {}).get("webResourceEdmRights"))
        if own_rights and _strictness(own_rights) > _strictness(result.license_url):
            update.update(_rights_fields(own_rights, result))
        if shown:  # only the resource the hit plays: another file's length is not its
            update["duration_s"] = _duration_s(shown.get("ebucoreDuration"))
            update["width"] = _int(shown.get("ebucoreWidth")) or result.width
            update["height"] = _int(shown.get("ebucoreHeight")) or result.height
            update["fps"] = _float(shown.get("ebucoreFrameRate"))
        return result.model_copy(update=update)


#: How much each Creative Commons code restricts reuse (higher is stricter). A rights
#: statement, or no licence at all, is stricter than any of them.
_STRICTNESS = {
    "cc0": 0, "pdm": 0, "by": 1, "by-sa": 2, "by-nd": 3, "by-nc": 3, "by-nc-sa": 4, "by-nc-nd": 5,
}  # fmt: skip
_UNKNOWN_STRICTNESS = 9


def _strictness(rights: "str | None") -> int:
    """How much ``rights`` (a CC or rightsstatements.org URI) restricts reuse.

    >>> by, inc = "http://creativecommons.org/licenses/by/4.0/", "http://rightsstatements.org/vocab/InC/1.0/"
    >>> _strictness(by) < _strictness(inc) == _strictness(None)
    True
    """
    if not rights:
        return _UNKNOWN_STRICTNESS
    code = normalize_license(license_from_url(rights) or rights)
    return _STRICTNESS.get(code, _UNKNOWN_STRICTNESS)


def _rights_fields(rights: str, result: MediaResult) -> dict:
    """The licence fields of a hit under ``rights`` (a CC or rightsstatements.org URI)."""
    license_ = license_from_url(rights)
    raw = result.raw or {}
    return {
        "license": license_ or rights,
        "license_url": rights,
        "cacheable": normalize_license(license_ or rights) in _CC_CODES,
        "attribution": _attribution(
            result.author, result.title, _first(raw.get("dataProvider")), rights
        ),
    }


def _same_rights(web_resource: Mapping[str, Any], result: MediaResult) -> bool:
    """A web resource may carry its own rights (``webResourceEdmRights``), which
    override the record's: one that says something else is not offered under the hit's."""
    own = _first(web_resource.get("webResourceEdmRights"))
    if not own:
        return True
    return normalize_license(license_from_url(own) or own) == normalize_license(
        result.license_url
        and (license_from_url(result.license_url) or result.license_url)
    )


def _is_player_page(resources: "list[Mapping[str, Any]]", url: str) -> bool:
    """Whether ``url`` is not a media file: unlisted, or listed with a non-video type.

    A listed resource with no type at all is unknown, not a page: the hit's own url stays.
    """
    own = next((w for w in resources if w.get("about") == url), None)
    if own is None:
        return True
    mime = str(own.get("ebucoreHasMimeType") or "")
    return bool(mime) and not mime.startswith("video/")


def _best_file(video: "list[Mapping[str, Any]]") -> "Mapping[str, Any] | None":
    """The listed video file with the most pixels, then bytes (first wins a tie)."""
    files = [w for w in video if w.get("about")]
    return max(
        files,
        key=lambda w: (
            (_int(w.get("ebucoreWidth")) or 0) * (_int(w.get("ebucoreHeight")) or 0),
            _int(w.get("ebucoreFileByteSize")) or 0,
        ),
        default=None,
    )


def _licence_credit(rights: "str | None") -> "str | None":
    """``CC BY 3.0`` and, for a ported licence, its country: ``CC BY 3.0 DE``."""
    name = display_license(rights)
    port = license_jurisdiction(rights)
    return f"{name} {port}" if name and port else name


def _attribution(
    creator: "str | None",
    title: "str | None",
    provider: "str | None",
    rights: "str | None",
) -> "str | None":
    """Credit the creator, the title (CC BY asks for it), the rights, the holding institution, and Europeana."""
    parts = [
        p
        for p in (
            creator,
            f"\u201c{title}\u201d" if title else None,
            _licence_credit(rights),
        )
        if p
    ]
    credit = " / ".join(parts)
    where = f"{provider} via Europeana" if provider else "via Europeana"
    return f"{credit}, {where}" if credit else where


def _int(value: Any) -> "int | None":
    try:
        return int(float(value))
    except (TypeError, ValueError, OverflowError):
        return None


def _float(value: Any) -> "float | None":
    try:
        return float(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _duration_s(ms: Any) -> "float | None":
    """``ebucoreDuration`` is milliseconds (a number or a string)."""
    value = _float(ms)
    return value / 1000 if value is not None else None


def _rendition(web_resource: Mapping[str, Any]) -> Rendition:
    return Rendition(
        url=web_resource["about"],
        mime_type=web_resource.get("ebucoreHasMimeType"),
        video_codec=web_resource.get("edmCodecName"),
        width=_int(web_resource.get("ebucoreWidth")),
        height=_int(web_resource.get("ebucoreHeight")),
        fps=_float(web_resource.get("ebucoreFrameRate")),
        size_bytes=_int(web_resource.get("ebucoreFileByteSize")),
    )
