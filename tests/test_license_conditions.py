"""What a licence asks beyond its name reaches each result, the gate and storage (#77)."""

import json

import pytest

import illustration
from illustration import LICENSE_CONDITIONS, ImageResult, VideoResult, without_conditions
from illustration.config import DFLT_LICENSE_ALLOWLIST
from illustration.licensing import _CONDITIONS_OF, CC_CODES, license_conditions, normalize_license
from illustration.persistence import _CandidateRef
from illustration.providers.nasa import _NASA_CONDITIONS
from illustration.providers.wikimedia import COMMONS_RESTRICTIONS
from illustration.registry import get_source
from illustration.schema import checked_conditions, parse_media_result


def _hit(license, **kw):
    return ImageResult(provider="p", id=str(license), url="u", license=license, **kw)


def test_every_condition_named_has_a_sentence_and_every_sentence_is_used():
    named = {c for conditions in _CONDITIONS_OF.values() for c in conditions} | set(_NASA_CONDITIONS)
    assert set(COMMONS_RESTRICTIONS.values()) <= named
    assert named == set(LICENSE_CONDITIONS)


def test_every_licence_the_default_gate_lets_through_has_known_conditions():
    """Else the second gate drops it as unknown, or a caller reads `None` as "none"."""
    assert set(DFLT_LICENSE_ALLOWLIST) | CC_CODES <= set(_CONDITIONS_OF)
    assert all(normalize_license(code) == code for code in _CONDITIONS_OF)  # reachable


@pytest.mark.parametrize("license", [None, "", "rs-inc-1.0", "PD-USGov", "all rights reserved"])
def test_unknown_is_none_and_never_an_empty_list(license):
    assert license_conditions(license) is None
    assert _hit(license).license_conditions is None


def test_a_result_gets_its_conditions_built_or_read_back():
    expected = list(_CONDITIONS_OF["pixabay-license"])
    hit = _hit("Pixabay License")
    assert hit.license_conditions == expected
    old = {k: v for k, v in hit.model_dump().items() if k != "license_conditions"}  # an older cache
    assert parse_media_result(old).license_conditions == expected
    video = VideoResult(provider="p", id="1", url="u", license="CC0")
    assert video.license_conditions == []


def test_a_provider_that_knows_more_is_not_overwritten():
    assert _hit("cc0", license_conditions=["likeness-permission"]).license_conditions == ["likeness-permission"]


def test_not_known_is_a_providers_word_too_and_survives_a_round_trip():
    hit = _hit("cc0", license_conditions=None)
    assert hit.license_conditions is None
    assert parse_media_result(hit.model_dump()).license_conditions is None


def test_a_copy_with_another_licence_gets_that_ones_conditions():
    """What `resolve()` does when a file's own rights are stricter than the search said."""
    hit = _hit("cc0")
    assert hit.model_copy(update={"license": "rs-inc-1.0"}).license_conditions is None
    assert hit.model_copy(update={"license": "by"}).license_conditions == ["no-implied-endorsement"]
    assert hit.model_copy(update={"title": "t"}).license_conditions == []
    nasa = _nasa()
    assert nasa.model_copy(update={"title": "t"}).license_conditions == list(_NASA_CONDITIONS)


@pytest.mark.parametrize("added", [["no-official-insignia"], None])
def test_what_a_provider_said_outlives_a_licence_read_again(added):
    """`resolve()` may write the licence it reads whether or not it changed."""
    nasa = _nasa()
    assert nasa.model_copy(update={"license": nasa.license}).license_conditions == list(_NASA_CONDITIONS)
    marked = _hit("pd", license_conditions=added)
    assert marked.model_copy(update={"license": "pd"}).license_conditions == added
    assert marked.model_copy(update={"license": "cc0"}).license_conditions == added


@pytest.mark.parametrize("config", [{"frozen": True}, {"validate_assignment": True}])
def test_a_strict_subclass_can_still_be_built(config):
    strict = type("Strict", (ImageResult,), {"model_config": config, "__module__": __name__})
    assert strict(provider="p", id="1", url="u", license="cc0").license_conditions == []
    assert strict(provider="p", id="1", url="u").license_conditions is None


@pytest.mark.parametrize(
    "restrictions, expected",
    [
        ("", []),
        (None, []),
        ("insignia|trademarked", ["no-official-insignia", "no-third-party-marks-on-goods"]),
        ("personality", ["likeness-permission"]),
        ("insignia|nazi", None),  # a restriction no condition says
        (["insignia"], None),  # not the list Commons writes
    ],
)
def test_commons_own_restrictions_reach_the_result(restrictions, expected):
    em = {"License": {"value": "pd"}}
    if restrictions is not None:
        em["Restrictions"] = {"value": restrictions}
    info = {"url": "https://x/a.png", "mime": "image/png", "extmetadata": em}
    item = {"pageid": 1, "title": "File:NASA logo.svg", "imageinfo": [info]}
    assert get_source("wikimedia")._normalize(item, query="q").license_conditions == expected


def test_no_refusal_is_no_gate_and_a_wrong_one_is_named():
    assert checked_conditions(None) == checked_conditions([]) == frozenset()
    with pytest.raises(ValueError, match="unknown licence condition"):
        checked_conditions([None, "x"])


def test_a_condition_with_no_code_here_is_not_known():
    hit = _hit("cc0", license_conditions=["no-standalone_resale"])
    assert without_conditions([hit], ["likeness-permission"]) == []


def test_a_frame_of_a_video_goes_through_the_same_gate():
    from illustration import FrameHit

    frames = [FrameHit("v", "https://x/v", 1.0, 0.5, license=c) for c in ("by", "cc0", None)]
    kept = without_conditions(frames, ["no-implied-endorsement"])
    assert [f.license for f in kept] == ["cc0"]


def test_results_do_not_share_the_table():
    _hit("by").license_conditions.append("x")
    assert _hit("by").license_conditions == ["no-implied-endorsement"]


def _nasa(**data):
    item = {"data": [{"nasa_id": "a", "title": "Launch", **data}], "links": []}
    return get_source("nasa_video")._normalize(item, query="q")


def test_nasa_adds_its_own_rules_but_not_to_someone_elses_work():
    assert _nasa().license_conditions == list(_NASA_CONDITIONS)
    assert _nasa(copyright="Somebody").license_conditions is None


def test_the_gate_drops_what_is_refused_and_what_is_not_known():
    hits = [_hit(x) for x in ("cc0", "by-sa", "Pexels License", "Pixabay License", None)]
    kept = lambda *refuse: [r.license for r in without_conditions(hits, refuse)]
    assert kept("no-standalone-resale") == ["cc0", "by-sa"]
    assert kept("no-standalone-distribution") == ["cc0", "by-sa", "Pexels License"]
    assert kept("no-third-party-marks-on-goods") == ["cc0", "by-sa", "Pexels License"]
    assert kept("no-implied-endorsement") == ["cc0", "Pixabay License"]
    assert len(kept()) == len(hits)


def test_a_misspelt_condition_is_an_error_not_an_open_gate():
    with pytest.raises(ValueError, match="no-resale"):
        without_conditions([_hit("cc0")], {"no-resale"})
    with pytest.raises(ValueError, match="no-resale"):
        without_conditions([], "no-resale")  # a bare string is one code, not its letters


def test_search_applies_it_with_or_without_the_licence_gate(monkeypatch):
    hits = [_hit(x) for x in ("cc0", "by-nc", "Pixabay License")]
    monkeypatch.setattr(type(get_source("openverse")), "search", lambda self, q, **kw: list(hits))
    search = lambda **kw: [r.license for r in illustration.search("x", source="openverse", cache=False, **kw)]
    assert search() == ["cc0", "by-nc", "Pixabay License"]
    assert search(license_refuse="no-standalone-resale") == ["cc0", "by-nc"]
    assert search(license_allow=True, license_refuse=["no-standalone-resale"]) == ["cc0"]
    hits.clear()

    def never(self, q, **kw):
        raise AssertionError("fetched before the codes were checked")

    monkeypatch.setattr(type(get_source("openverse")), "search", never)
    for misspelt in ("", "no-resale", ["no-resale"]):
        with pytest.raises(ValueError, match="unknown licence condition"):
            search(license_refuse=misspelt)


def test_a_stored_selection_from_before_still_loads_and_says_not_known():
    old = {"provider": "p", "id": "1", "url": "u", "license": "by"}
    assert _CandidateRef.model_validate(old).license_conditions is None
    assert json.loads(_CandidateRef.model_validate(old).model_dump_json())["license_conditions"] is None
