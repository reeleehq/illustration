"""Tests for the Europeana video source (offline, injected session): normalizer, the
rights record, the request shape, the key, and the lazy ``resolve`` for duration."""

import pytest

from illustration.config import DFLT_LICENSE_ALLOWLIST
from illustration.providers.europeana import EuropeanaVideoSource
from illustration.schema import license_allowlist

_RECORD = {
    "success": True,
    "object": {"aggregations": [{"webResources": [
        {"about": "https://media.europeana.example/BG_1234.mp4", "ebucoreHasMimeType": "video/mp4",
         "ebucoreWidth": 720, "ebucoreHeight": 576, "ebucoreDuration": "92500",
         "ebucoreFrameRate": 25.0, "ebucoreFileByteSize": 12345678, "edmCodecName": "avc1"},
        {"about": "https://media.europeana.example/BG_1234.webm", "ebucoreHasMimeType": "video/webm",
         "ebucoreWidth": 480, "ebucoreHeight": 384, "ebucoreDuration": "92500"},
        {"about": "https://media.europeana.example/BG_1234.jpg", "ebucoreHasMimeType": "image/jpeg"},
    ]}]},
}  # fmt: skip


def _search(make_session, payload, **kw):
    sess = make_session({1: payload})
    return EuropeanaVideoSource(session=sess).search("storm", n=10, api_key="K", **kw), sess


def test_normalizer_and_rights_record(make_session, europeana_video_payload):
    (cc, restricted), sess = _search(make_session, europeana_video_payload)
    # the record with no playable media is dropped; the other two normalise
    assert cc.media_type == "video" and cc.provider == "europeana_video"
    assert cc.id == "/2021803/Beeld_en_Geluid_BG_1234"  # Europeana's own id, slash and all
    assert cc.url == "https://media.europeana.example/BG_1234.mp4"
    assert cc.title == "Storm over the harbour" and cc.description.startswith("Newsreel")
    assert cc.thumbnail_url == cc.poster_url and cc.duration_s is None  # duration: resolve()
    assert cc.license == "cc-by-sa-4.0" and cc.license_url == "http://creativecommons.org/licenses/by-sa/4.0/"
    assert cc.author == "Polygoon-Profilti" and cc.cacheable is True
    assert cc.attribution == (
        "Polygoon-Profilti / CC BY-SA 4.0, Netherlands Institute for Sound and Vision via Europeana"
    )
    assert cc.source_page_url == "https://www.openbeelden.example/media/1234"
    # a rights statement: no author, in copyright, not cacheable, shown as what it is
    assert restricted.license_url == "http://rightsstatements.org/vocab/InC-EDU/1.0/"
    assert restricted.author is None and restricted.cacheable is False
    assert restricted.attribution == "In Copyright - Educational Use Permitted, A Regional Archive via Europeana"
    assert restricted.source_page_url.startswith("https://www.europeana.eu/item/")  # the guid fallback


def test_the_gate_keeps_the_open_record_and_never_the_rights_statement(make_session, europeana_video_payload):
    hits, _ = _search(make_session, europeana_video_payload)
    assert [h.license for h in license_allowlist(hits, allow=DFLT_LICENSE_ALLOWLIST)] == ["cc-by-sa-4.0"]


def test_request_shape(make_session, europeana_video_payload):
    _, sess = _search(make_session, europeana_video_payload)
    call = sess.calls[0]
    assert call["url"] == "https://api.europeana.eu/record/v2/search.json"
    assert call["params"]["wskey"] == "K" and "Authorization" not in call["headers"]
    assert call["params"]["query"] == "storm"
    assert call["params"]["qf"] == ["TYPE:VIDEO"] and call["params"]["media"] == "true"
    assert call["params"]["reusability"] == "open"
    assert call["params"]["rows"] == 10 and call["params"]["start"] == 1


def test_paging_is_a_one_based_offset(make_session):
    src = EuropeanaVideoSource()
    assert src._page_params(page=1, per_page=50) == {"rows": 50, "start": 1}
    assert src._page_params(page=3, per_page=50) == {"rows": 50, "start": 101}


def test_a_key_is_required_and_named(make_session, europeana_video_payload, monkeypatch):
    from illustration.errors import MissingCredentialError

    monkeypatch.delenv("EUROPEANA_API_KEY", raising=False)
    with pytest.raises(MissingCredentialError, match="EUROPEANA_API_KEY"):
        EuropeanaVideoSource(session=make_session({1: europeana_video_payload})).search("x", n=1)


def test_resolve_adds_duration_and_renditions_from_the_record(make_session, europeana_video_payload, monkeypatch):
    (cc, _), _ = _search(make_session, europeana_video_payload)
    sess = make_session(response=_RECORD)
    monkeypatch.setenv("EUROPEANA_API_KEY", "K")
    out = EuropeanaVideoSource(session=sess).resolve(cc)
    assert sess.calls[0]["url"] == "https://api.europeana.eu/record/v2/2021803/Beeld_en_Geluid_BG_1234.json"
    assert sess.calls[0]["params"] == {"wskey": "K"}
    assert out.duration_s == 92.5 and (out.width, out.height, out.fps) == (720, 576, 25.0)
    assert [(r.mime_type, r.height, r.video_codec, r.size_bytes) for r in out.renditions] == [
        ("video/mp4", 576, "avc1", 12345678),
        ("video/webm", 384, None, None),
    ]  # the jpeg is not a rendition
    assert cc.duration_s is None and out is not cc  # the search hit is not mutated
    assert out.license == cc.license and out.attribution == cc.attribution


def test_resolve_leaves_an_unrelated_result_alone(monkeypatch):
    from illustration.schema import ImageResult

    img = ImageResult(provider="europeana_video", id="1", url="u")
    assert EuropeanaVideoSource().resolve(img) is img


def test_registered_and_not_a_default(monkeypatch):
    from illustration import default_sources, sources

    assert sources["europeana_video"].info.media_type == "video"
    assert "europeana_video" not in default_sources("video")  # keyed: asked for by name


def test_two_different_rights_on_one_record_are_unknown_not_the_first(make_session):
    item = {"id": "/1/a", "rights": ["http://creativecommons.org/licenses/by/4.0/", "http://rightsstatements.org/vocab/InC/1.0/"],
            "edmIsShownBy": ["https://m.example/a.mp4"]}  # fmt: skip
    (hit,) = EuropeanaVideoSource(session=make_session({1: {"items": [item]}})).search("x", n=1, api_key="K")
    assert hit.license is None and hit.license_url is None and hit.cacheable is False
    same = {**item, "rights": ["http://creativecommons.org/licenses/by/4.0/"] * 2}
    (hit,) = EuropeanaVideoSource(session=make_session({1: {"items": [same]}})).search("x", n=1, api_key="K")
    assert hit.license == "cc-by-4.0"


def test_resolve_uses_only_the_matching_resource_and_honours_resource_rights(make_session, europeana_video_payload, monkeypatch):
    (cc, _), _ = _search(make_session, europeana_video_payload)
    record = {"object": {"aggregations": [{"webResources": [
        {"about": "https://other.example/x.mp4", "ebucoreHasMimeType": "video/mp4", "ebucoreDuration": "1000"},
        {"about": cc.url, "ebucoreHasMimeType": "video/mp4", "ebucoreDuration": "5000"},
        {"about": "https://other.example/nc.mp4", "ebucoreHasMimeType": "video/mp4",
         "webResourceEdmRights": "http://creativecommons.org/licenses/by-nc/4.0/"},
    ]}]}}  # fmt: skip
    monkeypatch.setenv("EUROPEANA_API_KEY", "K")
    out = EuropeanaVideoSource(session=make_session(response=record)).resolve(cc)
    assert out.duration_s == 5.0  # the hit's own file, not the first one listed
    assert [r.url for r in out.renditions] == ["https://other.example/x.mp4", cc.url]  # the NC file is not offered


def test_resolve_does_not_send_the_key_for_a_foreign_or_odd_id(make_session, europeana_video_payload, monkeypatch):
    (cc, _), _ = _search(make_session, europeana_video_payload)
    sess = make_session(response=_RECORD)
    monkeypatch.setenv("EUROPEANA_API_KEY", "K")
    src = EuropeanaVideoSource(session=sess)
    for bad in (cc.model_copy(update={"provider": "pexels_video"}),
                cc.model_copy(update={"id": "/../../evil?x=1"}),
                cc.model_copy(update={"id": "/ab/cd\n"}),  # `$` would have let a newline in
                cc.model_copy(update={"id": "/\u00e4b/cd"})):  # fmt: skip
        assert src.resolve(bad) is bad
    assert sess.calls == []
    with pytest.raises(Exception, match="another host"):
        src._get({}, api_key="K", url="https://evil.example/x.json")


def test_a_transport_error_does_not_leak_the_key(monkeypatch):
    from illustration.errors import ProviderError

    class Boom:
        def get(self, url, params=None, headers=None, timeout=None):
            raise RuntimeError(f"cannot connect to {url}?wskey={params['wskey']}")

    with pytest.raises(ProviderError) as exc:
        EuropeanaVideoSource(session=Boom()).search("x", n=1, api_key="SECRETKEY")
    assert "SECRETKEY" not in str(exc.value) and "***" in str(exc.value)
