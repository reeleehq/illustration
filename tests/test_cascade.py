"""The cheap-first cascade (#85): each stage sees only what the previous kept; budget; the video stages."""

from __future__ import annotations

import pytest

from illustration.cascade import (
    DFLT_KEEP,
    Stage,
    judge_stage,
    keyframe_stage,
    metadata_stage,
    poster_stage,
    run_cascade,
)
from illustration.schema import VideoResult


def _clip(i, title=None, **kw):
    return VideoResult(id=str(i), provider="p", url=f"https://e.org/{i}.webm", title=title, **kw)


def _recording(name, scores):
    """A scorer double: records what it was asked, returns ``scores[item.id]``."""
    seen = []

    def score(query, items):
        seen.append([r.id for r in items])
        return [scores.get(r.id) for r in items]

    score.seen = seen
    return Stage(name, score, keep=None), seen


def test_each_stage_scores_only_the_survivors_of_the_one_before():
    clips = [_clip(i) for i in range(6)]
    cheap = Stage("cheap", lambda q, items: [float(r.id) for r in items], keep=3)
    paid, seen = _recording("paid", {"5": 0.2, "4": 0.9, "3": 0.5})
    out = run_cascade("q", clips, [cheap, paid])
    assert seen == [["5", "4", "3"]]  # the paid stage never saw 0, 1, 2, and saw the best first
    assert [c.item.id for c in out.ranked] == ["4", "3", "5"]  # in the last stage's order
    assert out.ranked[0].scores == {"cheap": 4.0, "paid": 0.9} and out.ranked[0].last_stage == "paid"
    assert out.counts == {"cheap": (6, 3), "paid": (3, 3)} and out.stopped_by is None


def test_a_floor_and_an_unscored_item_drop_it_and_ties_keep_the_original_order():
    clips = [_clip(i) for i in range(5)]
    stage = Stage("s", lambda q, items: [0.5, None, 0.5, float("nan"), 0.1], min_score=0.2)
    out = run_cascade("q", clips, [stage])
    assert [c.item.id for c in out.ranked] == ["0", "2"]  # 1 and 3 could not be scored, 4 is under the floor


def test_a_budget_stops_before_the_stage_it_cannot_pay_for_and_says_so():
    clips = [_clip(i) for i in range(10)]
    cheap = Stage("cheap", lambda q, items: [float(r.id) for r in items], keep=4, cost=0.0)
    paid, seen = _recording("paid", {"9": 0.5, "8": 0.4, "7": 0.3, "6": 0.2})
    paid = Stage("paid", paid.score, keep=2, cost=10.0)
    out = run_cascade("q", clips, [cheap, paid], budget=30.0)  # 4 survivors x 10 = 40 > 30
    assert seen == [] and out.stopped_by == "budget:paid" and out.spent == 0.0
    assert [c.item.id for c in out.ranked] == ["9", "8", "7", "6"] and out.ranked[0].last_stage == "cheap"
    out = run_cascade("q", clips, [cheap, paid], budget=40.0)  # exactly enough
    assert out.stopped_by is None and out.spent == 40.0


def test_empty_input_runs_nothing_and_a_wrong_length_is_refused():
    assert run_cascade("q", [], [metadata_stage()]).ranked == []
    with pytest.raises(ValueError, match="2 scores for 3 items"):
        run_cascade("q", [_clip(1), _clip(2), _clip(3)], [Stage("bad", lambda q, items: [1.0, 2.0])])


def test_the_metadata_stage_reads_title_description_and_tags():
    clips = [
        _clip(0, "a blue whale"),
        _clip(1, "festival", description="a red kite over the beach"),
        _clip(2, "x", tags=["red", "kite"]),
    ]
    out = run_cascade("red kite", clips, [metadata_stage(keep=2)])
    assert [c.item.id for c in out.ranked] == ["1", "2"]  # equal scores, original order; the whale is out
    assert DFLT_KEEP["metadata"] > DFLT_KEEP["poster"] > DFLT_KEEP["keyframes"] > DFLT_KEEP["judge"]


def test_the_poster_stage_lets_the_package_scorer_read_the_poster_as_the_image():
    seen = []

    def siglip_like(query, results):
        seen.extend(r.thumbnail_url for r in results)
        return [0.5 for _ in results]

    clips = [_clip(0, poster_url="https://e.org/p0.jpg"), _clip(1, poster_url="https://e.org/p1.jpg", thumbnail_url="https://e.org/t1.jpg")]
    run_cascade("q", clips, [poster_stage(siglip_like)])
    assert seen == ["https://e.org/p0.jpg", "https://e.org/p1.jpg"]  # the poster wins over a thumbnail


def test_keyframes_are_max_pooled_in_one_scorer_call_and_a_result_with_no_frames_drops():
    frames = {"0": [0.1, 0.9, 0.3], "1": [0.4], "2": []}
    calls = []

    def scorer(query, flat):
        calls.append(list(flat))
        return list(flat)  # a "frame" here is its own score

    stage = keyframe_stage(lambda r: frames[r.id], scorer)
    out = run_cascade("q", [_clip(0), _clip(1), _clip(2)], [stage])
    assert [(c.item.id, c.scores["keyframes"]) for c in out.ranked] == [("0", 0.9), ("1", 0.4)]
    assert calls == [[0.1, 0.9, 0.3, 0.4]]  # one call, every frame of every clip
    bad = keyframe_stage(lambda r: frames[r.id], lambda q, flat: [0.5])
    with pytest.raises(ValueError, match="1 scores for 4 frames"):
        run_cascade("q", [_clip(0), _clip(1)], [bad], on_error="raise")


def test_the_whole_cascade_spends_the_judge_on_the_few_left():
    clips = [_clip(i, "red kite" if i % 3 == 0 else "other") for i in range(30)]
    judge_seen = []

    def judge(query, items):
        judge_seen.append(len(items))
        return [1.0 / (1 + int(r.id)) for r in items]

    stages = [metadata_stage(keep=10, min_score=0.0), judge_stage(judge, keep=3)]
    out = run_cascade("red kite", clips, stages, budget=300.0)
    assert judge_seen == [10]  # the ten that mention a kite, not the thirty
    assert [c.item.id for c in out.ranked] == ["0", "3", "6"] and out.spent == 200.0  # 10 x the judge's 20
    out = run_cascade("red kite", clips, stages, budget=100.0)  # the judge would cost 200
    assert judge_seen == [10] and out.stopped_by == "budget:judge" and len(out.ranked) == 10


def test_a_clip_with_no_poster_is_not_shown_to_the_scorer_and_siglip_s_unscorable_value_drops():
    seen = []

    def scorer(query, results):
        seen.extend(r.thumbnail_url for r in results)
        return [-1.0 if r.thumbnail_url.endswith("broken.jpg") else 0.7 for r in results]

    clips = [_clip(0), _clip(1, poster_url="https://e.org/broken.jpg"), _clip(2, thumbnail_url="https://e.org/t2.jpg")]
    out = run_cascade("q", clips, [poster_stage(scorer)])
    assert seen == ["https://e.org/broken.jpg", "https://e.org/t2.jpg"]  # clip 0 has no image: never shown
    assert [c.item.id for c in out.ranked] == ["2"]  # a thumbnail is the fallback; broken and imageless drop


def test_nan_drops_without_a_floor_and_a_score_on_the_floor_does_not_pass():
    clips = [_clip(i) for i in range(4)]
    out = run_cascade("q", clips, [Stage("s", lambda q, items: [float("nan"), 0.2, 0.3, 0.2])])
    assert [c.item.id for c in out.ranked] == ["2", "1", "3"]
    out = run_cascade("q", clips, [Stage("s", lambda q, items: [0.5, 0.2, 0.3, 0.2], min_score=0.2)])
    assert [c.item.id for c in out.ranked] == ["0", "2"]  # "at or below the floor" drops


def test_a_failing_stage_ends_the_run_with_what_was_scored_unless_asked_to_raise():
    clips = [_clip(i) for i in range(5)]

    def judge(query, items):
        raise RuntimeError("quota")

    stages = [Stage("cheap", lambda q, items: [float(r.id) for r in items], keep=3), Stage("judge", judge, cost=20.0)]
    with pytest.warns(UserWarning, match="quota"):
        out = run_cascade("q", clips, stages)
    assert out.stopped_by == "error:judge" and out.error == "RuntimeError: quota" and out.spent == 0.0
    assert [c.item.id for c in out.ranked] == ["4", "3", "2"] and out.ran == ("cheap",)
    with pytest.raises(RuntimeError, match="quota"):
        run_cascade("q", clips, stages, on_error="raise")


def test_a_stage_that_keeps_nothing_ends_the_run_and_says_so_and_bad_stages_are_refused():
    clips = [_clip(0), _clip(1)]
    never = Stage("never", lambda q, items: [0.0, 0.0], min_score=0.5)
    later, seen = _recording("later", {})
    out = run_cascade("q", clips, [never, later])
    assert out.ranked == [] and out.stopped_by == "empty:never" and seen == [] and out.ran == ("never",)
    assert out.counts == {"never": (2, 0)}  # nothing for a stage that did not run
    with pytest.raises(ValueError, match="whole number"):
        Stage("a", lambda q, i: [], keep=-1)
    with pytest.raises(ValueError, match="cost must be 0 or more"):
        Stage("a", lambda q, i: [], cost=-1.0)
    with pytest.raises(ValueError, match="unique"):
        run_cascade("q", clips, [Stage("a", lambda q, i: [1, 1]), Stage("a", lambda q, i: [1, 1])])


def test_float_rounding_does_not_trip_the_budget_and_ties_keep_the_previous_stage_s_order():
    clips = [_clip(i) for i in range(3)]
    out = run_cascade("q", clips, [Stage("a", lambda q, items: [1, 1, 1], cost=0.1)], budget=0.3)
    assert out.stopped_by is None  # 0.1 x 3 is 0.30000000000000004
    first = Stage("first", lambda q, items: [0.1, 0.9, 0.5], keep=3)
    tie = Stage("tie", lambda q, items: [7.0 for _ in items])
    out = run_cascade("q", clips, [first, tie])
    assert [c.item.id for c in out.ranked] == ["1", "2", "0"]  # all tie: the first stage's order stands


def test_programmer_errors_are_never_swallowed_but_an_outage_is_stopped_with_a_warning():
    clips = [_clip(i) for i in range(3)]
    wrong_signature = Stage("bad", lambda q: [1.0, 1.0, 1.0])  # TypeError when called
    with pytest.raises(TypeError):
        run_cascade("q", clips, [wrong_signature])

    def outage(query, items):
        raise ConnectionError("down")

    with pytest.warns(UserWarning, match="stopping with its survivors"):
        out = run_cascade("q", clips, [Stage("net", outage)])
    assert out.stopped_by == "error:net" and out.ranked == [c for c in out.ranked] and out.error.startswith("ConnectionError")


def test_the_poster_stage_refuses_a_scorer_that_returns_too_few_scores():
    clips = [_clip(i, poster_url=f"https://e.org/{i}.jpg") for i in range(3)]
    with pytest.raises(ValueError, match="1 scores for 3 posters"):
        run_cascade("q", clips, [poster_stage(lambda q, r: [0.5])])


def test_one_clip_whose_frames_fail_costs_that_clip_only():
    def frames_of(r):
        if r.id == "1":
            raise OSError("no such rendition")
        return [0.2 * (int(r.id) + 1)]

    stage = keyframe_stage(frames_of, lambda q, flat: list(flat))
    out = run_cascade("q", [_clip(0), _clip(1), _clip(2)], [stage])
    assert [c.item.id for c in out.ranked] == ["2", "0"]


def test_keep_budget_and_floor_are_validated_and_empty_input_says_so():
    for bad in (2.0, True, float("nan"), -1):
        with pytest.raises(ValueError, match="whole number"):
            Stage("a", lambda q, i: [], keep=bad)
    with pytest.raises(ValueError, match="NaN"):
        Stage("a", lambda q, i: [], min_score=float("nan"))
    for bad in (-1.0, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="budget must be"):
            run_cascade("q", [_clip(0)], [metadata_stage()], budget=bad)
    out = run_cascade("q", [], [metadata_stage()])
    assert out.ranked == [] and out.stopped_by == "empty:input"
