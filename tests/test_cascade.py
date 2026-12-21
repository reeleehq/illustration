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
    paid, seen = _recording("paid", {})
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


def test_keyframes_are_max_pooled_and_a_result_with_no_frames_drops():
    frames = {"0": [0.1, 0.9, 0.3], "1": [0.4], "2": []}
    stage = keyframe_stage(lambda r: [r] * len(frames[r.id]), lambda q, fr: [frames[f.id][i] for i, f in enumerate(fr)])
    out = run_cascade("q", [_clip(0), _clip(1), _clip(2)], [stage])
    assert [(c.item.id, c.scores["keyframes"]) for c in out.ranked] == [("0", 0.9), ("1", 0.4)]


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
