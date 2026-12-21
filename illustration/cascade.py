"""Cheap-first relevance cascade: spend the expensive scorer only on what the cheap ones leave (#85, part of #37).

Whole-reel archives return many candidates, and the best judges (a vision model on keyframes, a VLM
reading a span) cost more per candidate than the search itself. A cascade runs the scorers
**cheapest first**, and each stage sees only the survivors of the one before:

1. **metadata text** (:func:`metadata_stage`): the query's words against the title, description and
   tags the provider returned: free;
2. **poster frame** (:func:`poster_stage`): the SigLIP reranker's scorer on ``poster_url``: one image;
3. **keyframes** (:func:`keyframe_stage`): frames of the smallest rendition, scored by the same kind of
   scorer and max-pooled ("any part matches"): a few images per candidate;
4. **judge** (:func:`judge_stage`): a VLM on the top-k only (Gemini accepts start and end offsets).

Every stage is a :class:`Stage`: a scorer with the package's ``(query, items) -> scores`` shape, a
``keep`` (how many go on), an optional ``min_score`` floor and a ``cost`` per item. Each paid one is an
injectable seam, so tests run offline and a missing one is simply a stage that is not there.
:func:`run_cascade` stops before a stage the ``budget`` cannot pay for, and says so.

**Which error costs more.** A relevant clip dropped by an early stage is gone for good; an irrelevant one
kept costs a later stage's price for one more item. So the early stages are generous (a low floor, a wide
``keep``) and the narrow cut is left to the last, most accurate stage. The defaults in :data:`DFLT_KEEP`
lean that way; they are starting points, not benchmarked.

>>> from illustration.schema import VideoResult
>>> clips = [VideoResult(id=str(i), provider="p", url="https://e.org/v.webm", title=t)
...          for i, t in enumerate(["a red kite", "a blue whale", "kite festival"])]
>>> out = run_cascade("red kite", clips, [metadata_stage(keep=2)])
>>> [(c.item.id, c.scores["metadata"]) for c in out.ranked]
[('0', 1.0), ('2', 0.5)]
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

from illustration.moments import word_overlap

__all__ = [
    "DFLT_KEEP",
    "CascadeResult",
    "Cascaded",
    "Stage",
    "judge_stage",
    "keyframe_stage",
    "metadata_stage",
    "poster_stage",
    "run_cascade",
]

T = TypeVar("T")

#: How many candidates each stage lets through, by stage name: wide early, narrow late (see the
#: module docstring for why).
DFLT_KEEP: Mapping[str, int] = {"metadata": 200, "poster": 60, "keyframes": 20, "judge": 5}

Scorer = Callable[[str, Sequence[Any]], Sequence["float | None"]]


@dataclass(frozen=True)
class Stage:
    """One scorer of the cascade."""

    name: str
    score: Scorer  # (query, survivors) -> a score per survivor; None = could not score (drops it)
    keep: int | None = None  # at most this many go on (best first); None = all that pass the floor
    min_score: float | None = None  # a score at or below this drops the item
    cost: float = 0.0  # per item scored, in whatever unit the budget is in


@dataclass(frozen=True)
class Cascaded(Generic[T]):
    """A surviving item, with the score each stage gave it and the last stage it was scored in."""

    item: T
    scores: Mapping[str, float]
    last_stage: str | None


@dataclass(frozen=True)
class CascadeResult(Generic[T]):
    """The survivors best first, what the stages did, and why the run ended."""

    ranked: list[Cascaded[T]]
    spent: float
    counts: Mapping[str, tuple[int, int]]  # stage -> (scored, kept)
    stopped_by: str | None = None  # None: every stage ran; else "budget:<stage>"


def run_cascade(
    query: str,
    items: Sequence[T],
    stages: Sequence[Stage],
    *,
    budget: float | None = None,
) -> CascadeResult[T]:
    """Run ``stages`` in order over ``items``; each scores only what the previous kept.

    The survivors come back in the order of the last stage that ran (best first, ties in the original
    order). A stage whose cost for its survivors would take the run past ``budget`` is not run, nor any
    after it: the survivors of the stage before are returned, and ``stopped_by`` names it.
    """
    alive: list[tuple[int, T]] = list(enumerate(items))
    scores: dict[int, dict[str, float]] = {i: {} for i, _ in alive}
    spent, counts, stopped_by, last_stage = 0.0, {}, None, None
    for stage in stages:
        if not alive:
            break
        price = stage.cost * len(alive)
        if budget is not None and spent + price > budget:
            stopped_by = f"budget:{stage.name}"
            break
        got = list(stage.score(query, [item for _, item in alive]))
        if len(got) != len(alive):
            raise ValueError(f"stage {stage.name!r} returned {len(got)} scores for {len(alive)} items")
        spent += price
        last_stage = stage.name
        scored = []
        for (i, item), s in zip(alive, got):
            if s is None or s != s:  # None or NaN: could not score, so it does not go on
                continue
            scores[i][stage.name] = float(s)
            if stage.min_score is None or s > stage.min_score:
                scored.append((i, item, float(s)))
        scored.sort(key=lambda t: (-t[2], t[0]))  # best first, ties in the original order
        kept = scored[: stage.keep] if stage.keep is not None else scored
        counts[stage.name] = (len(alive), len(kept))
        alive = [(i, item) for i, item, _ in kept]
    # every survivor was scored by the last stage that ran, and `alive` is in that stage's order
    ranked = [Cascaded(item=item, scores=dict(scores[i]), last_stage=last_stage) for i, item in alive]
    return CascadeResult(ranked=ranked, spent=spent, counts=counts, stopped_by=stopped_by)


# --- the four stages of the video cascade -------------------------------------------------------


def _text_of(result: Any) -> str:
    parts = [getattr(result, "title", None), getattr(result, "description", None), *(getattr(result, "tags", None) or [])]
    return " ".join(p for p in parts if p)


def metadata_stage(
    *,
    keep: int | None = DFLT_KEEP["metadata"],
    min_score: float | None = None,
    text_scorer: Callable[[str, str], float] = word_overlap,
) -> Stage:
    """The query's words against a result's title, description and tags: free, and the widest cut."""
    return Stage(
        "metadata",
        lambda query, items: [text_scorer(query, _text_of(r)) for r in items],
        keep=keep,
        min_score=min_score,
    )


def poster_stage(
    scorer: Scorer, *, keep: int | None = DFLT_KEEP["poster"], min_score: float | None = None, cost: float = 1.0
) -> Stage:
    """``scorer`` (the SigLIP reranker's ``(query, results) -> scores``) over each result's poster frame.

    A result is shown to the scorer with its ``poster_url`` as the image it reads (``thumbnail_url``), so
    the package's own scorer works unchanged.
    """

    def score(query: str, items: Sequence[Any]) -> Sequence["float | None"]:
        shown = [
            r.model_copy(update={"thumbnail_url": getattr(r, "poster_url", None) or getattr(r, "thumbnail_url", None)})
            for r in items
        ]
        return scorer(query, shown)

    return Stage("poster", score, keep=keep, min_score=min_score, cost=cost)


def keyframe_stage(
    frames_of: Callable[[Any], Sequence[Any]],
    scorer: Scorer,
    *,
    keep: int | None = DFLT_KEEP["keyframes"],
    min_score: float | None = None,
    cost: float = 5.0,
) -> Stage:
    """The best of a few keyframes per result (max-pool: "any part matches").

    ``frames_of(result)``: the images to look at, as objects ``scorer`` reads (for instance copies of
    the result whose ``thumbnail_url`` is a frame); a result with none scores ``None`` and drops.
    """

    def score(query: str, items: Sequence[Any]) -> Sequence["float | None"]:
        out: list[float | None] = []
        for result in items:
            frames = list(frames_of(result))
            sc = [s for s in scorer(query, frames) if s is not None and s == s] if frames else []
            out.append(max(sc) if sc else None)
        return out

    return Stage("keyframes", score, keep=keep, min_score=min_score, cost=cost)


def judge_stage(
    judge: Scorer, *, keep: int | None = DFLT_KEEP["judge"], min_score: float | None = None, cost: float = 20.0
) -> Stage:
    """A paid judge (a VLM reading the top windows) over the few that are left."""
    return Stage("judge", judge, keep=keep, min_score=min_score, cost=cost)
