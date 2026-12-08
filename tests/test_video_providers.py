"""Tests for the Pixabay video and NASA video sources: offline, against small recorded
JSON payloads in ``tests/data`` (the NASA ones are trimmed live responses; the Pixabay
one follows the documented response shape). No network, no key."""

import json
import pathlib

import pytest

from illustration.config import DFLT_LICENSE_ALLOWLIST
from illustration.credentials import credential_name, using_credentials
from illustration.errors import MissingCredentialError, ProviderError
from illustration.providers.nasa import NASA_LICENSE, NasaVideoSource
from illustration.providers.pixabay import PixabayVideoSource
from illustration.registry import get_source
from illustration.schema import license_allowlist

DATA = pathlib.Path(__file__).parent / "data"


def _load(name):
    return json.loads((DATA / name).read_text())


class _Resp:
    status_code = 200
    text = ""

    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


class _UrlSession:
    """A session that answers by URL suffix and records every call."""

    def __init__(self, by_suffix):
        self.by_suffix = by_suffix
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append(
            {"url": url, "params": dict(params or {}), "headers": headers}
        )
        for suffix, payload in self.by_suffix.items():
            if url.endswith(suffix):
                return _Resp(payload)
        raise AssertionError(f"unexpected url {url}")


# --- Pixabay videos -------------------------------------------------------------


def _pixabay(make_session):
    sess = make_session({1: _load("pixabay_video.json")})
    return PixabayVideoSource(session=sess).search("flowers", n=10, api_key="K"), sess


def test_pixabay_normalizes_renditions_and_drops_a_clip_with_none(make_session):
    hits, _ = _pixabay(make_session)
    assert [h.id for h in hits] == ["125", "126"]  # 127 has no playable tier
    first, second = hits
    assert first.media_type == "video" and first.provider == "pixabay_video"
    assert [r.quality_label for r in first.renditions] == [
        "large",
        "medium",
        "small",
        "tiny",
    ]
    assert first.url.endswith("125_large.mp4") and (first.width, first.height) == (
        3840,
        2160,
    )
    assert (
        first.renditions[1].size_bytes == 4100000
        and first.renditions[1].mime_type == "video/mp4"
    )
    assert first.duration_s == 12.0 and first.fps is None and first.has_audio is None
    assert first.poster_url.endswith("125_large.jpg") and first.tags == [
        "flowers",
        "yellow",
        "blossom",
    ]
    assert (
        first.author == "jane_doe"
        and first.attribution == "Video by jane_doe on Pixabay"
    )
    assert first.license == "Pixabay License" and first.cacheable is True
    # an empty ``large`` tier is not a rendition; the poster falls to the first thumbnail given
    assert [r.quality_label for r in second.renditions] == ["medium", "small", "tiny"]
    assert second.url.endswith("126_medium.mp4") and second.poster_url.endswith(
        "126_medium.jpg"
    )
    assert second.author is None and second.attribution == "Video from Pixabay"


def test_pixabay_request_shape_and_filters(make_session):
    sess = make_session({1: _load("pixabay_video.json")})
    PixabayVideoSource(session=sess).search(
        "flowers", n=1, api_key="K", size="large", safe=True
    )
    call = sess.calls[0]
    assert call["url"] == "https://pixabay.com/api/videos/"
    assert call["params"]["key"] == "K" and call["params"]["q"] == "flowers"
    assert (
        call["params"]["min_width"] == 1920 and call["params"]["safesearch"] == "true"
    )
    assert call["params"]["per_page"] == 3  # Pixabay rejects fewer than 3
    assert not {"orientation", "colors", "video_type"} & set(call["params"])


def test_pixabay_video_shares_the_pixabay_key(make_session, monkeypatch):
    assert credential_name("pixabay_video") == "pixabay"
    monkeypatch.delenv("PIXABAY_API_KEY", raising=False)
    monkeypatch.setattr("illustration.credentials._config_store_get", lambda key: None)
    src = PixabayVideoSource(session=make_session({1: _load("pixabay_video.json")}))
    with pytest.raises(MissingCredentialError):
        src.search("x", n=1)
    sess = make_session({1: _load("pixabay_video.json")})
    with using_credentials(pixabay="CTX"):
        PixabayVideoSource(session=sess).search("x", n=1)
    assert sess.calls[0]["params"]["key"] == "CTX"


def test_pixabay_hits_pass_the_default_gate(make_session):
    hits, _ = _pixabay(make_session)
    assert len(license_allowlist(hits, allow=DFLT_LICENSE_ALLOWLIST)) == 2


def test_both_sources_are_registered():
    assert get_source("pixabay_video").info.media_type == "video"
    nasa = get_source("nasa_video")
    assert nasa.info.media_type == "video" and nasa.info.requires_key is False


# --- NASA -----------------------------------------------------------------------


def _nasa():
    sess = _UrlSession({"/search": _load("nasa_search.json")})
    return NasaVideoSource(session=sess).search("apollo 11 launch", n=10), sess


def test_nasa_search_needs_no_key_and_asks_for_video():
    hits, sess = _nasa()
    call = sess.calls[0]
    assert call["url"] == "https://images-api.nasa.gov/search"
    assert (
        call["params"]["media_type"] == "video"
        and call["params"]["q"] == "apollo 11 launch"
    )
    assert "key" not in call["params"] and "Authorization" not in (
        call["headers"] or {}
    )
    assert len(hits) == 3


def test_nasa_normalizes_a_hit_with_the_public_domain_code_and_its_conditions():
    first = _nasa()[0][0]
    assert first.provider == "nasa_video" and first.media_type == "video"
    assert first.license == NASA_LICENSE == "PD-USGov"
    assert first.license_url.startswith("https://www.nasa.gov/")
    assert first.title.startswith("Return to the Pad") and "Apollo 11" in first.tags
    assert first.source_page_url == f"https://images.nasa.gov/details/{first.id}"
    assert first.url == first.source_page_url  # no playable link before resolve()
    assert first.poster_url.startswith(
        "https://images-assets.nasa.gov/"
    ) and first.poster_url.endswith(".jpg")
    assert (
        first.attribution == "Credit: NASA HQ / NASA (KSC)"
        and first.author == "NASA HQ"
    )
    assert (
        first.cacheable is True and first.renditions == [] and first.duration_s is None
    )


def test_nasa_hit_marking_a_third_party_has_no_licence_and_fails_the_gate():
    hits = _nasa()[0]
    third = next(h for h in hits if h.id == "third-party-clip-0001")
    assert third.license is None and third.cacheable is False
    assert (
        license_allowlist(hits, allow=DFLT_LICENSE_ALLOWLIST) == []
    )  # PD-USGov is opt-in
    allowed = license_allowlist(hits, allow=DFLT_LICENSE_ALLOWLIST | {"pd-usgov"})
    assert third.id not in [h.id for h in allowed] and len(allowed) == 2


def test_nasa_resolve_lists_renditions_and_the_duration():
    hit = _nasa()[0][0]
    sess = _UrlSession(
        {
            "/metadata.json": _load("nasa_metadata.json"),
            hit.id: _load("nasa_asset.json"),
        }
    )
    out = NasaVideoSource(session=sess).resolve(hit)
    assert sess.calls[0]["url"] == f"https://images-api.nasa.gov/asset/{hit.id}"
    assert sess.calls[1]["url"].startswith(
        "https://images-assets.nasa.gov/"
    )  # https, asset host
    assert all("Authorization" not in (c["headers"] or {}) for c in sess.calls)
    assert [r.quality_label for r in out.renditions] == [
        "orig",
        "large",
        "medium",
        "small",
        "mobile",
    ]
    assert all(
        r.url.startswith("https://") and r.mime_type == "video/mp4"
        for r in out.renditions
    )
    assert out.url == out.renditions[0].url and out.url.endswith("~orig.mp4")
    assert abs(out.duration_s - 113.15) < 0.01 and (out.width, out.height) == (
        3840,
        2160,
    )
    assert out.fps == 23.976 and out.has_audio is True
    assert out.license == NASA_LICENSE and out.id == hit.id  # rights untouched


def test_nasa_resolve_leaves_a_foreign_or_malformed_result_alone():
    hit = _nasa()[0][0]
    src = NasaVideoSource(session=_UrlSession({}))  # any call would fail the test
    assert (
        src.resolve(hit.model_copy(update={"provider": "pexels_video"})).provider
        == "pexels_video"
    )
    assert (
        src.resolve(hit.model_copy(update={"id": "../../etc?x=1"})).id
        == "../../etc?x=1"
    )


def test_nasa_resolve_with_no_mp4_returns_the_result_unchanged():
    hit = _nasa()[0][0]
    empty = {
        "collection": {
            "items": [{"href": "http://images-assets.nasa.gov/video/x/x.vtt"}]
        }
    }
    out = NasaVideoSource(session=_UrlSession({hit.id: empty})).resolve(hit)
    assert out == hit


def test_nasa_never_sends_a_request_to_a_host_it_does_not_own():
    src = NasaVideoSource(session=_UrlSession({}))
    with pytest.raises(ProviderError):
        src._get({}, url="https://evil.example/asset/x")


@pytest.mark.parametrize(
    "patch",
    [
        {"description": "Launch footage, courtesy of a partner company."},
        {"description": "Image credit: ESA/Hubble"},
        {"secondary_creator": "Example Studios"},
        {"copyright": "Example Studios"},
    ],
)
def test_nasa_third_party_markers_leave_no_licence(patch):
    payload = _load("nasa_search.json")
    payload["collection"]["items"][0]["data"][0].update(patch)
    first = NasaVideoSource(session=_UrlSession({"/search": payload})).search("x", n=1)[
        0
    ]
    assert first.license is None and first.cacheable is False


def test_nasa_own_credit_and_copyright_free_wording_keep_the_licence():
    payload = _load("nasa_search.json")
    data = payload["collection"]["items"][0]["data"][0]
    data.update(
        description="A copyright-free clip.", secondary_creator="NASA/JPL-Caltech"
    )
    first = NasaVideoSource(session=_UrlSession({"/search": payload})).search("x", n=1)[
        0
    ]
    assert first.license == NASA_LICENSE


def test_nasa_resolve_keeps_the_renditions_when_the_metadata_call_fails():
    hit = _nasa()[0][0]
    listing = _load("nasa_asset.json")
    for i in listing["collection"]["items"]:
        if i["href"].endswith("metadata.json"):
            i["href"] = "http://images-assets.nasa.gov@evil.example/metadata.json"
    out = NasaVideoSource(session=_UrlSession({hit.id: listing})).resolve(hit)
    assert (
        out.renditions and out.duration_s is None
    )  # the host guard refused it; nothing raised


def test_nasa_resolve_drops_a_rendition_on_a_host_that_is_not_nasas():
    hit = _nasa()[0][0]
    listing = _load("nasa_asset.json")
    listing["collection"]["items"].append({"href": "https://evil.example/x~orig.mp4"})
    out = NasaVideoSource(
        session=_UrlSession(
            {"/metadata.json": _load("nasa_metadata.json"), hit.id: listing}
        )
    ).resolve(hit)
    assert all("evil.example" not in r.url for r in out.renditions)


def test_nasa_duration_forms():
    from illustration.providers.nasa import _duration_s

    assert _duration_s({"QuickTime:Duration": "0:01:53"}) == 113.0
    assert _duration_s({"QuickTime:Duration": "1:53"}) == 113.0
    assert _duration_s({"QuickTime:Duration": "12.5 s"}) == 12.5
    assert _duration_s({}) is None


def test_extra_hosts_never_carry_a_key():
    class Keyed(NasaVideoSource):
        def _auth_params(self, api_key):
            return {"key": api_key} if api_key else {}

    with pytest.raises(ProviderError):
        Keyed(session=_UrlSession({}))._get(
            {}, api_key="SECRET", url="https://images-assets.nasa.gov/x.json"
        )


@pytest.mark.parametrize(
    "fields",
    [
        {"photographer": "ESA/NASA"},
        {"secondary_creator": "NASA, ESA, CSA, STScI"},
        {"description": "Launch of a Falcon 9. Credit: SpaceX"},
        {"description": "An artist's view. Credits: ESA/ATG medialab"},
        {"photographer": "SpaceX HQ"},
        {"title": "© Example Films 2019"},
        {"keywords": ["Copyright Example Films"]},
        {"description_508": "Copyright 2020 Example Films"},
        {"description": "Credit: NASA/Maxar"},
        {"photographer": "NASA/Ball Aerospace"},
        {"photographer": "NASA/European Space Agency"},
        {"photographer": "JPL-Caltech/MSSS"},
        {"description": "Image: ESO"},
        {"description": "Photo by Getty Images"},
        {"description": "Source: Roscosmos"},
        {"description": "Credit - Roscosmos"},
        {"description": "Credit: Maxar Technologies. NASA used this image."},
        {"keywords": "Copyright Example Films"},
        {"photographer": "NASA ESA"},
        {"photographer": "NASA SpaceX"},
        {"photographer": "NASA/Lockheed Martin"},
        {"photographer": "NASA/Northrop Grumman"},
        {"photographer": "NASA/JHUAPL"},
    ],
)
def test_nasa_a_co_credit_or_a_mark_anywhere_makes_a_hit_third_party(fields):
    """NASA's library carries other agencies' and firms' work under co-credits: theirs, not
    public domain. A copyright mark or a credit line counts wherever the record has it."""
    src = NasaVideoSource(session=_UrlSession({}))
    data = {"nasa_id": "x-1", "title": "A clip", "description": "A clip.", **fields}
    hit = src._normalize({"data": [data], "links": []}, query="q")
    assert hit.license is None and hit.cacheable is False
    assert "/ NASA" not in hit.attribution  # someone else's work is not co-credited to NASA
    if "NASA" not in str(fields):
        assert "NASA" not in hit.attribution


def test_nasa_own_credits_stay_public_domain():
    src = NasaVideoSource(session=_UrlSession({}))
    for who in ("NASA/Bill Ingalls", "NASA HQ", "NASA/JPL-Caltech", "NASA/KSC",
                "NASA/Joel Kowsky", "NASA/J. Smith", "NASA Goddard", "NASA/Bill McDonald",
                "NASA/Kevin O'Connell", "NASA TV", "NASA's Goddard Space Flight Center/Conceptual Image Lab"):
        data = {"nasa_id": "x-2", "title": "A clip", "photographer": who,
                "description": "Liftoff. Photo Credit: (NASA/Kim Shiflett). Image: the pad at dawn"}  # fmt: skip
        hit = src._normalize({"data": [data], "links": []}, query="q")
        assert hit.license == NASA_LICENSE, who


def test_nasa_a_long_credit_is_judged_quickly():
    """No exponential backtracking: a run of capitalised words then a lowercase one."""
    import time

    from illustration.providers.nasa import _names_third_party

    start = time.perf_counter()
    from illustration.providers.nasa import _credit_lines

    for credit in ("NASA/" + "Abcdefgh " * 200 + "x", "NASA/" + "Mc" * 500 + "x",
                   "NASA/A" + " " * 20000 + "x"):  # fmt: skip
        _names_third_party(credit)
    _credit_lines(["\n" * 20000])
    assert time.perf_counter() - start < 1.0
