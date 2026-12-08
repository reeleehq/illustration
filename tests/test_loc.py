"""``loc_video``: normalising a (trimmed) real National Screening Room response, offline."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import illustration
from illustration.providers.loc import LocVideoSource
from illustration.registry import default_sources

_RESPONSE = json.loads((Path(__file__).parent / "data" / "loc_search.json").read_text("utf-8"))


class _Session:
    def __init__(self, payload):
        self.payload, self.calls = payload, []

    def get(self, url, *, params, headers, timeout):
        self.calls.append((url, params))
        payload = self.payload

        class _Response:
            status_code = 200
            ok = True

            def json(self):
                return payload

        return _Response()


def _search(payload=_RESPONSE, **kwargs):
    session = _Session(payload)
    return LocVideoSource(session=session).search("train", n=3, **kwargs), session


def test_a_hit_carries_its_file_length_and_page_from_one_call():
    results, session = _search()
    first = results[0]
    assert first.url.startswith("https://tile.loc.gov/") and first.url.endswith(".mp4")
    assert first.duration_s and first.width and first.height
    assert first.poster_url.startswith("https://tile.loc.gov/")
    assert first.source_page_url.startswith("https://www.loc.gov/item/")
    assert first.renditions[0].url == first.url
    assert "Library of Congress" in first.attribution
    ((url, params),) = session.calls
    assert url == LocVideoSource.endpoint and params["fo"] == "json" and params["q"] == "train"


def test_no_licence_is_claimed_so_the_gate_drops_every_hit():
    results, _ = _search()
    assert all(r.license is None and not r.cacheable for r in results)
    from illustration.schema import license_allowlist

    assert license_allowlist(results) == []


def test_restricted_off_host_and_video_less_items_are_skipped():
    payload = copy.deepcopy(_RESPONSE)
    good = payload["results"][1]
    restricted = {**copy.deepcopy(good), "id": "r", "access_restricted": True}
    off_host = {**copy.deepcopy(good), "id": "o"}
    off_host["resources"][0]["video"] = "https://example.com/x.mp4"
    bare = {**copy.deepcopy(good), "id": "b", "resources": []}
    payload["results"] = [restricted, off_host, bare, good]
    results, _ = _search(payload)  # the stand-in answers every page alike
    assert {r.source_page_url for r in results} == {good["id"].replace("http:", "https:")}


def test_it_is_registered_but_not_a_default_source():
    assert "loc_video" in illustration.sources
    assert "loc_video" not in default_sources("video")


def test_paging_stops_at_the_last_page_and_never_spends_the_allowance():
    empty = {"results": [{"id": "x", "resources": []}] * 25}
    for pagination, calls in (
        ({"current": 1, "next": None}, 1),
        ({"current": 4, "next": "more"}, 1),
    ):
        results, session = _search({**empty, "pagination": pagination})
        assert results == [] and len(session.calls) == calls
    _, session = _search()
    assert session.calls[0][1]["sp"] == 1 and session.calls[0][1]["c"] == 25


def test_odd_fields_do_not_lose_a_playable_film_or_pass_a_strange_page():
    payload = copy.deepcopy(_RESPONSE)
    film = payload["results"][0]
    film["resources"][0]["duration"] = "00:01:07"
    film["resources"][0]["video"] = film["resources"][0]["video"].replace("https:", "http:")
    payload["results"] = [{**copy.deepcopy(film), "id": "javascript:alert(1)"}, film]
    results, _ = _search(payload)
    assert results and all(r.source_page_url.startswith("https://www.loc.gov/") for r in results)
    assert results[0].duration_s is None and results[0].url.startswith("https://tile")
