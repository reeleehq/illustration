"""Tests for the Pexels source adapter (offline, injected session)."""

import pytest

from illustration.credentials import using_credentials
from illustration.errors import MissingCredentialError
from illustration.providers.pexels import PexelsSource


def test_normalize(make_session, pexels_payload):
    src = PexelsSource(session=make_session({1: pexels_payload}))
    results = src.search("harbour", n=1, api_key="test-key")
    assert len(results) == 1
    r = results[0]
    assert r.provider == "pexels"
    assert r.id == "123"  # coerced to str
    # url is the full-res image, NOT the web page
    assert r.url == "https://images.pexels.example/123/orig.jpg"
    assert r.thumbnail_url == "https://images.pexels.example/123/tiny.jpg"
    assert r.source_page_url == "https://www.pexels.com/photo/123/"  # the page
    assert r.description == "A stormy harbour at dusk"
    assert r.tags == []  # Pexels returns none
    assert r.license == "Pexels License"
    assert r.attribution == "Photo by John Smith on Pexels"
    assert r.author == "John Smith"
    assert r.avg_color == "#5A6B7C"
    assert r.cacheable is True


def test_authorization_header_is_raw_key_no_bearer(make_session, pexels_payload):
    sess = make_session({1: pexels_payload})
    PexelsSource(session=sess).search("x", n=1, api_key="RAWKEY")
    auth = sess.calls[0]["headers"]["Authorization"]
    assert auth == "RAWKEY"
    assert not auth.startswith("Bearer ")


def test_missing_key_raises(make_session, pexels_payload, monkeypatch):
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    monkeypatch.setattr("illustration.credentials._config_store_get", lambda key: None)
    src = PexelsSource(session=make_session({1: pexels_payload}))
    with pytest.raises(MissingCredentialError):
        src.search("x", n=1)


def test_key_via_using_credentials(make_session, pexels_payload):
    sess = make_session({1: pexels_payload})
    src = PexelsSource(session=sess)
    with using_credentials(pexels="CTXKEY"):
        results = src.search("x", n=1)
    assert results[0].provider == "pexels"
    assert sess.calls[0]["headers"]["Authorization"] == "CTXKEY"


def test_raw_search_also_requires_key(make_session, pexels_payload, monkeypatch):
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    monkeypatch.setattr("illustration.credentials._config_store_get", lambda key: None)
    src = PexelsSource(session=make_session({1: pexels_payload}))
    with pytest.raises(MissingCredentialError):
        src.raw_search(query="x")


def test_color_passthrough_and_content_type_dropped(make_session, pexels_payload):
    sess = make_session({1: pexels_payload})
    PexelsSource(session=sess).search("x", n=1, api_key="k", color="red", content_type="photo")
    sent = sess.calls[0]["params"]
    assert sent["color"] == "red"  # color passes through to Pexels
    assert "content_type" not in sent and "image_type" not in sent  # unsupported -> dropped


# --- Pexels videos (#34) --------------------------------------------------------


def test_video_normalizer_and_rights_record(make_session, pexels_video_payload):
    from illustration.providers.pexels import PexelsVideoSource

    src = PexelsVideoSource(session=make_session({1: pexels_video_payload}))
    first, bare = src.search("harbour", n=10, api_key="K")
    assert first.media_type == "video" and first.provider == "pexels_video"
    assert first.id == "2499611" and first.duration_s == 22.0
    assert first.url.endswith("1.hd.mp4?s=bbb&profile_id=175")  # the widest progressive file
    assert [(r.quality_label, r.width, r.fps) for r in first.renditions] == [("sd", 960, 25.0), ("hd", 1920, 25.0), (None, 480, 29.97)]
    assert all(r.mime_type == "video/mp4" for r in first.renditions)  # the hls playlist is not a rendition
    assert first.poster_url.endswith("fit=crop&h=630&w=1200") and len(first.preview_frames) == 2
    # rights: one constant licence, the videographer credited, cacheable, audio unknown
    assert first.license == "Pexels License" and first.license_url == "https://www.pexels.com/license/"
    assert first.attribution == "Video by Joey Farina on Pexels"
    assert first.author == "Joey Farina" and first.author_url == "https://www.pexels.com/@joey"
    assert first.cacheable is True and first.has_audio is None
    assert first.source_page_url.endswith("stormy-harbour-2499611/")
    # a clip with no files falls back to its page; no name -> a generic credit
    assert bare.url == bare.source_page_url and bare.renditions == []
    assert bare.attribution == "Video from Pexels" and bare.author is None and bare.author_url is None


def test_video_request_shape(make_session, pexels_video_payload):
    from illustration.providers.pexels import PexelsVideoSource

    sess = make_session({1: pexels_video_payload})
    PexelsVideoSource(session=sess).search("harbour", n=3, api_key="K", orientation="landscape", size="medium", color="red")
    call = sess.calls[0]
    assert call["url"] == "https://api.pexels.com/v1/videos/search"
    assert call["headers"]["Authorization"] == "K"  # raw key, no Bearer
    assert call["params"]["query"] == "harbour" and call["params"]["orientation"] == "landscape"
    assert call["params"]["size"] == "medium" and "color" not in call["params"]


def test_video_source_shares_the_photo_key_and_is_registered(monkeypatch):
    from illustration import default_sources, resolve_api_key, sources
    from illustration.credentials import credential_name

    assert credential_name("pexels_video") == "pexels"  # one key for both Pexels APIs
    monkeypatch.setenv("PEXELS_API_KEY", "ENVKEY")
    assert resolve_api_key("pexels_video") == "ENVKEY"
    assert sources["pexels_video"].info.media_type == "video"
    assert default_sources("video") == ["wikimedia_video"]  # the keyless one is the default
    assert "pexels_video" not in default_sources()


def test_a_bare_video_search_never_needs_a_key(monkeypatch):
    # regression (review of #34): a keyed video source in the default fan-out made
    # `search(q, media="video")` raise MissingCredentialError without a key
    from illustration import facade
    from illustration.registry import get_source

    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    names = facade._resolve_source_names(None, "video")
    assert names == ["wikimedia_video"] and "pexels_video" not in names


def test_using_credentials_for_pexels_reaches_the_video_source(monkeypatch):
    from illustration import resolve_api_key, using_credentials
    from illustration.credentials import check_requirements
    from illustration.errors import MissingCredentialError

    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    with using_credentials(pexels="BOUND"):
        assert resolve_api_key("pexels_video") == "BOUND"
    with pytest.raises(MissingCredentialError, match="PEXELS_API_KEY"):
        check_requirements("pexels_video")
