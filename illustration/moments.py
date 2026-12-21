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

**Which error costs more.** A span a little *too short* loses the end of the answer; one *too
long* spends the beat's time on other footage. The beat's length is the editor's ask, so the span
is as long as the beat (never longer) and contains the best shot, or the best part of it, whenever
the beat is at least as long as that shot; footage shorter than the beat is returned whole, shorter
than asked, rather than padded with nothing.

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

    index: int  # the shot's place in the list that was ranked
    span: TimeSpan
    score: float  # the fused score: ordinal (a sum of reciprocal ranks), never a raw signal score
    signals: Mapping[str, float]  # the raw score each signal gave it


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


def _finite(score: float) -> bool:
    return score == score and score not in (float("inf"), float("-inf"))


def frame_shot_scores(
    shots: Sequence[TimeSpan], frame_scores: Sequence[FrameScore]
) -> list[float | None]:
    """Per shot, the best score of the frames inside it (max-pool), ``None`` where it has no frame."""
    best: list[float | None] = [None] * len(shots)
    for t, score in frame_scores:
        i = _shot_index(shots, t)
        if i is not None and _finite(score) and (best[i] is None or score > best[i]):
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
        if not _finite(score):
            continue
        if end <= start:  # a point (one word's time): the shot that holds it
            hit = _shot_index(shots, start)
            touched = [] if hit is None else [hit]
        else:
            touched = [i for i, shot in enumerate(shots) if start < shot.end and end > shot.start]
        for i in touched:
            if best[i] is None or score > best[i]:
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

    Each shot's ``score`` is the sum over the signals that ranked it of ``weight / (rrf_k + rank)``
    (ranks from 1), also with a single signal, so the score is always ordinal. A shot a signal has no
    score for is absent from that signal's ranking, not worst in it; a non-finite score counts as
    none. Shots no signal scored come last, in time order, with score 0. ``weights`` may name only
    the given signals.
    """
    from ir import SearchHit, fuse_hits

    for name, scores in signals.items():
        if len(scores) != len(shots):
            raise ValueError(f"signal {name!r} has {len(scores)} scores for {len(shots)} shots")
    unknown = set(weights or ()) - set(signals)
    if unknown:
        raise ValueError(f"weights name no signal: {sorted(unknown)}; the signals are {sorted(signals)}")
    by_source = {
        name: [
            SearchHit(artifact_id=str(i), surface_kind="shot", score=float(s), text="")
            for i, s in enumerate(scores)
            if s is not None and _finite(s)
        ]
        for name, scores in signals.items()
    }
    by_source = {k: v for k, v in by_source.items() if v}
    # identity: the same shot from two signals is one artifact, so its reciprocal ranks add
    fused = fuse_hits(by_source, rrf_k=rrf_k, weights=weights, identity=lambda hit: hit.artifact_id)
    order = [int(h.artifact_id) for h in fused]
    if len(by_source) == 1:  # fuse_hits passes a lone source through with its raw scores: make them ordinal too
        (only,) = by_source
        weight = (weights or {}).get(only, 1.0)
        scored = {i: weight / (rrf_k + rank) for rank, i in enumerate(order, start=1)}
    else:
        scored = {int(h.artifact_id): float(h.score) for h in fused}
    rest = [i for i in range(len(shots)) if i not in scored]
    return [
        ScoredShot(
            index=i,
            span=shots[i],
            score=scored.get(i, 0.0),
            signals={n: float(sc[i]) for n, sc in signals.items() if sc[i] is not None and _finite(sc[i])},
        )
        for i in [*order, *rest]
    ]


def _check_shots(shots: Sequence[TimeSpan]) -> None:
    for a, b in zip(shots, shots[1:]):
        if abs(b.start - a.end) > 1e-6:
            raise ValueError(
                f"shots must be in time order and touch, as detect_shots gives them; "
                f"[{a.start}, {a.end}] is followed by [{b.start}, {b.end}]"
            )


def best_moment(
    shots: Sequence[TimeSpan],
    ranked: Sequence[ScoredShot],
    *,
    target_s: float,
    anchor_t: float | None = None,
) -> TimeSpan:
    """The span of about ``target_s`` seconds around the best of ``ranked`` (see the module docstring).

    A best shot longer than ``target_s`` is cut to it, centred on ``anchor_t`` (the best frame's
    time) when that is inside the shot, else on the shot's middle, and kept inside the shot. A shorter
    one grows through its better-ranked neighbour, one shot at a time, until it is long enough; the
    span is then cut to ``target_s`` and always keeps the best shot whole. Footage shorter than
    ``target_s`` is returned whole. ``shots`` must be in time order and touch.
    """
    if target_s <= 0:
        raise ValueError(f"target_s must be positive, got {target_s}")
    if not shots or not ranked:
        raise ValueError("no shots to choose a moment from")
    _check_shots(shots)
    if not all(0 <= r.index < len(shots) for r in ranked):
        raise ValueError("ranked holds a shot that is not in shots")
    rank_of = {r.index: k for k, r in enumerate(ranked)}
    best = ranked[0].index
    lo = hi = best
    while shots[hi].end - shots[lo].start < target_s and (lo > 0 or hi < len(shots) - 1):
        left = rank_of.get(lo - 1, len(ranked)) if lo > 0 else None
        right = rank_of.get(hi + 1, len(ranked)) if hi < len(shots) - 1 else None
        if right is None or (left is not None and left < right):
            lo -= 1
        else:
            hi += 1
    start, end = shots[lo].start, shots[hi].end
    if end - start <= target_s:
        return TimeSpan(start=start, end=end)
    shot = shots[best]
    focus = anchor_t if anchor_t is not None and shot.start <= anchor_t <= shot.end else (shot.start + shot.end) / 2
    if target_s >= shot.end - shot.start:  # the window must hold the whole best shot
        low, high = max(start, shot.end - target_s), min(shot.start, end - target_s)
    else:  # the window sits inside the best shot
        low, high = shot.start, shot.end - target_s
    new_start = min(max(focus - target_s / 2, low), high)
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
    _check_shots(shots)
    signals: dict[str, Sequence[float | None]] = {}
    if frame_scores:
        signals["frames"] = frame_shot_scores(shots, frame_scores)
    if segments:
        signals["transcript"] = transcript_shot_scores(shots, segments, query, text_scorer=text_scorer)
    if not signals:
        raise ValueError("find_moment needs frame_scores or segments (or both)")
    ranked = rank_shots(shots, signals, weights=weights, rrf_k=rrf_k)
    anchor = None
    if frame_scores:  # the best frame of the best shot, by the same boundary rule as the scoring
        inside = [(s, t) for t, s in frame_scores if _finite(s) and _shot_index(shots, t) == ranked[0].index]
        anchor = max(inside)[1] if inside else None
    return best_moment(shots, ranked, target_s=target_s, anchor_t=anchor)


def with_moment(result: VideoResult, moment: TimeSpan) -> VideoResult:
    """``result`` with its ``moment`` set (a copy; the span that matched the query)."""
    return result.model_copy(update={"moment": moment})
