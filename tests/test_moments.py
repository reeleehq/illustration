"""Moment retrieval (#86): shot scores, rank fusion, the span chosen around the best shot."""

from __future__ import annotations

import pytest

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
    assert scores == [1.0, 1.0, 0.5, None]  # a segment with no query word is no evidence; [10,12) hears "the kite flies" (until 11): 1 of 2 words
    assert transcript_shot_scores(SHOTS, [], "q") == [None] * 4
    assert word_overlap("red kite", "RED, kite!") == 1.0


def test_a_text_scorer_can_be_injected():
    scores = transcript_shot_scores(SHOTS, [(0, 4, "x")], "q", text_scorer=lambda q, t: 7.0)
    assert scores[0] == 7.0


def test_ranking_fuses_by_rank_not_by_score_and_leaves_out_what_a_signal_did_not_score():
    frames = [0.1, 0.9, None, 0.2]
    # transcript scores are on another scale (100 vs 1) and disagree on who is first: only ranks count
    transcript = [100.0, 1.0, None, None]
    ranked = rank_shots(SHOTS, {"frames": frames, "transcript": transcript})
    # shot 1: 1st by frames + 2nd by transcript; 0: 3rd + 1st; 3: 2nd by frames only; 2: unscored
    assert [r.index for r in ranked] == [1, 0, 3, 2]
    assert [r.score for r in ranked] == pytest.approx([1 / 61 + 1 / 62, 1 / 63 + 1 / 61, 1 / 62, 0.0])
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


def test_a_shot_two_signals_agree_on_beats_the_first_of_each():
    """The point of fusing: consensus (2nd in both) outranks 1st in one only."""
    shots = _shots(0, 1, 2, 3, 4, 5)  # A B C D E
    frames = [0.9, 0.8, 0.1, 0.5, 0.4]  # A 1st, B 2nd, C last
    transcript = [0.1, 0.8, 0.9, 0.5, 0.4]  # C 1st, B 2nd, A last
    ranked = rank_shots(shots, {"frames": frames, "transcript": transcript})
    assert ranked[0].index == 1  # B: 2nd and 2nd, ahead of A and C (1st in one, last in the other)
    assert ranked[0].score == pytest.approx(2 / 62)
    assert sorted(r.index for r in ranked) == [0, 1, 2, 3, 4]


def test_the_score_is_ordinal_with_one_signal_too_and_nan_and_unknown_weights_are_handled():
    ranked = rank_shots(SHOTS, {"frames": [0.1, 0.9, None, 0.5]})
    assert [r.score for r in ranked[:3]] == pytest.approx([1 / 61, 1 / 62, 1 / 63])
    assert ranked[0].signals == {"frames": 0.9}  # the raw score stays in `signals`
    nan = rank_shots(SHOTS, {"frames": [0.1, float("nan"), None, 0.5]})
    assert nan[0].index == 3 and 1 not in [r.index for r in nan[:2]]  # a NaN counts as unscored
    assert frame_shot_scores(SHOTS, [(1, float("nan")), (2, 0.4)]) == [0.4, None, None, None]
    with pytest.raises(ValueError, match="no signal"):
        rank_shots(SHOTS, {"frames": [1, 2, 3, 4]}, weights={"frame": 5.0})


def test_find_moment_fuses_frames_and_transcript():
    m = find_moment(
        _shots(0, 4, 10, 12, 20), "red kite", target_s=2.0,
        frame_scores=[(1, .9), (6, .1), (8, .2)], segments=[(4, 10, "red kite")],
    )
    assert 4 <= m.start and m.end <= 10  # both signals like [4, 10): the frames alone said [0, 4)


def test_the_cut_keeps_the_best_shot_whole_when_the_beat_is_long_enough_for_it():
    shots = _shots(4, 10, 12)  # best [10,12) grows through its left neighbour
    ranked = rank_shots(shots, {"frames": [0.2, 0.9]})
    assert _b(best_moment(shots, ranked, target_s=3.0, anchor_t=10.0)) == (9.0, 12.0)
    assert _b(best_moment(shots, ranked, target_s=3.0, anchor_t=11.9)) == (9.0, 12.0)


def test_shots_out_of_order_or_with_a_gap_are_refused():
    ranked = rank_shots(_shots(0, 2, 4), {"frames": [1, 2]})
    gappy = [TimeSpan(start=0, end=2), TimeSpan(start=50, end=52)]
    with pytest.raises(ValueError, match="time order and touch"):
        best_moment(gappy, ranked, target_s=5.0)
    with pytest.raises(ValueError, match="time order and touch"):
        find_moment(list(reversed(_shots(0, 2, 4))), "q", target_s=1, frame_scores=[(1, .5)])
    with pytest.raises(ValueError, match="not in shots"):
        best_moment(_shots(0, 2), rank_shots(_shots(0, 2, 4, 6), {"frames": [0, 0, 1]}), target_s=1)


def test_a_point_word_time_scores_the_shot_that_holds_it():
    scores = transcript_shot_scores(SHOTS, [(5.0, 5.0, "red kite")], "red kite")
    assert scores == [None, 1.0, None, None]


def test_equal_scores_share_a_rank_so_time_does_not_break_the_tie_for_a_signal():
    """Speech with no query word is not evidence; equal frame scores are one rank, not a time order."""
    shots = _shots(0, 2, 4, 6, 8, 10, 12)
    segs = [(0, 12, "the weather today")]
    assert transcript_shot_scores(shots, segs, "red kite") == [None] * 6
    frames = [(1, .8), (11, .9)]
    m = find_moment(shots, "red kite", target_s=2.0, frame_scores=frames, segments=segs)
    assert _b(m) == (10.0, 12.0)
    ranked = rank_shots(shots, {"frames": [0.5, 0.5, 0.5, None, None, None]})
    assert [r.score for r in ranked[:3]] == pytest.approx([1 / 61] * 3)  # a three-way tie for first
    assert [r.index for r in ranked[:3]] == [0, 1, 2]  # ... broken by the earlier shot, openly


def test_no_evidence_is_refused_not_answered_with_the_first_shot():
    with pytest.raises(ValueError, match="no signal scored"):
        find_moment(_shots(0, 2, 4), "q", target_s=1.0, frame_scores=[(50, 0.9)])


def test_weights_must_be_finite_and_above_zero_and_shots_must_have_a_length():
    for bad in (-1.0, 0.0, float("nan")):
        with pytest.raises(ValueError, match="finite and above 0"):
            rank_shots(SHOTS, {"frames": [1, 2, 3, 4]}, weights={"frames": bad})
    with pytest.raises(ValueError, match="must have a length"):
        best_moment([TimeSpan(start=1, end=1)], rank_shots(_shots(0, 1), {"frames": [1]}), target_s=1.0)
    ranked = rank_shots(_shots(0, 2, 4), {"frames": [1, 2]})
    with pytest.raises(ValueError, match="twice"):
        best_moment(_shots(0, 2, 4), [ranked[0], ranked[0]], target_s=1.0)


def test_a_scorer_below_zero_can_count_and_a_backwards_segment_is_refused():
    logp = lambda q, t: -1.0 if "kite" in t else -9.0  # noqa: E731
    assert transcript_shot_scores(SHOTS, [(0, 4, "kite")], "q", text_scorer=logp) == [None] * 4
    assert transcript_shot_scores(SHOTS, [(0, 4, "kite")], "q", text_scorer=logp, min_text_score=None)[0] == -1.0
    with pytest.raises(ValueError, match="end before it starts"):
        transcript_shot_scores(SHOTS, [(5, 3, "x")], "q")


def test_weights_for_a_signal_that_was_not_given_are_ignored_but_a_typo_is_not():
    w = {"frames": 2.0, "transcript": 1.0}
    m = find_moment(SHOTS, "q", target_s=2.0, frame_scores=[(6, .9)], weights=w)  # no speech for this video
    assert _b(m) == (5.0, 7.0)
    with pytest.raises(ValueError, match="no signal"):
        find_moment(SHOTS, "q", target_s=2.0, frame_scores=[(6, .9)], weights={"frame": 2.0})


def test_equal_totals_stay_equal_whatever_the_order_of_the_terms():
    shots = _shots(0, 1, 2, 3)
    signals = {"a": [3, 1, 2], "b": [2, 3, 1], "c": [1, 2, 3]}  # each shot: ranks 1, 2, 3 in some order
    ranked = rank_shots(shots, signals, rrf_k=2)
    assert [r.index for r in ranked] == [0, 1, 2]
    assert len({r.score for r in ranked}) == 1
