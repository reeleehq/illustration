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
        "Polygoon-Profilti / \u201cStorm over the harbour\u201d / CC BY-SA 4.0, "
        "Netherlands Institute for Sound and Vision via Europeana"
    )
    assert cc.source_page_url == "https://www.openbeelden.example/media/1234"
    # a rights statement: no author, in copyright, not cacheable, shown as what it is
    assert restricted.license_url == "http://rightsstatements.org/vocab/InC-EDU/1.0/"
    assert restricted.author is None and restricted.cacheable is False
    assert restricted.attribution == (
        "\u201cA film still in copyright\u201d / In Copyright - Educational Use Permitted, A Regional Archive via Europeana"
    )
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
    assert call["params"]["rows"] == 10 and call["params"]["cursor"] == "*"
    assert "start" not in call["params"]


def test_paging_is_by_cursor_so_it_can_pass_a_thousand_records():
    src = EuropeanaVideoSource()
    assert src._page_params(page=1, per_page=50) == {"rows": 50, "cursor": "*"}
    assert src._page_params(page=3, per_page=50) == {"rows": 50}  # the cursor rides from the last response
    assert src._next_page_params({"nextCursor": "AoE/abc"}) == {"cursor": "AoE/abc"}
    assert src._next_page_params({"items": []}) is None  # no nextCursor: the last page


class _Pages:
    """A session answering call number i with ``payloads[i]`` (a cursor search is sequential)."""

    def __init__(self, payloads):
        self.payloads, self.calls = list(payloads), []

    def get(self, url, params=None, headers=None, timeout=None):
        from conftest import FakeResponse

        self.calls.append(dict(params or {}))
        return FakeResponse(self.payloads[len(self.calls) - 1])


def _record(i):
    return {"id": f"/1/r{i}", "title": [f"t{i}"], "rights": ["http://creativecommons.org/publicdomain/mark/1.0/"],
            "edmIsShownBy": [f"https://m.example/{i}.mp4"]}


def test_a_deep_search_follows_nextCursor_instead_of_an_offset():
    unplayable = {"id": "/1/none", "rights": ["http://creativecommons.org/publicdomain/mark/1.0/"]}  # dropped
    sess = _Pages([
        {"items": [_record(1), unplayable, _record(2)], "nextCursor": "AoE/a+b=="},
        {"items": [_record(3), unplayable, _record(4)], "nextCursor": "C2"},
    ])
    hits = EuropeanaVideoSource(session=sess).search("storm", n=3, api_key="K")
    assert [h.id for h in hits] == ["/1/r1", "/1/r2", "/1/r3"]
    assert [c.get("cursor") for c in sess.calls] == ["*", "AoE/a+b=="]
    assert all("start" not in c for c in sess.calls)


def test_a_full_page_without_a_nextCursor_stops_rather_than_repeating():
    unplayable = {"id": "/1/none", "rights": ["http://creativecommons.org/publicdomain/mark/1.0/"]}
    page = {"items": [_record(1), unplayable, _record(2)]}
    sess = _Pages([page, page])
    hits = EuropeanaVideoSource(session=sess).search("storm", n=3, api_key="K")
    assert len(hits) == 2 and len(sess.calls) == 1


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


def test_resolve_plays_a_media_file_when_the_hit_points_at_a_player_page(make_session, monkeypatch):
    from illustration.schema import VideoResult

    def hit(url):
        return VideoResult(
            provider="europeana_video", id="/2021803/Beeld_en_Geluid_BG_1234", url=url,
            license="cc-by-sa-4.0", license_url="http://creativecommons.org/licenses/by-sa/4.0/",
        )

    def record(*resources):
        return {"object": {"aggregations": [{"webResources": list(resources)}]}}

    small = {"about": "https://m.example/small.mp4", "ebucoreHasMimeType": "video/mp4",
             "ebucoreWidth": 320, "ebucoreHeight": 240, "ebucoreDuration": "1000"}
    big = {"about": "https://m.example/big.mp4", "ebucoreHasMimeType": "video/mp4",
           "ebucoreWidth": 1280, "ebucoreHeight": 720, "ebucoreDuration": "2000"}
    huge_other_rights = {"about": "https://m.example/huge.mp4", "ebucoreHasMimeType": "video/mp4",
                         "ebucoreWidth": 3840, "ebucoreHeight": 2160,
                         "webResourceEdmRights": ["http://creativecommons.org/licenses/by-nc/4.0/"]}
    monkeypatch.setenv("EUROPEANA_API_KEY", "K")

    def resolve(h, *resources):
        return EuropeanaVideoSource(session=make_session(response=record(*resources))).resolve(h)

    page = hit("https://player.example/watch/1234")
    out = resolve(page, small, big, huge_other_rights)  # the biggest file under the hit's own rights
    assert out.url == "https://m.example/big.mp4" and out.duration_s == 2.0
    assert page.url == "https://player.example/watch/1234"  # the hit is not mutated
    # the hit's url listed as a web page: still a player page
    html = {"about": page.url, "ebucoreHasMimeType": "text/html"}
    assert resolve(page, html, small).url == "https://m.example/small.mp4"
    # the hit's own file listed with no type: unknown, not a page, so its url stays
    own = {"about": "https://m.example/own.mp4"}
    kept = resolve(hit(own["about"]), own, big)
    assert kept.url == own["about"] and kept.duration_s is None
    # a record with no video file keeps the hit's url
    assert resolve(page).url == page.url


def test_a_ported_licence_is_credited_with_its_country_and_the_title():
    from illustration.providers.europeana import _attribution

    ported = "http://creativecommons.org/licenses/by/3.0/de/"
    assert _attribution("Ana", "Sturm", "A Museum", ported) == (
        "Ana / \u201cSturm\u201d / CC BY 3.0 DE, A Museum via Europeana"
    )
    unported = "http://creativecommons.org/licenses/by/3.0/"
    assert _attribution(None, None, None, unported) == "CC BY 3.0, via Europeana"


def test_an_error_body_that_echoes_the_key_does_not_leak_it(make_session):
    from illustration.errors import ProviderError

    body = '{"apikey": "SECRETKEY", "success": false, "error": "' + "x" * 190 + 'SECRETKEY"}'
    sess = make_session(status_code=400, text=body)
    with pytest.raises(ProviderError) as exc:
        EuropeanaVideoSource(session=sess).search("x", n=1, api_key="SECRETKEY")
    assert "SECRE" not in str(exc.value)  # redacted before the cut, so no head is left


def test_a_transport_error_is_not_chained_to_the_raw_error(monkeypatch):
    from illustration.errors import ProviderError

    class Boom:
        def get(self, url, params=None, headers=None, timeout=None):
            raise RuntimeError(f"cannot connect to {url}?wskey={params['wskey']}")

    with pytest.raises(ProviderError) as exc:
        EuropeanaVideoSource(session=Boom()).search("x", n=1, api_key="SECRETKEY")
    assert exc.value.__cause__ is None and exc.value.__context__ is None


def test_a_percent_encoded_key_is_redacted_too():
    from illustration.errors import ProviderError

    class Boom:
        def get(self, url, params=None, headers=None, timeout=None):
            raise RuntimeError(f"cannot connect to {url}?wskey=ab%2Bc%2Fd%3D")

    with pytest.raises(ProviderError) as exc:
        EuropeanaVideoSource(session=Boom()).search("x", n=1, api_key="ab+c/d=")
    assert "ab%2B" not in str(exc.value) and "ab+c" not in str(exc.value)


def test_a_key_echoed_with_lower_case_escapes_is_redacted():
    from illustration.errors import ProviderError

    class Boom:
        def get(self, url, params=None, headers=None, timeout=None):
            raise RuntimeError(f"cannot connect to {url}?wskey=ab%2bc%2fd%3d")

    with pytest.raises(ProviderError) as exc:
        EuropeanaVideoSource(session=Boom()).search("x", n=1, api_key="ab+c/d=")
    assert "ab%2b" not in str(exc.value)


@pytest.mark.parametrize(
    "record_rights, file_rights",
    [
        ("http://rightsstatements.org/vocab/NoC-NC/1.0/", "http://creativecommons.org/licenses/by/4.0/"),
        ("http://creativecommons.org/licenses/by-nc/4.0/", "http://creativecommons.org/publicdomain/zero/1.0/"),
    ],
)
def test_a_files_freer_rights_never_open_a_restricted_hit(make_session, monkeypatch, record_rights, file_rights):
    item = {"id": "/1/a", "rights": [record_rights], "edmIsShownBy": ["https://m.example/a.mp4"]}
    (hit,) = EuropeanaVideoSource(session=make_session({1: {"items": [item]}})).search("x", n=1, api_key="K")
    record = {"object": {"aggregations": [{"webResources": [
        {"about": hit.url, "ebucoreHasMimeType": "video/mp4", "webResourceEdmRights": file_rights},
    ]}]}}  # fmt: skip
    monkeypatch.setenv("EUROPEANA_API_KEY", "K")
    out = EuropeanaVideoSource(session=make_session(response=record)).resolve(hit)
    assert (out.license_url, out.cacheable, out.license) == (hit.license_url, hit.cacheable, hit.license)


def test_an_unknown_licence_stays_unknown_whatever_the_file_says(make_session, monkeypatch):
    item = {"id": "/1/a", "rights": ["http://creativecommons.org/licenses/by/4.0/", "http://rightsstatements.org/vocab/InC/1.0/"],
            "edmIsShownBy": ["https://m.example/a.mp4"]}  # fmt: skip
    (hit,) = EuropeanaVideoSource(session=make_session({1: {"items": [item]}})).search("x", n=1, api_key="K")
    record = {"object": {"aggregations": [{"webResources": [
        {"about": hit.url, "ebucoreHasMimeType": "video/mp4", "webResourceEdmRights": "http://creativecommons.org/licenses/by/4.0/"},
    ]}]}}  # fmt: skip
    monkeypatch.setenv("EUROPEANA_API_KEY", "K")
    out = EuropeanaVideoSource(session=make_session(response=record)).resolve(hit)
    assert out.license is None and out.cacheable is False


def test_a_hit_keeps_no_field_that_carries_the_key(make_session, europeana_video_payload):
    keyed = [{**item, "link": "https://api.europeana.eu/record/v2/1/a.json?wskey=SECRETKEY", "apikey": "SECRETKEY"}
             for item in europeana_video_payload["items"]]  # fmt: skip
    hits, _ = _search(make_session, {**europeana_video_payload, "items": keyed})
    assert hits and all("SECRETKEY" not in h.model_dump_json() for h in hits)


def test_resolve_gives_the_hit_the_rights_of_the_file_it_plays(make_session, europeana_video_payload, monkeypatch):
    (cc, _), _ = _search(make_session, europeana_video_payload)
    assert cc.cacheable
    inc = "http://rightsstatements.org/vocab/InC/1.0/"
    record = {"object": {"aggregations": [{"webResources": [
        {"about": cc.url, "ebucoreHasMimeType": "video/mp4", "webResourceEdmRights": inc},
    ]}]}}  # fmt: skip
    monkeypatch.setenv("EUROPEANA_API_KEY", "K")
    out = EuropeanaVideoSource(session=make_session(response=record)).resolve(cc)
    assert out.license_url == inc and out.license != cc.license and out.cacheable is False
    assert "In Copyright" in (out.attribution or "") and out.renditions == []
    assert out.license_conditions is None  # not the old licence's
    assert license_allowlist([out], allow=DFLT_LICENSE_ALLOWLIST) == []
