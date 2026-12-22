"""Tests for the Wikimedia Commons source adapter (offline, injected session)."""

import pytest

from illustration.providers.wikimedia import WikimediaSource, WikimediaVideoSource


def test_normalize_and_mime_filter(make_session, wikimedia_payload):
    src = WikimediaSource(session=make_session({1: wikimedia_payload}))
    results = src.search("stormy harbour", n=10)
    # the audio file (mime audio/ogg) is dropped; only the image remains
    assert len(results) == 1
    r = results[0]
    assert r.provider == "wikimedia"
    assert r.id == "12345"
    assert r.title == "Stormy Harbour.jpg"  # "File:" prefix stripped
    assert r.url == "https://upload.wikimedia.example/Stormy_Harbour.jpg"
    assert r.thumbnail_url.endswith("330px-Stormy_Harbour.jpg")
    assert r.width == 1024 and r.height == 768
    assert r.license == "cc-by-sa-4.0"
    assert r.license_url.endswith("/by-sa/4.0")
    assert r.author == "Alice"  # HTML stripped from Artist
    assert r.author_url == "https://commons.wikimedia.org/wiki/User:Alice"  # href lifted, // -> https
    assert r.description == "A stormy harbour at dusk."  # HTML stripped
    assert r.attribution == "Alice / CC BY-SA 4.0, via Wikimedia Commons"
    assert r.source_page_url.endswith("File:Stormy_Harbour.jpg")
    assert r.cacheable is True


def test_fixed_params_and_offset_pagination(make_session, wikimedia_payload):
    sess = make_session({1: wikimedia_payload})
    WikimediaSource(session=sess).search("harbour", n=5)
    sent = sess.calls[0]["params"]
    # fixed params are present
    assert sent["action"] == "query"
    assert sent["generator"] == "search"
    assert sent["gsrnamespace"] == "6"
    assert sent["prop"] == "imageinfo"
    # query goes to gsrsearch; pagination is offset-based
    assert sent["gsrsearch"] == "harbour"
    assert sent["gsrlimit"] == 5
    assert sent["gsroffset"] == 0


def test_offset_advances_on_page_two(make_session):
    # page 1 full (== per_page) forces a second page; assert gsroffset advances
    def img_page(idx):
        return {"query": {"pages": {str(idx): {
            "pageid": idx, "index": idx, "title": f"File:img{idx}.jpg",
            "imageinfo": [{"mime": "image/jpeg", "url": f"u{idx}", "width": 1, "height": 1,
                           "descriptionurl": "d", "extmetadata": {}}],
        }}}}
    # per_page becomes 1 (n=2, but we cap via max_per_page on the instance)
    src = WikimediaSource(session=make_session({1: img_page(1), 2: img_page(2)}))
    src.max_per_page = 1
    results = src.search("q", n=2)
    # page 2 must serve DIFFERENT content (the offset-aware fake honors gsroffset)
    assert [r.id for r in results] == ["1", "2"]
    offsets = [c["params"]["gsroffset"] for c in src._session.calls]
    assert offsets == [0, 1]


def test_no_key_needed(make_session, wikimedia_payload):
    sess = make_session({1: wikimedia_payload})
    WikimediaSource(session=sess).search("x", n=1)  # no api_key, no raise
    assert "Authorization" not in sess.calls[0]["headers"]


def test_raw_search_carries_fixed_params(make_session, wikimedia_payload):
    sess = make_session({1: wikimedia_payload})
    WikimediaSource(session=sess).raw_search(gsrsearch="harbour")
    sent = sess.calls[0]["params"]
    assert sent["action"] == "query"  # fixed_params present even in raw_search
    assert sent["gsrsearch"] == "harbour"


def test_nonempty_attribution_used_verbatim(make_session):
    payload = {"query": {"pages": {"1": {
        "pageid": 1, "index": 1, "title": "File:X.jpg",
        "imageinfo": [{"mime": "image/jpeg", "url": "u", "width": 1, "height": 1,
                       "descriptionurl": "d",
                       "extmetadata": {"Attribution": {"value": "Use freely, credit ACME"},
                                       "Artist": {"value": "ACME"},
                                       "LicenseShortName": {"value": "CC BY 4.0"}}}],
    }}}}
    r = WikimediaSource(session=make_session({1: payload})).search("x", n=1)[0]
    # the uploader's wording, verbatim, with the licence appended (#48)
    assert r.attribution == "Use freely, credit ACME / CC BY 4.0, via Wikimedia Commons"


@pytest.mark.parametrize("raw", ["EliziR", "  elizir. ", "<span>EliziR</span>"])
def test_an_attribution_that_is_only_the_author_gets_the_licence(make_session, raw):
    """illustration#22: rendering a bare-name Attribution as the credit names
    no licence, which CC BY-SA requires."""
    payload = {"query": {"pages": {"1": {
        "pageid": 1, "index": 1, "title": "File:X.jpg",
        "imageinfo": [{"mime": "image/jpeg", "url": "u", "width": 1, "height": 1,
                       "descriptionurl": "d",
                       "extmetadata": {"Attribution": {"value": raw},
                                       "Artist": {"value": "EliziR"},
                                       "LicenseShortName": {"value": "CC BY-SA 3.0"}}}],
    }}}}
    r = WikimediaSource(session=make_session({1: payload})).search("x", n=1)[0]
    assert r.attribution == "EliziR / CC BY-SA 3.0, via Wikimedia Commons"


def test_image_with_empty_extmetadata_normalizes(make_session):
    payload = {"query": {"pages": {"1": {
        "pageid": 1, "index": 1, "title": "File:X.jpg",
        "imageinfo": [{"mime": "image/png", "url": "u", "width": 1, "height": 1,
                       "descriptionurl": "d", "extmetadata": {}}],
    }}}}
    r = WikimediaSource(session=make_session({1: payload})).search("x", n=1)[0]
    assert r.license is None and r.author is None and r.attribution is None  # no crash


def test_attribution_and_href_helpers():
    from illustration.providers.wikimedia import _build_attribution, _first_href, _strip_html

    # attribution fallbacks
    assert _build_attribution("Bob", "CC0") == "Bob / CC0, via Wikimedia Commons"
    assert _build_attribution("Bob", None) == "Bob, via Wikimedia Commons"
    assert _build_attribution(None, "CC0") == "CC0, via Wikimedia Commons"
    assert _build_attribution(None, None) is None
    # href: absolute https stays, protocol-relative gets https:, none -> None
    assert _first_href('<a href="https://x/u">n</a>') == "https://x/u"
    assert _first_href('<a href="//x/u">n</a>') == "https://x/u"
    assert _first_href("no link here") is None
    assert _strip_html(None) is None and _strip_html("<b>x</b>") == "x"


def test_the_composed_credit_names_a_licence_without_a_short_name(make_session):
    """Review of #49: with no LicenseShortName the composed credit named no
    licence at all; it falls back to License, then LicenseUrl."""
    from illustration.licensing import mentions_license

    payload = {"query": {"pages": {"1": {
        "pageid": 1, "index": 1, "title": "File:X.jpg",
        "imageinfo": [{"mime": "image/jpeg", "url": "u", "width": 1, "height": 1,
                       "descriptionurl": "d",
                       "extmetadata": {"Attribution": {"value": "EliziR"},
                                       "Artist": {"value": "EliziR"},
                                       "License": {"value": "cc-by-sa-4.0"}}}],
    }}}}
    r = WikimediaSource(session=make_session({1: payload})).search("x", n=1)[0]
    assert r.attribution == "EliziR / cc-by-sa-4.0, via Wikimedia Commons"
    assert mentions_license(r.attribution)


def test_names_in_different_unicode_forms_still_match():
    import unicodedata

    from illustration.providers.wikimedia import _same_text

    assert _same_text(unicodedata.normalize("NFD", "José"), "José")


def _hit(make_session, attribution, *, licence="CC BY-SA 3.0", artist="EliziR"):
    em = {"Attribution": {"value": attribution}, "Artist": {"value": artist}}
    if licence:
        em["LicenseShortName"] = {"value": licence}
    payload = {"query": {"pages": {"1": {
        "pageid": 1, "index": 1, "title": "File:X.jpg",
        "imageinfo": [{"mime": "image/jpeg", "url": "u", "width": 1, "height": 1,
                       "descriptionurl": "d", "extmetadata": em}],
    }}}}
    return WikimediaSource(session=make_session({1: payload})).search("x", n=1)[0]


_SA3 = " / CC BY-SA 3.0, via Wikimedia Commons"


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Photo: EliziR", "Photo: EliziR" + _SA3),
        ("By EliziR, via Wikimedia Commons", "By EliziR" + _SA3),
        ("EliziR, via Wikimedia Commons;", "EliziR" + _SA3),
        ("EliziR; via WIKIMEDIA commons .", "EliziR" + _SA3),
        ("by EliziR \u2014 via Wikimedia Commons", "by EliziR" + _SA3),
        ("Photo: EliziR /", "Photo: EliziR" + _SA3),
        # review of #50: these "mention a licence" loosely but do not name
        # THIS one, so the audit flagged them; they now gain it
        ("\u00a9 EliziR", "\u00a9 EliziR" + _SA3),
        ("Copyright EliziR", "Copyright EliziR" + _SA3),
        ("CC BY EliziR", "CC BY EliziR" + _SA3),  # a different CC code
        ("Public domain, via Wikimedia Commons", "Public domain" + _SA3),
        # names this licence already: untouched, never doubled
        ("EliziR / CC BY-SA 3.0", "EliziR / CC BY-SA 3.0"),
        ("CC-BY-SA-3.0 by EliziR", "CC-BY-SA-3.0 by EliziR"),
        ("EliziR (cc-by-sa-3.0)", "EliziR (cc-by-sa-3.0)"),
    ],
)
def test_custom_wording_keeps_its_words_and_gains_the_licence(make_session, raw, expected):
    """#48: the rights-holder's wording is a verbatim prefix; the licence is
    appended exactly when the package's own audit would flag the credit."""
    from illustration import check_attributions

    r = _hit(make_session, raw)
    assert r.attribution == expected
    assert check_attributions([r]) == []


def test_no_known_licence_leaves_the_wording_alone(make_session):
    assert _hit(make_session, "Photo: EliziR", licence=None).attribution == "Photo: EliziR"


def test_origin_star_is_sent_so_a_browser_gets_cors_headers(make_session, wikimedia_payload):
    sess = make_session({1: wikimedia_payload})
    WikimediaSource(session=sess).search("harbour", n=5)
    assert sess.calls[0]["params"]["origin"] == "*"


@pytest.mark.parametrize(
    "segment, expected",
    [
        ("320px-X.jpg", "1280px-X.jpg"),
        ("320px-X.svg.png", "1280px-X.svg.png"),
        ("page1-320px-X.pdf.jpg", "page1-1280px-X.pdf.jpg"),
    ],
)
def test_thumbnail_at_width_handles_each_thumbnail_spelling(segment, expected):
    from illustration.providers.wikimedia import thumbnail_at_width

    base = "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/X"
    assert thumbnail_at_width(f"{base}/{segment}", 1280) == f"{base}/{expected}"


def test_thumbnail_at_width_leaves_an_original_url_alone():
    from illustration.providers.wikimedia import thumbnail_at_width

    url = "https://upload.wikimedia.org/wikipedia/commons/a/ab/X.jpg"
    assert thumbnail_at_width(url, 1280) == url


def test_thumbnail_at_width_handles_tiff_and_ignores_a_nonpositive_width():
    from illustration.providers.wikimedia import thumbnail_at_width

    base = "https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/X.tif"
    assert thumbnail_at_width(f"{base}/lossy-page1-320px-X.tif.jpg", 1280) == (
        f"{base}/lossy-page1-1280px-X.tif.jpg"
    )
    assert thumbnail_at_width(f"{base}/320px-X.tif.jpg", 0) == f"{base}/320px-X.tif.jpg"


@pytest.mark.parametrize(
    "raw", ["via Wikimedia Commons", "  via Wikimedia Commons.", "/ via wikimedia"]
)
def test_an_attribution_of_only_via_commons_still_credits_the_author(raw):
    """CC BY needs the author: wording with nothing before "via Wikimedia Commons"
    must not become " / CC BY-SA 4.0, via Wikimedia Commons" (sprint review)."""
    from illustration.providers.wikimedia import _attribution

    credit = _attribution(raw, "Alice", "CC BY-SA 4.0")
    assert credit == "Alice / CC BY-SA 4.0, via Wikimedia Commons"


# --- Commons video (#35) -------------------------------------------------------

_VIDEO_PAGE = {
    "pageid": 777, "ns": 6, "title": "File:Harbour storm.webm", "index": 1,
    "imageinfo": [{
        "mime": "video/webm", "mediatype": "VIDEO", "duration": 12.5, "width": 1280, "height": 720,
        "url": "https://upload.wikimedia.example/Harbour_storm.webm",
        "thumburl": "https://upload.wikimedia.example/thumb/Harbour_storm.webm/320px--Harbour_storm.webm.jpg",
        "descriptionurl": "https://commons.wikimedia.org/wiki/File:Harbour_storm.webm",
        "extmetadata": {
            "License": {"value": "cc-by-4.0"}, "LicenseShortName": {"value": "CC BY 4.0"},
            "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0"},
            "Artist": {"value": "<a href=\"//commons.wikimedia.org/wiki/User:Bob\">Bob</a>"},
            "ImageDescription": {"value": "A <b>storm</b>."},
        },
    }],
    "videoinfo": [{"derivatives": [
        {"src": "https://upload.wikimedia.example/Harbour_storm.480p.vp9.webm",
         "type": 'video/webm; codecs="vp9, opus"', "transcodekey": "480p.vp9.webm",
         "shorttitle": "WebM 480P", "width": 854, "height": 480},
        {"src": "https://upload.wikimedia.example/Harbour_storm.360p.webm",
         "type": 'video/webm; codecs="vp8, vorbis"', "transcodekey": "360p.webm", "width": 640, "height": 360},
        {"type": "video/webm"},  # no src: dropped
        {"src": "https://upload.wikimedia.example/Harbour_storm.webm", "type": "video/webm"},  # the original
        {"src": "https://upload.wikimedia.example/p.m3u8", "type": "application/vnd.apple.mpegurl"},  # a playlist
    ]}],
}
_IMAGE_PAGE = {
    "pageid": 5, "ns": 6, "title": "File:Still.jpg", "index": 2,
    "imageinfo": [{"mime": "image/jpeg", "mediatype": "BITMAP", "url": "u", "width": 1, "height": 1,
                   "descriptionurl": "d", "extmetadata": {}}],
}


def test_video_source_normalizes_derivatives_and_drops_non_video(make_session):
    from illustration.providers.wikimedia import WikimediaVideoSource

    sess = make_session({1: {"query": {"pages": [_VIDEO_PAGE, _IMAGE_PAGE]}}})
    results = WikimediaVideoSource(session=sess).search("storm", n=10)
    assert [r.id for r in results] == ["777"]
    r = results[0]
    assert r.media_type == "video" and r.provider == "wikimedia_video"
    assert r.duration_s == 12.5 and r.width == 1280
    assert r.url.endswith("Harbour_storm.webm") and r.poster_url.endswith(".jpg")
    assert [(x.mime_type, x.video_codec, x.height, x.quality_label) for x in r.renditions] == [
        ("video/webm", "vp9", 480, "WebM 480P"),
        ("video/webm", "vp8", 360, "360p.webm"),
    ]
    # the licence / attribution path is the image source's
    assert r.license == "cc-by-4.0" and r.author == "Bob"
    assert r.attribution == "Bob / CC BY 4.0, via Wikimedia Commons"
    assert r.description == "A storm."


def test_video_source_asks_for_filetype_video_and_derivatives(make_session):
    from illustration.providers.wikimedia import WikimediaVideoSource

    sess = make_session({1: {"query": {"pages": [_VIDEO_PAGE]}}})
    WikimediaVideoSource(session=sess).search("storm", n=1)
    sent = sess.calls[0]["params"]
    assert sent["gsrsearch"] == "storm filetype:video"
    assert sent["prop"] == "imageinfo|videoinfo" and sent["viprop"] == "derivatives|metadata"
    # a file-title lookup is not a search: no filter appended
    sess = make_session({1: {"query": {"pages": [_VIDEO_PAGE]}}})
    WikimediaVideoSource(session=sess).search("File:Harbour storm.webm", n=1)
    assert "gsrsearch" not in sess.calls[0]["params"]


def _entries(**values):
    """MediaWiki's name/value list, the shape ``viprop=metadata`` uses at every level."""
    return [{"name": k, "value": v} for k, v in values.items()]


def _ogg(*types):
    streams = [{"name": i, "value": _entries(serial=i, type=t)} for i, t in enumerate(types)]
    return _entries(version=2, streams=streams, length=22.0)


_TRACK_DROPPED = [{"name": 0, "value": "Missing mandatory TrackUID for audio track"}]
_ORDINARY_WARNING = [{"name": 0, "value": "Unhandled seekhead element at 71"}]
_WEBM_PICTURE = dict(fileformat="webm", video=_entries(dataformat="vp9"))


@pytest.mark.parametrize(
    "metadata, has_audio",
    [
        (_entries(**_WEBM_PICTURE, audio=_entries(dataformat="opus", channels=2)), True),
        (_entries(**_WEBM_PICTURE), False),  # a silent film
        (_entries(**_WEBM_PICTURE, audio=[]), False),
        (_entries(**{**_WEBM_PICTURE, "fileformat": "matroska"}), False),
        (_entries(**_WEBM_PICTURE, error=_entries(e="broke off")), None),
        (_entries(**_WEBM_PICTURE, warning=_TRACK_DROPPED), None),
        (_entries(**_WEBM_PICTURE, warning=_ORDINARY_WARNING), False),
        (_ogg("Theora", "Vorbis"), True),
        (_ogg("Theora", "Opus"), True),
        (_ogg("Theora", "Speex"), True),
        (_ogg("FLAC", "Theora"), True),
        (_ogg("Theora"), False),
        (_ogg("Skeleton", "Theora"), None),  # one the reader never names
        (_ogg("Theora", "Dirac"), None),  # a stream nobody named here
        (_ogg(), None),
        (_entries(fileformat="webm"), None),  # no track was read at all
        (_entries(fileformat="mpeg", video=_entries(dataformat="mpeg2")), None),
        (_entries(fileformat="mpeg", audio=_entries(dataformat="mp2")), True),
        (_entries(error="unreadable"), None),
        ([], None),
        (None, None),
        ("0", None),
        ([None, {"value": 1}, {"name": ["x"]}], None),
        (_entries(fileformat=["webm"], video=[]), None),
        (_ogg(["Theora"]), None),
    ],
)
def test_video_source_reads_has_audio_from_the_files_own_tracks(
    make_session, metadata, has_audio
):
    """Never from the derivatives: this page's all say "opus" or "vorbis", as a silent
    file's do on Commons."""
    from illustration.providers.wikimedia import WikimediaVideoSource

    video = {**_VIDEO_PAGE["videoinfo"][0], "metadata": metadata}
    page = {**_VIDEO_PAGE, "videoinfo": [video]}
    sess = make_session({1: {"query": {"pages": [page]}}})
    (result,) = WikimediaVideoSource(session=sess).search("storm", n=1)
    assert result.has_audio is has_audio
    assert len(result.renditions) == 2


def test_a_video_page_is_one_short_of_the_scaled_image_limit(make_session):
    """At 50 the thumbnails use up the limit and no file gets its ``videoinfo``."""
    from illustration.providers.wikimedia import WikimediaVideoSource

    sess = make_session({1: {"query": {"pages": []}}})
    WikimediaVideoSource(session=sess).search("storm", n=200)
    assert sess.calls[0]["params"]["gsrlimit"] == 49
    assert WikimediaSource.max_per_page == 50


def test_a_response_without_metadata_leaves_has_audio_unknown(make_session):
    """A search cached before the metadata was asked for still reads."""
    from illustration.providers.wikimedia import WikimediaVideoSource

    sess = make_session({1: {"query": {"pages": [_VIDEO_PAGE]}}})
    (result,) = WikimediaVideoSource(session=sess).search("storm", n=1)
    assert result.has_audio is None


def test_video_source_is_registered_and_does_not_disturb_the_image_source():
    from illustration import default_sources, sources

    assert sources["wikimedia_video"].info.media_type == "video"
    assert "wikimedia_video" not in default_sources()
    assert "wikimedia_video" in default_sources("video")
    assert "viprop" not in WikimediaSource.fixed_params  # the image source is unchanged


def test_video_category_query_searches_inside_the_category_with_paging(make_session):
    from illustration.providers.wikimedia import WikimediaVideoSource

    src = WikimediaVideoSource(session=make_session({1: {"query": {"pages": []}}}))
    p = src._query_params("Category:Storms in harbours", page=2, per_page=10)
    assert p["gsrsearch"] == 'incategory:"Storms in harbours" filetype:video'
    assert p["gsroffset"] == 10 and "gcmtitle" not in p


def test_audio_only_webm_is_not_a_video(make_session):
    from illustration.providers.wikimedia import WikimediaVideoSource

    audio = {**_VIDEO_PAGE, "imageinfo": [{**_VIDEO_PAGE["imageinfo"][0], "mediatype": "AUDIO"}]}
    assert WikimediaVideoSource(session=make_session({1: {"query": {"pages": [audio]}}})).search("x", n=3) == []


# --- a lookup by exact titles, and a category -------------------------------------------


class _Commons:
    """Answers a lookup as Commons does: one page per distinct title, a missing one without
    a pageid, and the members of a category from the first unless ``gcmcontinue`` says."""

    def __init__(self, *, missing=(), members=()):
        self.missing, self.members, self.asked = set(missing), list(members), []

    def get(self, url, params=None, headers=None, timeout=None):
        self.asked.append(params)
        body = {}
        if "gcmtitle" in params:
            start = int(params.get("gcmcontinue", 0))
            end = start + params["gcmlimit"]
            names = self.members[start:end]
            if end < len(self.members):
                body["continue"] = {"gcmcontinue": str(end), "continue": "gcmcontinue||"}
        else:
            names = list(dict.fromkeys(t for t in params["titles"].split("|") if t))
        if names:
            pages = {page["title"]: page for page in map(self._page, names)}
            body["query"] = {"pages": list(pages.values())}
        return _Answer(body)

    def _page(self, name):
        if name in self.missing:
            return {"title": name, "missing": True}
        kind = name.rpartition(".")[2]
        mime, mediatype = {"webm": ("video/webm", "VIDEO"), "pdf": ("application/pdf", "OFFICE")}.get(
            kind, ("image/jpeg", "BITMAP"))
        info = {"mime": mime, "mediatype": mediatype, "url": name, "extmetadata": {}}
        return {"pageid": name, "title": name, "imageinfo": [info]}


class _Answer:
    status_code, headers = 200, {}

    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body

    def raise_for_status(self):
        pass


def _titles(count, ext="jpg"):
    return [f"File:Pier {k}.{ext}" for k in range(count)]


@pytest.mark.parametrize(
    "source, ext, slices",
    [(WikimediaSource, "jpg", [50, 10]), (WikimediaVideoSource, "webm", [49, 11])],
)
def test_many_titles_are_asked_for_in_slices_and_come_back_once(source, ext, slices):
    commons = _Commons()
    titles = _titles(60, ext)
    results = source(session=commons).search("|".join([*titles, titles[0]]), n=100)
    assert [r.id for r in results] == titles
    assert [len(p["titles"].split("|")) for p in commons.asked] == slices


def test_two_spellings_of_a_file_are_one_result():
    commons = _Commons()
    results = WikimediaSource(session=commons).search("File:A b.jpg|file:a_b.jpg|File:C.jpg", n=3)
    assert [r.id for r in results] == ["File:A b.jpg", "File:C.jpg"]
    assert len(commons.asked) == 1


def test_missing_titles_before_a_good_one_do_not_hide_it():
    titles = _titles(80)
    commons = _Commons(missing=titles[:70])
    results = WikimediaSource(session=commons).search("|".join(titles), n=1)
    assert [r.id for r in results] == [titles[70]]


def test_a_page_commons_made_shorter_is_not_the_last():
    """Commons can still merge two titles we take for different ones."""
    titles = _titles(60)
    commons = _Commons()
    whole = commons._page
    commons._page = lambda name: whole(titles[0] if name == titles[1] else name)
    results = WikimediaSource(session=commons).search("|".join(titles), n=60)
    assert titles[59] in [r.id for r in results]


def test_a_category_is_paged_as_the_response_says():
    """Without its ``gcmcontinue`` a second request would repeat the first page."""
    plans = [f"File:Plan {k}.pdf" for k in range(10)]
    commons = _Commons(members=[*plans, *_titles(13)])
    results = WikimediaSource(session=commons).search("Category:Piers", n=10)
    assert [r.id for r in results] == _titles(10)
    assert len(commons.asked) == 2
    everything = _Commons(members=_titles(20))
    results = WikimediaSource(session=everything).search("Category:Piers", n=30)
    assert [r.id for r in results] == _titles(20)
    full_page = _Commons(members=_titles(10))
    results = WikimediaSource(session=full_page).search("Category:Piers", n=10)
    assert len(results) == 10


def test_the_last_full_page_of_a_category_is_not_asked_for_again():
    commons = _Commons(members=["File:Plan.pdf", *_titles(9)])
    results = WikimediaSource(session=commons).search("Category:Piers", n=10)
    assert [r.id for r in results] == _titles(9)
    assert len(commons.asked) == 1


def test_a_video_category_is_paged_by_offset():
    films = _titles(60, "webm")

    class Search(_Commons):
        def get(self, url, params=None, headers=None, timeout=None):
            self.asked.append(params)
            start = params["gsroffset"]
            names = films[start : start + params["gsrlimit"]]
            return _Answer({"query": {"pages": [self._page(n) for n in names]}})

    results = WikimediaVideoSource(session=Search()).search("Category:Piers", n=55)
    assert [r.id for r in results] == films[:55]


def test_a_title_is_sent_as_it_was_given():
    """Commons capitalises by itself, and not every letter: it finds the Georgian file only
    under the letter as written."""
    commons = _Commons()
    WikimediaSource(session=commons).search("File:\u10d0. \u10de.jpg|image:b_c.jpg", n=2)
    assert commons.asked[0]["titles"] == "File:\u10d0. \u10de.jpg|File:b c.jpg"


def test_more_titles_than_a_search_can_ask_for_are_refused():
    with pytest.raises(ValueError, match="at most 1250"):
        WikimediaSource(session=_Commons()).search("|".join(_titles(1251)), n=1)
