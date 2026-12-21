"""Moment retrieval (#86): shot scores, rank fusion, the span chosen around the best shot."""

from __future__ import annotations

import pytest

pytest.importorskip("ir")

from illustration.moments import (  # noqa: E402
    best_moment,
    find_moment,
    frame_shot_scores,
    rank_shots,
    transcript_shot_scores,
    with_moment,
    word_overlap,
)
from illustration.schema import TimeSpan, VideoResult  # noqa: E402


def _shots(*edges: float) -> list[TimeSpan]:
    return [TimeSpan(start=a, end=b) for a, b in zip(edges, edges[1:])]


SHOTS = _shots(0, 4, 10, 12, 20)


def _b(span):
    return (span.start, span.end)


def test_frame_scores_are_max_pooled_per_shot_and_the_boundary_belongs_to_the_next_shot():
    scores = frame_shot_scores(SHOTS, [(1, .2), (3, .6), (4, .9), (20, .3), (50, 1.0)])
    assert scores == [0.6, 0.9, None, 0.3]  # t=4 is the 2nd shot's, t=20 the last shot's end, t=50 nowhere


def test_transcript_scores_take_the_best_overlapping_segment():
    segments = [(0, 5, "a red kite"), (3, 11, "the kite flies"), (12, 14, "unrelated")]
    scores = transcript_shot_scores(SHOTS, segments, "red kite")
    assert scores == [1.0, 1.0, 0.5, 0.0]  # shot [10,12) hears "the kite flies" (until 11): 1 of 2 words
    assert transcript_shot_scores(SHOTS, [], "q") == [None] * 4
    assert word_overlap("red kite", "RED, kite!") == 1.0


def test_a_text_scorer_can_be_injected():
    scores = transcript_shot_scores(SHOTS, [(0, 4, "x")], "q", text_scorer=lambda q, t: 7.0)
    assert scores[0] == 7.0


def test_ranking_fuses_by_rank_not_by_score_and_leaves_out_what_a_signal_did_not_score():
    frames = [0.1, 0.9, None, 0.2]
    # transcript scores are on another scale and disagree: shot 0 first
    transcript = [100.0, 1.0, None, None]
    ranked = rank_shots(SHOTS, {"frames": frames, "transcript": transcript})
    assert [_b(r.span) for r in ranked][:2] in ([(0, 4), (4, 10)], [(4, 10), (0, 4)])
    assert ranked[0].signals.keys() == {"frames", "transcript"}
    assert ranked[-1].span == SHOTS[2] and ranked[-1].score == 0.0  # no signal scored it: last


def test_one_signal_ranks_by_itself_and_a_weight_moves_the_fusion():
    ranked = rank_shots(SHOTS, {"frames": [0.1, 0.9, None, 0.5]})
    assert [_b(r.span) for r in ranked] == [(4, 10), (12, 20), (0, 4), (10, 12)]
    both = {"frames": [0.9, 0.1, None, None], "transcript": [0.1, 0.9, None, None]}
    assert _b(rank_shots(SHOTS, both, weights={"frames": 5.0})[0].span) == (0, 4)
    assert _b(rank_shots(SHOTS, both, weights={"transcript": 5.0})[0].span) == (4, 10)


def test_a_signal_of_the_wrong_length_is_refused():
    with pytest.raises(ValueError, match="3 scores for 4 shots"):
        rank_shots(SHOTS, {"frames": [1, 2, 3]})


def test_a_long_shot_is_cut_to_the_beat_around_the_best_frame():
    ranked = rank_shots(SHOTS, {"frames": [0.1, 0.9, None, 0.2]})
    m = best_moment(SHOTS, ranked, target_s=2.0, anchor_t=9.5)
    assert _b(m) == (8.0, 10.0)  # centred on 9.5 would stick out of the shot: pushed in
    m = best_moment(SHOTS, ranked, target_s=2.0, anchor_t=6.0)
    assert _b(m) == (5.0, 7.0)
    assert _b(best_moment(SHOTS, ranked, target_s=2.0)) == (6.0, 8.0)  # no anchor: the shot's middle


def test_a_short_best_shot_grows_through_its_better_ranked_neighbour_and_is_trimmed():
    ranked = rank_shots(SHOTS, {"frames": [0.3, 0.1, 0.9, 0.5]})  # best shot is [10,12), neighbours [4,10) < [12,20)
    m = best_moment(SHOTS, ranked, target_s=6.0)
    assert _b(m) == (10.0, 16.0)  # it took the better-ranked right neighbour, trimmed away from the best shot


def test_footage_shorter_than_the_beat_is_returned_whole_and_bad_input_is_refused():
    ranked = rank_shots(SHOTS, {"frames": [1, 0, 0, 0]})
    assert _b(best_moment(SHOTS, ranked, target_s=100.0)) == (0, 20)
    with pytest.raises(ValueError, match="positive"):
        best_moment(SHOTS, ranked, target_s=0)
    with pytest.raises(ValueError, match="no shots"):
        best_moment([], [], target_s=3)
    with pytest.raises(ValueError, match="frame_scores or segments"):
        find_moment(SHOTS, "q", target_s=3)


def test_find_moment_uses_the_best_frame_inside_the_best_shot():
    m = find_moment(SHOTS, "red kite", target_s=2.0, frame_scores=[(1, .1), (5, .4), (8, .9), (11, .2)])
    assert _b(m) == (7.0, 9.0)


def test_with_moment_sets_the_span_on_a_copy():
    video = VideoResult(id="1", provider="x", url="https://example.org/v.webm")
    out = with_moment(video, TimeSpan(start=1, end=2))
    assert out.moment == TimeSpan(start=1, end=2) and video.moment is None
