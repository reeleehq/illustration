"""``internet_archive_video``: trimmed real archive.org responses, offline.

The search and metadata payloads in ``tests/data`` are trimmed live responses (uploader
addresses removed). No network, no key.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

import illustration
from illustration.providers.internet_archive import (
    IA_LICENSE_CODES,
    InternetArchiveVideoSource,
    _license,
)
from illustration.registry import default_sources, get_source
from illustration.schema import VideoResult, check_attributions, license_allowlist

DATA = Path(__file__).parent / "data"
_SEARCH = json.loads((DATA / "internet_archive_search.json").read_text("utf-8"))
_META = json.loads((DATA / "internet_archive_metadata.json").read_text("utf-8"))
_META_VOB = json.loads(
    (DATA / "internet_archive_metadata_vob.json").read_text("utf-8")
)


class _Session:
    """Answers search with ``search`` and ``/metadata/<id>`` from ``metadata``."""

    def __init__(self, search=None, metadata=None):
        self.search, self.metadata, self.calls = search, metadata or {}, []

    def get(self, url, *, params, headers, timeout):
        self.calls.append((url, dict(params)))
        if url.endswith("/advancedsearch.php"):
            payload = self.search
        else:
            payload = self.metadata[url.rsplit("/", 1)[-1]]

        class _Response:
            status_code = 200

            def json(self):
                return payload

        return _Response()


def _docs(*docs):
    return {"response": {"numFound": len(docs), "start": 0, "docs": list(docs)}}


def _search(payload=_SEARCH, *, n=10, **init):
    session = _Session(payload)
    source = InternetArchiveVideoSource(session=session, **init)
    return source.search("train", n=n), session


# --- the licence mapping -------------------------------------------------------------

_CC = "creativecommons.org"


@pytest.mark.parametrize(
    "url, code",
    [
        # public-domain tools
        (f"http://{_CC}/publicdomain/mark/1.0/", "pdm"),
        (f"https://{_CC}/publicdomain/mark/1.0", "pdm"),  # no trailing slash
        (f"https://www.{_CC}/publicdomain/zero/1.0/", "cc0"),
        (f"http://{_CC}/publicdomain/zero/1.0/legalcode", "cc0"),
        # attribution licences, any version, ported or not, http or https
        (f"https://{_CC}/licenses/by/4.0/", "by"),
        (f"http://{_CC}/licenses/by/3.0/us/", "by"),
        (f"https://{_CC}/licenses/by-sa/2.5/deed.en", "by-sa"),
        (f"http://www.{_CC}/licenses/by-sa/3.0/de", "by-sa"),
        # restrictions are recorded, never dropped
        (f"https://{_CC}/licenses/by-nc/4.0/", "by-nc"),
        (f"http://{_CC}/licenses/by-nd/3.0/", "by-nd"),
        (f"https://{_CC}/licenses/by-nc-sa/4.0/", "by-nc-sa"),
        (f"https://{_CC}/licenses/by-nc-nd/4.0/", "by-nc-nd"),
        (f"http://{_CC}/licenses/by-nc-nd/2.0/uk/", "by-nc-nd"),
    ],
)
def test_a_cc_or_public_domain_url_maps_to_its_code(url, code):
    from illustration.licensing import normalize_license

    got, kept_url = _license(url)
    assert normalize_license(got) == code and kept_url == url
    assert code in IA_LICENSE_CODES


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        [],
        f"http://{_CC}/licenses/publicdomain/",  # the retired PD dedication: no version
        f"https://{_CC}/licenses/by-xx/4.0/",  # not a CC element
        f"https://{_CC}/licenses/by/4.0/nc/",  # a token after the version
        f"https://{_CC}/licenses/sampling+/1.0/",
        "http://rightsstatements.org/vocab/NoC-US/1.0/",  # a statement, not a licence
        "https://archive.org/about/terms.php",
        "https://example.com/creativecommons.org/licenses/by/4.0/",
        "Public domain",  # rights text only
        [f"https://{_CC}/licenses/by/4.0/", f"https://{_CC}/licenses/by-nc/4.0/"],
    ],
)
def test_anything_else_maps_to_no_licence(value):
    assert _license(value) == (None, None)


def test_the_same_url_listed_twice_is_one_licence():
    url = f"https://{_CC}/licenses/by/4.0/"
    assert _license([url, url]) == ("cc-by-4.0", url)


# --- search ---------------------------------------------------------------------------


def test_search_needs_no_key_and_asks_for_licensed_movies():
    results, session = _search()
    ((url, params),) = session.calls
    assert url == "https://archive.org/advancedsearch.php"
    assert params["q"] == "(train) AND mediatype:movies AND licenseurl:*"
    assert params["output"] == "json" and "licenseurl" in params["fl[]"]
    assert params["page"] == 1 and params["rows"] == 10
    assert results and all(isinstance(r, VideoResult) for r in results)


def test_hits_record_the_licence_their_url_names():
    results, _ = _search()
    by_id = {r.id: r for r in results}
    assert by_id["hobby-central"].license == "cc-by-nc-nd-4.0"
    assert by_id["img-9342_202612"].license == "cc-by-sa-4.0"
    assert by_id["sample_vob_item"].license == "pdm-1.0"
    assert by_id["sample_vob_item"].license_url.startswith("http://")
    assert all(r.cacheable and r.license_url for r in results)
    hit = by_id["img-9342_202612"]
    assert hit.url == hit.source_page_url == "https://archive.org/details/img-9342_202612"
    assert hit.thumbnail_url == "https://archive.org/services/img/img-9342_202612"
    assert hit.author == "Robert W. Adams" and "Subways" in hit.tags


def test_the_default_gate_drops_nc_and_nd_and_keeps_the_open_ones():
    results, _ = _search()
    gated = {r.id for r in license_allowlist(results)}
    assert "hobby-central" not in gated  # by-nc-nd
    assert {"img-9342_202612", "sample_vob_item"} <= gated
    assert {r.id for r in license_allowlist(results, allow={"by-nc-nd"})} == {
        "hobby-central"
    }


def test_attribution_names_creator_title_licence_and_the_archive():
    results, _ = _search()
    hit = next(r for r in results if r.id == "img-9342_202612")
    assert hit.attribution == (
        "Robert W. Adams / “2026 MBTA Blue Line Holiday Train” / CC BY-SA 4.0,"
        " via Internet Archive"
    )
    pd = next(r for r in results if r.id == "sample_vob_item")
    assert "Public Domain Mark 1.0" in pd.attribution
    assert check_attributions(results) == []  # every CC BY credit names its licence


def test_items_without_an_accepted_licence_are_skipped():
    good = _SEARCH["response"]["docs"][2]
    unknown = [
        {**good, "identifier": "none", "licenseurl": None},
        {**{k: v for k, v in good.items() if k != "licenseurl"}, "identifier": "absent"},
        {**good, "identifier": "statement", "licenseurl": "http://rightsstatements.org/vocab/InC/1.0/"},
        {**good, "identifier": "page", "licenseurl": "https://archive.org/about/terms.php"},
        {**good, "identifier": "bad id/../x"},
    ]
    results, _ = _search(_docs(*unknown, good))
    assert [r.id for r in results] == [good["identifier"]]


def test_require_license_false_keeps_them_with_no_licence():
    good = _SEARCH["response"]["docs"][2]
    unknown = {**good, "identifier": "none", "licenseurl": "Public domain"}
    results, _ = _search(_docs(unknown, good), require_license=False)
    kept = results[0]
    assert kept.id == "none" and kept.license is None and kept.license_url is None
    assert kept.cacheable is False and kept.attribution.endswith("via Internet Archive")
    assert [r.id for r in license_allowlist(results)] == [good["identifier"]]


def test_html_in_descriptions_and_semicolon_subjects_are_flattened():
    doc = {
        **_SEARCH["response"]["docs"][2],
        "description": ["<span>A <b>fast</b>\n train</span>"],
        "subject": "trains; railways ;",
        "creator": ["A", "B"],
    }
    (hit,), _ = _search(_docs(doc))
    assert hit.description == "A fast train"
    assert hit.tags == ["trains", "railways"] and hit.author == "A, B"


# --- resolve --------------------------------------------------------------------------


def _resolve(hit, *metas):
    session = _Session(metadata={m["metadata"]["identifier"]: m for m in metas})
    return InternetArchiveVideoSource(session=session).resolve(hit), session


def _hit(identifier):
    results, _ = _search()
    return next(r for r in results if r.id == identifier)


def test_resolve_picks_the_h264_derivative_of_the_first_video():
    hit = _hit("img-9342_202612")
    resolved, session = _resolve(hit, _META)
    assert session.calls[0][0] == "https://archive.org/metadata/img-9342_202612"
    assert resolved.url == "https://archive.org/download/img-9342_202612/IMG_9342.mp4"
    assert [r.url.rsplit("/", 1)[-1] for r in resolved.renditions] == ["IMG_9342.mp4"]
    assert resolved.duration_s == pytest.approx(35.28)
    assert (resolved.width, resolved.height) == (854, 480)
    assert resolved.renditions[0].size_bytes == 3617704
    assert resolved.license == hit.license and hit.url.startswith("https://archive.org/details/")


def test_resolve_prefers_a_derivative_over_an_mp4_original_and_quotes_names():
    meta = copy.deepcopy(_META_VOB)
    meta["files"] = [
        {"name": "my film.mp4", "source": "original", "format": "MPEG4", "width": "1920", "height": "1080"},
        {"name": "my film.ia.mp4", "source": "derivative", "format": "h.264 IA", "original": "my film.mp4", "width": "640", "height": "360"},
    ] + meta["files"]
    resolved, _ = _resolve(_hit("sample_vob_item"), meta)
    assert resolved.url.endswith("/my%20film.ia.mp4")
    assert [r.quality_label for r in resolved.renditions] == ["h.264 IA", "MPEG4"]


def test_resolve_skips_ogv_and_vob_and_reads_the_length():
    resolved, _ = _resolve(_hit("sample_vob_item"), _META_VOB)
    assert resolved.url.endswith("/HE2.mp4") and len(resolved.renditions) == 1
    assert resolved.duration_s == pytest.approx(985.59)


def test_resolve_with_no_mp4_keeps_the_page():
    meta = copy.deepcopy(_META_VOB)
    meta["files"] = [f for f in meta["files"] if not f["name"].endswith(".mp4")]
    hit = _hit("sample_vob_item")
    resolved, _ = _resolve(hit, meta)
    assert resolved.url == hit.url and resolved.renditions == hit.renditions
    assert resolved.license == hit.license


def test_resolve_rereads_the_licence_and_fails_closed():
    hit = _hit("img-9342_202612")
    meta = copy.deepcopy(_META)
    meta["metadata"].pop("licenseurl")
    resolved, _ = _resolve(hit, meta)
    assert resolved.license is None and resolved.license_url is None
    assert resolved.license_conditions is None  # not the old licence's
    assert resolved.cacheable is False and license_allowlist([resolved]) == []
    meta["metadata"]["licenseurl"] = "https://creativecommons.org/licenses/by-nc/4.0/"
    resolved, _ = _resolve(hit, meta)
    assert resolved.license == "cc-by-nc-4.0" and "CC BY-NC 4.0" in resolved.attribution


def test_resolve_leaves_a_foreign_or_malformed_result_alone():
    source = InternetArchiveVideoSource(session=_Session())
    other = VideoResult(provider="nasa_video", id="x", url="u")
    odd = VideoResult(provider="internet_archive_video", id="../etc", url="u")
    assert source.resolve(other) is other and source.resolve(odd) is odd


# --- registration ---------------------------------------------------------------------


def test_it_is_registered_keyless_but_not_a_default_source():
    assert "internet_archive_video" in illustration.sources
    source = get_source("internet_archive_video")
    assert source.info.media_type == "video" and not source.info.requires_key
    assert "internet_archive_video" not in default_sources("video")
