"""Moment retrieval in long footage: which span of a video answers a narration beat (#86, part of #37).

A reel of an hour is not a clip. Once it is cut into shots
(:func:`illustration.shots.detect_shots`), a beat of narration (a query and a
duration) is answered in three steps, each a small function with a seam:

1. **Score each shot** by what is known of it, from several signals that never share a scale:
   :func:`frame_shot_scores` max-pools the frame scores (the SigLIP scores of
   :mod:`illustration.frames`) that fall inside a shot, "any part matches", and
   :func:`transcript_shot_scores` scores the words said in it against the query
   (``text_scorer=`` swaps the plain word-overlap for anything better).
2. **Fuse the rankings** (:func:`rank_shots`): rank-based reciprocal rank fusion, as the package
   does across providers, so a frame score and a transcript score are never added. Equal scores
   share a rank (``ir.fuse_hits`` numbers them in list order, which here would let time decide a
   tie), and ties across signals go to the earlier shot. A signal that is absent is left out; with
   one signal the ranking is that signal's.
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

import math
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

Segment = tuple[
    float, float, str
]  # (start, end, words said), e.g. from an ASR transcript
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
    min_text_score: float | None = 0.0,
) -> list[float | None]:
    """Per shot, the best ``text_scorer(query, words)`` over the segments that overlap it.

    ``None`` where no segment overlaps the shot or none scores above ``min_text_score``: speech that
    shares no word with the query is no evidence, and zeros must not rank the shots among themselves.
    A scorer whose scale goes below 0 (a log-probability) sets ``min_text_score`` lower, or ``None``
    to let every finite score count.
    """
    best: list[float | None] = [None] * len(shots)
    for start, end, text in segments:
        if end < start:
            raise ValueError(f"a segment cannot end before it starts: [{start}, {end}]")
        score = text_scorer(query, text)
        if not _finite(score) or (
            min_text_score is not None and score <= min_text_score
        ):
            continue
        if end == start:  # a point (one word's time): the shot that holds it
            hit = _shot_index(shots, start)
            touched = [] if hit is None else [hit]
        else:
            touched = [
                i
                for i, shot in enumerate(shots)
                if start < shot.end and end > shot.start
            ]
        for i in touched:
            if best[i] is None or score > best[i]:
                best[i] = float(score)
    return best


def _ranks(scores: Sequence[float | None]) -> dict[int, int]:
    """Shot index -> rank (from 1, best first) over the finite scores; equal scores share the best rank."""
    scored = sorted(
        ((i, float(v)) for i, v in enumerate(scores) if v is not None and _finite(v)),
        key=lambda iv: -iv[1],
    )
    ranks: dict[int, int] = {}
    for position, (i, v) in enumerate(scored, start=1):
        ranks[i] = (
            ranks[scored[position - 2][0]]
            if position > 1 and scored[position - 2][1] == v
            else position
        )
    return ranks


def rank_shots(
    shots: Sequence[TimeSpan],
    signals: Mapping[str, Sequence[float | None]],
    *,
    weights: Mapping[str, float] | None = None,
    rrf_k: int = DFLT_RRF_K,
) -> list[ScoredShot]:
    """The shots, best first, fused by rank across the ``signals`` (name -> a score per shot, ``None`` = unscored).

    Each shot's ``score`` is the sum over the signals that ranked it of ``weight / (rrf_k + rank)``
    (ranks from 1; equal scores share a rank), also with a single signal, so the score is always
    ordinal. A shot a signal has no score for is absent from that signal's ranking, not worst in it;
    a non-finite score counts as none. Equal fused scores go to the earlier shot. Shots no signal
    scored come last, in time order, with score 0. ``weights`` (finite, above 0) may name only
    the given signals.
    """
    for name, scores in signals.items():
        if len(scores) != len(shots):
            raise ValueError(
                f"signal {name!r} has {len(scores)} scores for {len(shots)} shots"
            )
    unknown = set(weights or ()) - set(signals)
    if unknown:
        raise ValueError(
            f"weights name no signal: {sorted(unknown)}; the signals are {sorted(signals)}"
        )
    if any(not _finite(w) or w <= 0 for w in (weights or {}).values()):
        raise ValueError(
            f"weights must be finite and above 0 (leave a signal out to ignore it), got {dict(weights)}"
        )
    terms: dict[int, list[float]] = {}
    for name, scores in signals.items():
        weight = (weights or {}).get(name, 1.0)
        for i, rank in _ranks(scores).items():
            terms.setdefault(i, []).append(weight / (rrf_k + rank))
    total = {
        i: math.fsum(t) for i, t in terms.items()
    }  # fsum: equal sums stay equal whatever the order
    order = sorted(total, key=lambda i: (-total[i], i))
    rest = [i for i in range(len(shots)) if i not in total]
    return [
        ScoredShot(
            index=i,
            span=shots[i],
            score=total.get(i, 0.0),
            signals={
                n: float(sc[i])
                for n, sc in signals.items()
                if sc[i] is not None and _finite(sc[i])
            },
        )
        for i in [*order, *rest]
    ]


def _check_shots(shots: Sequence[TimeSpan]) -> None:
    for shot in shots:
        if shot.end <= shot.start:
            raise ValueError(
                f"a shot must have a length, got [{shot.start}, {shot.end}]"
            )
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
    if len({r.index for r in ranked}) != len(ranked):
        raise ValueError("ranked holds a shot twice")
    rank_of = {r.index: k for k, r in enumerate(ranked)}
    best = ranked[0].index
    lo = hi = best
    while shots[hi].end - shots[lo].start < target_s and (
        lo > 0 or hi < len(shots) - 1
    ):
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
    focus = (
        anchor_t
        if anchor_t is not None and shot.start <= anchor_t <= shot.end
        else (shot.start + shot.end) / 2
    )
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
    min_text_score: float | None = 0.0,
    weights: Mapping[str, float] | None = None,
    rrf_k: int = DFLT_RRF_K,
) -> TimeSpan:
    """The span of ``shots`` that best answers ``query`` in ``target_s`` seconds: score, fuse, choose.

    Give ``frame_scores`` (``(t, score)``), ``segments`` (``(start, end, words)``) or both.
    ``weights`` may name ``"frames"`` and ``"transcript"``; one for a signal not given is ignored.
    Raises when no signal scored any shot. A signal whose scores are all equal (a failed model's
    zeros) still ranks, by time; check the scores are informative before trusting the span.
    """
    _check_shots(shots)
    signals: dict[str, Sequence[float | None]] = {}
    if frame_scores is not None and len(frame_scores):
        signals["frames"] = frame_shot_scores(shots, frame_scores)
    if segments is not None and len(segments):
        signals["transcript"] = transcript_shot_scores(
            shots,
            segments,
            query,
            text_scorer=text_scorer,
            min_text_score=min_text_score,
        )
    if not signals:
        raise ValueError("find_moment needs frame_scores or segments (or both)")
    unknown = set(weights or ()) - {"frames", "transcript"}
    if unknown:
        raise ValueError(
            f"weights name no signal: {sorted(unknown)}; the signals are ['frames', 'transcript']"
        )
    given = {k: v for k, v in (weights or {}).items() if k in signals}
    ranked = rank_shots(shots, signals, weights=given, rrf_k=rrf_k)
    if not ranked[0].signals:
        raise ValueError(
            "no signal scored any shot: the frames fall outside the shots and no speech matches the query"
        )
    anchor = None
    if frame_scores is not None and len(
        frame_scores
    ):  # the best frame of the best shot, by the same boundary rule as the scoring
        inside = [
            (s, t)
            for t, s in frame_scores
            if _finite(s) and _shot_index(shots, t) == ranked[0].index
        ]
        anchor = (
            max(inside, key=lambda st: (st[0], -st[1]))[1] if inside else None
        )  # ties: the earlier frame
    return best_moment(shots, ranked, target_s=target_s, anchor_t=anchor)


def with_moment(result: VideoResult, moment: TimeSpan) -> VideoResult:
    """``result`` with its ``moment`` set (a copy; the span that matched the query)."""
    return result.model_copy(update={"moment": moment})
