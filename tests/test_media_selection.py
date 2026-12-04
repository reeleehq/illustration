"""Media-type selection (#33): ``search(media=)``, the duration post-filter, ``resolve``."""

import warnings

import pytest

from illustration import NoSourcesWarning, facade, resolve
from illustration.base import RetrievalSource, SourceInfo
from illustration.registry import (
    default_sources,
    get_source,
    list_sources,
    register_source,
    unregister_source,
)
from illustration.schema import ImageResult, VideoResult


class _Fake(RetrievalSource):
    """A source whose search returns canned results; ``resolve`` adds a rendition note."""

    def __init__(self, name, media_type, results):
        self.name = name
        self.info = SourceInfo(name=name, media_type=media_type)
        super().__init__()
        self._results = results

    def _items(self, response):  # pragma: no cover
        return []

    def _normalize(self, item, *, query):  # pragma: no cover
        ...

    def search(self, query, *, n=10, api_key=None, native_params=None, **canonical):
        return list(self._results)[:n]

    def resolve(self, result):
        return result.model_copy(update={"title": "resolved"})


def _video(i, duration):
    return VideoResult(provider="vid", id=str(i), url=f"v{i}", duration_s=duration)


@pytest.fixture
def sources(monkeypatch):
    img = _Fake("img", "image", [ImageResult(provider="img", id="1", url="u")])
    vid = _Fake("vid", "video", [_video(1, 3), _video(2, 8), _video(3, None), _video(4, 20)])
    # the built-in video sources are set aside: these tests own the video registry
    builtin = [
        get_source(n) for n in list_sources() if get_source(n).info.media_type == "video"
    ]
    monkeypatch.setattr("illustration.registry.DFLT_VIDEO_SOURCES", ("vid",))
    for b in builtin:
        unregister_source(b.name)
    register_source(img)
    register_source(vid)
    try:
        yield img, vid
    finally:
        unregister_source("img")
        unregister_source("vid")
        for b in builtin:
            register_source(b)


def test_default_media_is_image_and_unchanged(sources):
    assert [r.id for r in facade.search("q", source="img", cache=False)] == ["1"]
    assert "vid" not in default_sources()  # a video source is never an image default
    assert default_sources("video") == ["vid"]


def test_video_search_selects_video_sources(sources):
    hits = facade.search("q", media="video", cache=False)
    assert [h.id for h in hits] == ["1", "2", "3", "4"]
    assert all(h.media_type == "video" for h in hits)


def test_no_video_source_is_an_empty_result_with_a_reason(sources):
    unregister_source("vid")
    with pytest.warns(NoSourcesWarning, match="no video source"):
        assert facade.search("q", media="video", cache=False) == []


def test_source_of_the_other_media_is_refused(sources):
    with pytest.raises(ValueError, match="serves video, not image"):
        facade.search("q", source="vid", cache=False)
    with pytest.raises(ValueError, match="serves image, not video"):
        facade.search("q", source="img", media="video", cache=False)
    with pytest.raises(ValueError, match="media must be"):
        facade.search("q", media="audio", cache=False)


def test_duration_bounds_are_a_facade_post_filter(sources):
    ids = lambda **kw: [h.id for h in facade.search("q", media="video", cache=False, **kw)]  # noqa: E731
    assert ids(min_duration=5) == ["2", "4"]  # 3 is short; 3's None duration is dropped
    assert ids(max_duration=10) == ["1", "2"]
    assert ids(min_duration=5, max_duration=10) == ["2"]
    assert ids(min_duration=3, max_duration=8) == ["1", "2"]  # inclusive


def test_duration_bounds_need_video_and_order(sources):
    with pytest.raises(ValueError, match="need media='video'"):
        facade.search("q", source="img", min_duration=1, cache=False)
    with pytest.raises(ValueError, match="above max_duration"):
        facade.search("q", media="video", min_duration=9, max_duration=1, cache=False)


def test_rerank_and_dedupe_are_image_only(sources):
    with pytest.raises(ValueError, match="rerank is for images|built-in rerank"):
        facade.search("q", media="video", rerank=True, cache=False)
    with pytest.raises(ValueError, match="dedupe is for images"):
        facade.search("q", media="video", dedupe=True, cache=False)
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # "auto" is simply off for video
        facade.search("q", media="video", cache=False)


def test_resolve_hook_defaults_to_a_noop_and_is_per_item(sources):
    img, _ = sources
    image = ImageResult(provider="img", id="1", url="u")
    assert RetrievalSource.resolve(img, image) is image  # the base hook returns it as it is
    out = resolve(_video(1, 3))
    assert out.title == "resolved" and out.id == "1"
    assert resolve(_video(1, 3), source="vid").title == "resolved"


def test_media_type_must_be_known():
    with pytest.raises(ValueError, match="media_type must be one of"):
        _Fake("bad", "audio", [])


def test_duration_bounds_are_validated_and_callable_rerank_allowed(sources):
    for bad in ("3", float("nan"), -1):
        with pytest.raises(ValueError, match="finite number"):
            facade.search("q", media="video", min_duration=bad, cache=False)
    with pytest.raises(ValueError, match="media must be"):
        default_sources("audio")
    with pytest.raises(ValueError, match="media_type must be one of"):
        SourceInfo(name="x", media_type="audio")
    facade.search("q", media="video", dedupe=None, cache=False)  # falsy: fine
    assert facade.search("q", media="video", rerank=lambda q, r: [1.0] * len(r), cache=False)
