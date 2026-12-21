"""Moment retrieval in long footage: which span of a video answers a narration beat (#86, part of #37).

A reel of an hour is not a clip. Once it is cut into shots
(:func:`illustration.shots.detect_shots`), a beat of narration (a query and a
duration) is answered in three steps, each a small function with a seam:

1. **Score each shot** by what is known of it, from several signals that never share a scale:
   :func:`frame_shot_scores` max-pools the frame scores (the SigLIP scores of
   :mod:`illustration.frames`) that fall inside a shot, "any part matches", and
   :func:`transcript_shot_scores` scores the words said in it against the query
   (``text_scorer=`` swaps the plain word-overlap for anything better).
2. **Fuse the rankings** (:func:`rank_shots`): rank-based reciprocal rank fusion through
   ``ir.fuse_hits``, as the package does across providers, so a frame score and a
   transcript score are never added. A signal that is absent is left out; with one signal the
   ranking is that signal's.
3. **Choose the span** (:func:`best_moment`): around the best shot, as long as the beat, no
   more than the footage, on a shot boundary when it can be: a shot longer than the beat is
   cut around the best frame, a shorter one takes its better neighbour until it is long enough.

:func:`find_moment` is the three in one call; :func:`with_moment` puts the result on a
:class:`~illustration.schema.VideoResult` (``moment``).

>>> from illustration.schema import TimeSpan
>>> shots = [TimeSpan(start=0, end=4), TimeSpan(start=4, end=10), TimeSpan(start=10, end=12)]
>>> m = find_moment(shots, "red kite", frame_scores=[(1, .1), (6, .9), (11, .2)], target_s=3)
>>> (m.start, m.end)
(4.5, 7.5)
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from illustration.schema import TimeSpan, VideoResult

__all__ = [
    "DFLT_RRF_K",
    "ScoredShot",
    "Segment",
    "best_moment",
    "find_moment",
    "frame_shot_scores",
    "rank_shots",
    "transcript_shot_scores",
    "with_moment",
    "word_overlap",
]

#: The reciprocal-rank-fusion constant (``ir.fuse_hits``'s own default).
DFLT_RRF_K: int = 60

Segment = tuple[float, float, str]  # (start, end, words said), e.g. from an ASR transcript
FrameScore = tuple[float, float]  # (seconds, score)


@dataclass(frozen=True)
class ScoredShot:
    """A shot and what the signals said of it; ``score`` is the fused (ordinal) score."""

    span: TimeSpan
    score: float
    signals: Mapping[str, float]


_WORD = re.compile(r"\w+", re.UNICODE)


def _words(text: str) -> set[str]:
    return {w.lower() for w in _WORD.findall(text or "")}


def word_overlap(query: str, text: str) -> float:
    """The share of the query's words that ``text`` has, 0 to 1.

    >>> word_overlap("red kite flying", "A red kite over the hill"), word_overlap("", "x")
    (0.6666666666666666, 0.0)
    """
    wanted = _words(query)
    return len(wanted & _words(text)) / len(wanted) if wanted else 0.0


def _shot_index(shots: Sequence[TimeSpan], t: float) -> int | None:
    """The shot holding ``t`` (a boundary belongs to the shot that starts there); the last one holds its end."""
    for i, shot in enumerate(shots):
        if shot.start <= t < shot.end:
            return i
    if shots and t == shots[-1].end:
        return len(shots) - 1
    return None


def frame_shot_scores(
    shots: Sequence[TimeSpan], frame_scores: Sequence[FrameScore]
) -> list[float | None]:
    """Per shot, the best score of the frames inside it (max-pool), ``None`` where it has no frame."""
    best: list[float | None] = [None] * len(shots)
    for t, score in frame_scores:
        i = _shot_index(shots, t)
        if i is not None and (best[i] is None or score > best[i]):
            best[i] = float(score)
    return best


def transcript_shot_scores(
    shots: Sequence[TimeSpan],
    segments: Sequence[Segment],
    query: str,
    *,
    text_scorer: Callable[[str, str], float] = word_overlap,
) -> list[float | None]:
    """Per shot, the best ``text_scorer(query, words)`` over the segments that overlap it, ``None`` if none does."""
    best: list[float | None] = [None] * len(shots)
    for start, end, text in segments:
        score = text_scorer(query, text)
        for i, shot in enumerate(shots):
            if start < shot.end and end > shot.start and (best[i] is None or score > best[i]):
                best[i] = float(score)
    return best


def rank_shots(
    shots: Sequence[TimeSpan],
    signals: Mapping[str, Sequence[float | None]],
    *,
    weights: Mapping[str, float] | None = None,
    rrf_k: int = DFLT_RRF_K,
) -> list[ScoredShot]:
    """The shots, best first, fused by rank across the ``signals`` (name -> a score per shot, ``None`` = unscored).

    A shot a signal has no score for is absent from that signal's ranking, not worst in it.
    Shots no signal scored come last, in time order, with score 0.
    """
    from ir import SearchHit, fuse_hits

    for name, scores in signals.items():
        if len(scores) != len(shots):
            raise ValueError(f"signal {name!r} has {len(scores)} scores for {len(shots)} shots")
    by_source = {
        name: [
            SearchHit(artifact_id=str(i), surface_kind="shot", score=float(s), text="")
            for i, s in enumerate(scores)
            if s is not None
        ]
        for name, scores in signals.items()
    }
    fused = fuse_hits({k: v for k, v in by_source.items() if v}, rrf_k=rrf_k, weights=weights)
    order = [int(h.artifact_id) for h in fused]
    scored = {int(h.artifact_id): float(h.score) for h in fused}
    rest = [i for i in range(len(shots)) if i not in scored]
    return [
        ScoredShot(
            span=shots[i],
            score=scored.get(i, 0.0),
            signals={n: float(s[i]) for n, s in signals.items() if s[i] is not None},
        )
        for i in [*order, *rest]
    ]


def best_moment(
    shots: Sequence[TimeSpan],
    ranked: Sequence[ScoredShot],
    *,
    target_s: float,
    anchor_t: float | None = None,
) -> TimeSpan:
    """The span of about ``target_s`` seconds around the best of ``ranked``.

    A best shot longer than ``target_s`` is cut to it, centred on ``anchor_t`` (the best frame's
    time) when that is inside the shot, else on the shot's middle. A shorter one grows through its
    better-ranked neighbour, one shot at a time, until it is long enough, then is trimmed to
    ``target_s`` from the side away from the best shot. Footage shorter than ``target_s`` is
    returned whole.
    """
    if target_s <= 0:
        raise ValueError(f"target_s must be positive, got {target_s}")
    if not shots or not ranked:
        raise ValueError("no shots to choose a moment from")
    rank_of = {(r.span.start, r.span.end): k for k, r in enumerate(ranked)}
    best = next(i for i, s in enumerate(shots) if (s.start, s.end) == (ranked[0].span.start, ranked[0].span.end))
    lo = hi = best
    while shots[hi].end - shots[lo].start < target_s and (lo > 0 or hi < len(shots) - 1):
        left = rank_of.get((shots[lo - 1].start, shots[lo - 1].end), len(ranked)) if lo > 0 else None
        right = rank_of.get((shots[hi + 1].start, shots[hi + 1].end), len(ranked)) if hi < len(shots) - 1 else None
        if right is None or (left is not None and left < right):
            lo -= 1
        else:
            hi += 1
    start, end = shots[lo].start, shots[hi].end
    if end - start <= target_s:
        return TimeSpan(start=start, end=end)
    focus = anchor_t if anchor_t is not None and shots[best].start <= anchor_t <= shots[best].end else (
        (shots[best].start + shots[best].end) / 2
    )
    new_start = min(max(focus - target_s / 2, start), end - target_s)
    return TimeSpan(start=new_start, end=new_start + target_s)


def find_moment(
    shots: Sequence[TimeSpan],
    query: str,
    *,
    target_s: float,
    frame_scores: Sequence[FrameScore] | None = None,
    segments: Sequence[Segment] | None = None,
    text_scorer: Callable[[str, str], float] = word_overlap,
    weights: Mapping[str, float] | None = None,
    rrf_k: int = DFLT_RRF_K,
) -> TimeSpan:
    """The span of ``shots`` that best answers ``query`` in ``target_s`` seconds: score, fuse, choose.

    Give ``frame_scores`` (``(t, score)``), ``segments`` (``(start, end, words)``) or both.
    """
    signals: dict[str, Sequence[float | None]] = {}
    if frame_scores:
        signals["frames"] = frame_shot_scores(shots, frame_scores)
    if segments:
        signals["transcript"] = transcript_shot_scores(shots, segments, query, text_scorer=text_scorer)
    if not signals:
        raise ValueError("find_moment needs frame_scores or segments (or both)")
    ranked = rank_shots(shots, signals, weights=weights, rrf_k=rrf_k)
    anchor = None
    if frame_scores:
        inside = [(s, t) for t, s in frame_scores if ranked[0].span.start <= t <= ranked[0].span.end]
        anchor = max(inside)[1] if inside else None
    return best_moment(shots, ranked, target_s=target_s, anchor_t=anchor)


def with_moment(result: VideoResult, moment: TimeSpan) -> VideoResult:
    """``result`` with its ``moment`` set (a copy; the span that matched the query)."""
    return result.model_copy(update={"moment": moment})
