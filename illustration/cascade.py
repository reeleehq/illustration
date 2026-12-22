"""Cheap-first relevance cascade: spend the expensive scorer only on what the cheap ones leave (#85, part of #37).

Whole-reel archives return many candidates, and the best judges (a vision model on keyframes, a VLM
reading a span) cost more per candidate than the search itself. A cascade runs the scorers
**cheapest first**, and each stage sees only the survivors of the one before:

1. **metadata text** (:func:`metadata_stage`): the query's words against the title, description and
   tags the provider returned: free;
2. **poster frame** (:func:`poster_stage`): the SigLIP reranker's scorer on ``poster_url``: one image
   (default: the package's own scorer, the ``[rerank]`` extra, built on first use);
3. **keyframes** (:func:`keyframe_stage`): a few frames per candidate, max-pooled ("any part matches").
   By default :func:`illustration.keyframes.keyframes_of` finds them (the provider's previews, a
   storyboard, or a few seeks into the smallest rendition) and SigLIP scores them; both are seams;
4. **judge** (:func:`judge_stage`): a VLM on the top-k only; the judge is the caller's.

Every stage is a :class:`Stage`: a scorer with the package's ``(query, items) -> scores`` shape, a
``keep`` (how many go on), an optional ``min_score`` floor and a ``cost`` per item. Each paid one is an
injectable seam, so tests run offline and a missing one is simply a stage that is not there.
:func:`run_cascade` stops before a stage the ``budget`` cannot pay for, and says so; a stage that
raises ends the run with the survivors so far (``on_error="stop"``, the package's fail-soft rule) or
raises (``on_error="raise"``). Only outages are swallowed: a ``TypeError``, ``AttributeError``,
``NameError`` or ``ImportError`` always raises, as does a scorer that returns the wrong number of scores.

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

import warnings
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

from illustration.text import word_overlap

__all__ = [
    "DFLT_KEEP",
    "CascadeResult",
    "Cascaded",
    "SIGLIP_UNSCORABLE",
    "Stage",
    "StageContractError",
    "judge_stage",
    "keyframe_stage",
    "metadata_stage",
    "poster_stage",
    "run_cascade",
]

T = TypeVar("T")


class StageContractError(ValueError):
    """A stage broke its contract (the wrong number of scores): a bug in the stage, never swallowed."""


#: What ``on_error="stop"`` never swallows: these mean the code is wrong (a bad signature, a missing
#: extra), not that a paid service had an outage.
_BUGS = (TypeError, AttributeError, NameError, ImportError, StageContractError)

#: Budget comparisons tolerate this much float rounding (0.1 x 3 is 0.30000000000000004).
_EPS: float = 1e-9

#: How many candidates each stage lets through, by stage name: wide early, narrow late (see the
#: module docstring for why).
DFLT_KEEP: Mapping[str, int] = {
    "metadata": 200,
    "poster": 60,
    "keyframes": 20,
    "judge": 5,
}

Scorer = Callable[[str, Sequence[Any]], Sequence["float | None"]]


@dataclass(frozen=True)
class Stage:
    """One scorer of the cascade."""

    name: str
    score: Scorer  # (query, survivors) -> a score per survivor; None = could not score (drops it)
    keep: int | None = (
        None  # at most this many go on (best first); None = all that pass the floor
    )
    min_score: float | None = None  # a score at or below this drops the item
    cost: float = 0.0  # per item scored, in whatever unit the budget is in

    def __post_init__(self) -> None:
        if self.keep is not None and (
            isinstance(self.keep, bool)
            or not isinstance(self.keep, int)
            or self.keep < 0
        ):
            raise ValueError(
                f"stage {self.name!r}: keep must be a whole number, 0 or more, got {self.keep!r}"
            )
        if self.min_score is not None and self.min_score != self.min_score:
            raise ValueError(f"stage {self.name!r}: min_score must not be NaN")
        if not self.cost >= 0:
            raise ValueError(
                f"stage {self.name!r}: cost must be 0 or more, got {self.cost}"
            )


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
    counts: Mapping[
        str, tuple[int, int]
    ]  # stage -> (items it was given, items it kept); only stages that ran
    stopped_by: str | None = (
        None  # None: every stage ran; else "budget:<stage>", "empty:<stage>" or "error:<stage>"
    )
    error: str | None = (
        None  # the exception a stage raised, when stopped_by is "error:..."
    )
    ran: tuple[str, ...] = ()  # the stages that ran, in order


def run_cascade(
    query: str,
    items: Sequence[T],
    stages: Sequence[Stage],
    *,
    budget: float | None = None,
    on_error: str = "stop",
) -> CascadeResult[T]:
    """Run ``stages`` in order over ``items``; each scores only what the previous kept.

    The survivors come back in the order of the last stage that ran (best first, ties in the order the
    stage before gave). A stage whose cost for its survivors would take the run past ``budget`` is not
    run, nor any after it: the survivors of the stage before are returned and ``stopped_by`` names it. A
    stage that keeps nothing ends the run (``"empty:<stage>"``). A stage that raises ends it too
    (``"error:<stage>"``, with the message in ``error``) unless ``on_error="raise"``.
    """
    if on_error not in ("stop", "raise"):
        raise ValueError(f"on_error must be 'stop' or 'raise', got {on_error!r}")
    if budget is not None and not (budget >= 0 and budget != float("inf")):
        raise ValueError(f"budget must be a finite number, 0 or more, got {budget}")
    names = [st.name for st in stages]
    if len(set(names)) != len(names):
        raise ValueError(f"stage names must be unique, got {names}")
    alive: list[tuple[int, T]] = list(enumerate(items))
    scores: dict[int, dict[str, float]] = {i: {} for i, _ in alive}
    spent, counts, ran, stopped_by, error, last_stage = 0.0, {}, [], None, None, None
    for stage in stages:
        if not alive:
            stopped_by = f"empty:{ran[-1]}" if ran else "empty:input"
            break
        price = stage.cost * len(alive)
        if budget is not None and spent + price > budget + _EPS:
            stopped_by = f"budget:{stage.name}"
            break
        try:
            got = list(stage.score(query, [item for _, item in alive]))
        except Exception as exc:
            if on_error == "raise" or isinstance(exc, _BUGS):
                raise  # a coding error is not a stage's outage: never swallowed
            stopped_by, error = f"error:{stage.name}", f"{type(exc).__name__}: {exc}"
            warnings.warn(
                f"cascade stage {stage.name!r} failed, stopping with its survivors: {error}",
                stacklevel=2,
            )
            break
        if len(got) != len(alive):
            raise StageContractError(
                f"stage {stage.name!r} returned {len(got)} scores for {len(alive)} items"
            )
        spent += price
        ran.append(stage.name)
        last_stage = stage.name
        scored = []
        for position, ((i, item), s) in enumerate(zip(alive, got)):
            if (
                s is None or s != s
            ):  # None or NaN: could not score, so it does not go on
                continue
            scores[i][stage.name] = float(s)
            if stage.min_score is None or s > stage.min_score:
                scored.append((position, i, item, float(s)))
        scored.sort(
            key=lambda t: (-t[3], t[0])
        )  # best first, ties in the order the stage before gave
        kept = scored[: stage.keep] if stage.keep is not None else scored
        counts[stage.name] = (len(alive), len(kept))
        alive = [(i, item) for _, i, item, _ in kept]
    else:
        if not alive and ran:
            stopped_by = f"empty:{ran[-1]}"
    # every survivor was scored by the last stage that ran, and `alive` is in that stage's order
    ranked = [
        Cascaded(item=item, scores=dict(scores[i]), last_stage=last_stage)
        for i, item in alive
    ]
    return CascadeResult(
        ranked=ranked,
        spent=spent,
        counts=counts,
        stopped_by=stopped_by,
        error=error,
        ran=tuple(ran),
    )


# --- the four stages of the video cascade -------------------------------------------------------


def _text_of(result: Any) -> str:
    parts = [
        getattr(result, "title", None),
        getattr(result, "description", None),
        *(getattr(result, "tags", None) or []),
    ]
    return " ".join(str(p) for p in parts if p)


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


#: What the package's SigLIP scorer gives an image it could not fetch or decode.
SIGLIP_UNSCORABLE: float = -1.0


def poster_stage(
    scorer: Scorer | None = None,
    *,
    keep: int | None = DFLT_KEEP["poster"],
    min_score: float | None = None,
    cost: float = 1.0,
    unscorable: float | None = SIGLIP_UNSCORABLE,
) -> Stage:
    """``scorer`` (the SigLIP reranker's ``(query, results) -> scores``) over each result's poster frame.

    ``scorer=None`` is the package's own (:func:`illustration.reranking.default_scorer`, the ``[rerank]``
    extra), built on first use. A result is shown to the scorer with its poster as the image it reads
    (``thumbnail_url``); one with no poster and no thumbnail is not shown at all and scores ``None``
    (the scorer would otherwise fall back to the video file's own URL). A score equal to
    ``unscorable`` (what SigLIP gives an image it could not fetch) also counts as ``None``.
    """

    def score(query: str, items: Sequence[Any]) -> Sequence["float | None"]:
        images = [
            getattr(r, "poster_url", None) or getattr(r, "thumbnail_url", None)
            for r in items
        ]
        have = [k for k, url in enumerate(images) if url]
        out: list[float | None] = [None] * len(items)
        if not have:
            return out
        fn = scorer
        if fn is None:
            from illustration.reranking import default_scorer

            fn = default_scorer()
        shown = [items[k].model_copy(update={"thumbnail_url": images[k]}) for k in have]
        got = list(fn(query, shown))
        if len(got) != len(shown):
            raise StageContractError(
                f"the poster scorer returned {len(got)} scores for {len(shown)} posters"
            )
        for k, s in zip(have, got):
            out[k] = None if (unscorable is not None and s == unscorable) else s
        return out

    return Stage("poster", score, keep=keep, min_score=min_score, cost=cost)


def _frames(
    frames_of: Callable[[Any], Sequence[Any] | None],
    result: Any,
    *,
    unread: list[Exception],
) -> list[Any]:
    """The frames of one result; a result whose frames cannot be had has none (it costs one clip, not the
    stage), and why goes into ``unread``."""
    try:
        return list(frames_of(result) or [])
    except _BUGS:
        raise
    except Exception as error:
        unread.append(error)
        return []


def keyframe_stage(
    frames_of: Callable[[Any], Sequence[Any]] | None = None,
    scorer: Scorer | None = None,
    *,
    keep: int | None = DFLT_KEEP["keyframes"],
    min_score: float | None = None,
    cost: float = 5.0,
    workers: int | None = None,
) -> Stage:
    """The best of a few keyframes per result (max-pool: "any part matches").

    ``frames_of(result)``: the images to look at, as objects ``scorer`` reads (for instance copies of
    the result whose ``thumbnail_url`` is a frame); a result with none (or whose ``frames_of`` fails) scores
    ``None`` and drops, and the failures are warned of, once, with how many and the first one. All
    frames of all results go to ``scorer`` in one call (the query is embedded once).

    Without them, the frames are :func:`illustration.keyframes.keyframes_of`'s and the scorer
    :func:`illustration.keyframes.frame_scorer`, which reads those (and is checked to be installed before
    a frame is fetched): pass your own scorer with your own ``frames_of``. ``workers`` results are looked
    at at once: by default one for your ``frames_of``, which may not be thread-safe, and
    :data:`illustration.keyframes.WORKERS` for the package's (more than one runs them in threads, each
    with the caller's context, so bound credentials hold). An ``ImportError`` in your ``frames_of`` ends
    the run; for the package's, a missing package or program does so only when no result had a frame:
    otherwise it is warned of, and costs the results that needed it. (A ``partial`` of
    ``keyframes_of``, to change its ``n`` or ``sources``, counts as yours: give it its ``workers``.)
    """
    ready = None
    several_sources = frames_of is None  # some of which may need nothing extra
    if frames_of is None:
        from illustration.keyframes import WORKERS, keyframes_of

        frames_of, workers = keyframes_of, workers or WORKERS
    if scorer is None:
        from illustration.keyframes import frame_scorer
        from illustration.reranking import check_rerank_requirements

        scorer, ready = frame_scorer(), check_rerank_requirements

    def score(query: str, items: Sequence[Any]) -> Sequence["float | None"]:
        if ready is not None:
            ready()
        missing: list[ImportError] = []
        unread: list[Exception] = []

        def look(result: Any) -> list[Any]:
            try:
                return _frames(frames_of, result, unread=unread)
            except ImportError as error:
                if not several_sources:
                    raise
                missing.append(error)
                return []

        if (workers or 1) == 1:
            per_result = [look(r) for r in items]
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                contexts = [copy_context() for _ in items]
                # `map`, not `submit`: an error cancels the clips not yet looked at
                per_result = list(
                    pool.map(lambda context, r: context.run(look, r), contexts, items)
                )
        flat = [f for frames in per_result for f in frames]
        if missing and not flat:
            raise missing[0]
        if missing:
            warnings.warn(
                f"{len(missing)} of {len(items)} results had no frames for want of a dependency: {missing[0]}",
                stacklevel=2,
            )
        if unread:
            warnings.warn(
                f"{len(unread)} of {len(items)} results could not be read and are dropped unscored; "
                f"the first: {type(unread[0]).__name__}: "
                # a failed command's own last words, not the whole of its line
                f"{(str(unread[0]).splitlines() or [''])[-1][:300]}",
                stacklevel=2,
            )
        got = list(scorer(query, flat)) if flat else []
        if len(got) != len(flat):
            raise StageContractError(
                f"the frame scorer returned {len(got)} scores for {len(flat)} frames"
            )
        out: list[float | None] = []
        at = 0
        for frames in per_result:
            mine = [s for s in got[at : at + len(frames)] if s is not None and s == s]
            at += len(frames)
            out.append(max(mine) if mine else None)
        return out

    return Stage("keyframes", score, keep=keep, min_score=min_score, cost=cost)


def judge_stage(
    judge: Scorer,
    *,
    keep: int | None = DFLT_KEEP["judge"],
    min_score: float | None = None,
    cost: float = 20.0,
) -> Stage:
    """A paid judge (a VLM reading the top windows) over the few that are left."""
    return Stage("judge", judge, keep=keep, min_score=min_score, cost=cost)
