"""Tell when two video hits are the same film, and where a clip sits in a longer one (#87, part of #37).

Image duplicates (:mod:`illustration.duplicates`) compare one picture with one picture. Two uploads of
a film share no single picture to compare: they differ in size, encoding, frame rate and length. What
they share is most of their pictures, **at the same distance from each other in time**. So:

1. each film is a few sampled frames, each with its time and its perceptual hash
   (:func:`illustration.sequence.phash`);
2. two frames match when their hashes are close, and :func:`find_clip` looks for the one shift in time
   that lines up the most of them;
3. a clip is in a film when enough of its frames line up, and they show several different pictures.
   Two films are the same when each is in the other, from the start.

>>> from illustration.video_duplicates import dedupe_videos
>>> from illustration import search  # doctest: +SKIP
>>> clips = dedupe_videos(search("storm at sea", media="video", n=30))  # doctest: +SKIP

**Why not vPDQ.** This is its method (hash sampled frames, count how many of one video's are in the
other), with two changes: the package's own hash, so there is no compiled dependency, and the times,
which vPDQ leaves out: they tell a film from another that merely shows the same things, and say *where*
the clip is. Hashing one picture per shot was the other candidate; a coarse sampling (a storyboard, a few
seeks) misses shots, and two samplings then name different ones.

**What a wrong answer costs** (:data:`ERROR_COSTS`, data): a *false match* drops a film the caller never
learns of; a *missed* one leaves two of the same in a list a person or a later step still sees. So a
match needs :data:`MIN_PICTURES` different pictures, and more frames lined up than chance would give: a
frame that looks like the rest of the film too would line up anywhere.

**Measured** on six Commons films of 21 to 69 s (two volcanoes and two waterfalls among them), each
against a small, brighter, heavily compressed copy of itself and against the five others. Of 1.6 million
pairs of frames from different films none was within :data:`DFLT_MAX_DISTANCE` bits; no film or excerpt was
taken for another, nor one part of a film for another part. A copy read at the same moments
(:data:`DFLT_FRAMES` frames) was always recognised; with every moment moved at random by up to 0.4 s, 88
times in 100, by up to 1 s, 64. An excerpt of 8 s was found 66 times in 100 in a film sampled twice a second,
nearly always within 1 s of its place: nearly all the others show fewer than three different pictures.

**What it does not see.** Fixed-camera footage, unless something in it changes enough. A mirrored or heavily
cropped copy. One whose start was cut: by 1 s, three of the six films above were still recognised. A YouTube
storyboard against a file read by seeks: with a picture every five seconds two of the six, every ten one. A
film whose host stops half way (Commons limits bursts of reads): that one is warned of.

**What it may take for the same:** two edits that share most of their shots and are as long. And
:func:`find_clip` can place a piece of one talk in **another talk by the same camera in the same room**: in
drawn talks with a speaker who fills a fifth of the width and walks about, 12 to 21 pieces of 100 up to
three minutes long, up to a third for some talks, fewer with a smaller speaker. Whole talks were never
taken for one another.
"""

from __future__ import annotations

import functools
import warnings
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import dataclass
from typing import Any

from illustration.duplicates import (
    DFLT_STRATEGY,
    DUPLICATE_STRATEGIES,
    DuplicateGroup,
    quality_key,
)
from illustration.schema import TimeSpan, VideoResult

__all__ = [
    "DFLT_FRAMES",
    "DFLT_MAX_DISTANCE",
    "DFLT_MIN_COVERAGE",
    "ERROR_COSTS",
    "MIN_PICTURES",
    "ClipMatch",
    "dedupe_videos",
    "find_clip",
    "group_duplicate_videos",
    "timed_frames",
]

#: What each kind of wrong answer costs, relative (see the module docstring).
ERROR_COSTS: dict[str, float] = {"false_match": 5.0, "missed_match": 1.0}
#: Hashes at most this many bits apart (of 64) are one picture. Wider than for stills
#: (:data:`illustration.sequence.DFLT_PHASH_THRESHOLD`): two samplings of a film are a moment apart.
DFLT_MAX_DISTANCE: int = 10
#: The share of a clip's frames that must line up in the film.
DFLT_MIN_COVERAGE: float = 0.6
#: ... and they must show at least this many different pictures. One view held for the whole film is no
#: evidence: another talk in the same room, or the next minute of the same one, lines up as well.
MIN_PICTURES: int = 3
#: A frame whose brightness varies less than this (standard deviation, of 255) is blank: a fade, a title's
#: background. Its hash is noise, so it is left out.
BLANK: float = 4.0
#: Frames read per search result.
DFLT_FRAMES: int = 8
#: Two uploads of a film may differ in length by this many seconds. With more, the frames read from each
#: are too far apart to be alike.
LENGTH_SLACK_S: float = 2.0

_BITS = 64

Frame = tuple[float, Any]  # (seconds, a PIL image)


@dataclass(frozen=True)
class ClipMatch:
    """Where a clip was found in a film.

    ``span`` is the part of the film it covers, from the first frame that matched to the last;
    ``offset`` is what to add to a time in the clip to have it in the film; ``coverage`` is the share of
    the clip's frames that lined up.
    """

    span: TimeSpan
    offset: float
    coverage: float


def _signature(frames: Iterable[Frame]):
    """``(times, hashes as rows of +1/-1)`` of the frames that show something, in time order."""
    import numpy as np

    from illustration.sequence import phash

    times, rows = [], []
    for t, image in sorted(frames, key=lambda frame: frame[0]):
        if np.asarray(image.convert("L")).std() < BLANK:
            continue
        value = phash(image)
        times.append(float(t))
        rows.append([1 if (value >> k) & 1 else -1 for k in range(_BITS)])
    return np.asarray(times), np.asarray(rows, dtype="float32").reshape(-1, _BITS)


def find_clip(
    clip: Iterable[Frame],
    film: Iterable[Frame],
    *,
    max_distance: int = DFLT_MAX_DISTANCE,
    min_coverage: float = DFLT_MIN_COVERAGE,
) -> ClipMatch | None:
    """Where ``clip`` is in ``film``, or ``None``: both as ``(seconds, picture)`` pairs.

    Sample ``film`` densely enough for what moves in it: a frame of the clip can only match a picture
    taken close to the same moment (two a second do for most footage;
    :func:`illustration.frames_sources.file_sampler` samples a file), and evenly. The two need not be
    sampled alike. A clip that shows fewer than :data:`MIN_PICTURES` different pictures is not looked for.
    ``min_coverage`` is the share of its frames that must line up: more when they also look like the rest
    of the film.
    Memory grows with both lengths: two hours sampled twice a second against itself takes a few GB, and
    several times that where little moves.

    >>> from PIL import Image
    >>> import numpy as np
    >>> noise = np.random.default_rng(0).integers(0, 255, (20, 6, 6), dtype="uint8")
    >>> film = [(float(t), Image.fromarray(n).resize((64, 64))) for t, n in enumerate(noise)]
    >>> clip = [(t - 7.0, image) for t, image in film[7:12]]
    >>> found = find_clip(clip, film)
    >>> found.offset, (found.span.start, found.span.end), found.coverage
    (7.0, (7.0, 11.0), 1.0)
    >>> find_clip(film, clip) is None  # the film is not in the clip
    True
    """
    return _find(
        _signature(clip),
        _signature(film),
        max_distance=max_distance,
        min_coverage=min_coverage,
    )


def _step(times) -> float:
    """The time between two frames, taking the longer ones when they are not evenly spaced."""
    import numpy as np

    return max(float(np.percentile(np.diff(times), 90)), 1e-3)


def _spacing(times) -> float:
    """The closest two frames: the sampling interval, which dropped blank frames leave as it is."""
    import numpy as np

    return float(np.diff(times).min()) if len(times) > 1 else 0.0


def _different_pictures(bits, max_distance: int) -> int:
    """How many of ``bits`` are further than ``max_distance`` from one another; stops at :data:`MIN_PICTURES`."""
    seen = 0
    while len(bits) and seen < MIN_PICTURES:
        seen += 1
        bits = bits[(_BITS - bits @ bits[0]) / 2 > max_distance]
    return seen


def _find(clip, film, *, max_distance: int, min_coverage: float) -> ClipMatch | None:
    import numpy as np

    (clip_t, clip_bits), (film_t, film_bits) = clip, film
    if min(len(clip_t), len(film_t)) < MIN_PICTURES:
        return None
    apart = (_BITS - clip_bits @ film_bits.T) / 2
    mine, theirs = np.nonzero(apart <= max_distance)
    if _different_pictures(clip_bits[np.unique(mine)], max_distance) < MIN_PICTURES:
        return None
    closeness = max_distance + 1 - apart[mine, theirs]
    shifts = film_t[theirs] - clip_t[mine]
    # Frames that line up have shifts within one sampling step of the film, so some window
    # of two steps, of those starting at every step, holds them all.
    window = np.floor((shifts - shifts.min()) / _step(film_t)).astype(int)
    order = np.argsort(window, kind="stable")
    anywhere = np.bincount(mine, minlength=len(clip_t))
    mine, theirs, closeness = mine[order], theirs[order], closeness[order]
    shifts, window = shifts[order], window[order]

    def lined_up(first: int):
        """``(how close, by chance, matches)``: each clip frame of the window at its closest pictures.

        All of them when several are as close, as in a held shot: together they are centred
        on the true shift.
        """
        lo, hi = np.searchsorted(window, [first, first + 2])
        closest = np.zeros(len(clip_t))
        np.maximum.at(closest, mine[lo:hi], closeness[lo:hi])
        kept = closeness[lo:hi] == closest[mine[lo:hi]]
        # A frame that also looks like the rest of the film would have lined up anywhere.
        elsewhere = anywhere - np.bincount(mine[lo:hi], minlength=len(clip_t))
        by_chance = elsewhere.mean() / max(len(film_t) - 2, 1)
        return closest.sum(), min(by_chance, 1.0), lo + np.flatnonzero(kept)

    # In a shot where little moves many windows hold enough: the one whose pictures are
    # closest is the place.
    windows = [lined_up(first) for first in np.unique(window)]
    for _, by_chance, placed in sorted(windows, key=lambda found: -found[0]):
        frames = np.unique(mine[placed])
        coverage = len(frames) / len(clip_t)
        if (
            coverage - by_chance < min_coverage * (1 - by_chance)
            or by_chance == 1
            or len(np.unique(theirs[placed])) < MIN_PICTURES
            or _different_pictures(clip_bits[frames], max_distance) < MIN_PICTURES
        ):
            continue
        offset = float(np.median(shifts[placed]))
        start, end = np.clip(clip_t[frames[[0, -1]]] + offset, film_t[0], film_t[-1])
        return ClipMatch(
            span=TimeSpan(start=round(float(start), 3), end=round(float(end), 3)),
            offset=round(offset, 3),
            coverage=round(coverage, 3),
        )
    return None


def timed_frames(result: VideoResult, *, n: int = DFLT_FRAMES) -> list[Frame]:
    """``n`` frames of a search result with their times, read without downloading the film.

    From a YouTube storyboard, or ``ffmpeg`` seeks into the smallest rendition
    (:mod:`illustration.keyframes`): not from a provider's previews, which do not say when they are.
    """
    from illustration.keyframes import (
        keyframes_of,
        rendition_frames,
        storyboard_frames,
    )

    frames = keyframes_of(result, n=n, sources=(storyboard_frames, rendition_frames))
    return [(f.t, f.image) for f in frames if f.t is not None]


def _length(result: VideoResult) -> float | None:
    if result.moment is not None:
        return result.moment.end - result.moment.start
    return result.duration_s


def _may_be_same(a: VideoResult, b: VideoResult) -> bool:
    """False when two hits are two moments of one film, or their lengths rule it out.

    A length nobody stated rules out nothing.
    """
    if (a.provider, a.id) == (b.provider, b.id) and a.moment != b.moment:
        return False
    x, y = _length(a), _length(b)
    return not x or not y or abs(x - y) <= LENGTH_SLACK_S


def _film_quality(result: VideoResult) -> Any:
    """:func:`~illustration.duplicates.quality_key`, by the largest rendition when the hit states no size."""
    if not (result.width and result.height):
        sizes = [(r.width, r.height) for r in result.renditions if r.width and r.height]
        if sizes:
            width, height = max(sizes, key=lambda size: size[0] * size[1])
            result = result.model_copy(update={"width": width, "height": height})
    return quality_key(result)


def group_duplicate_videos(
    results: Sequence[VideoResult],
    *,
    frames_of: Callable[[VideoResult], Iterable[Frame]] | None = None,
    max_distance: int = DFLT_MAX_DISTANCE,
    min_coverage: float = DFLT_MIN_COVERAGE,
    quality: Callable[[Any], Any] = _film_quality,
    workers: int | None = None,
) -> list[DuplicateGroup]:
    """Partition ``results`` into groups of the same film, as :func:`illustration.group_duplicates` does.

    Groups come in the order their first member appears, members best first by ``quality`` (the larger
    picture; a hit that states no size counts as the smallest). Every member matches every other. **Only
    films of about the same length are compared**, and only those are read, so a list with no two alike
    costs nothing. An excerpt is not the same film as the reel it is from (:func:`find_clip` finds those),
    nor are two ``moment``\\ s of one film.

    ``frames_of(result)`` gives ``(seconds, picture)`` pairs (default: :func:`timed_frames`), for
    ``workers`` results at once (default: one for your own, :data:`illustration.keyframes.WORKERS` for the
    package's). A film that cannot be read, or not all of it, is warned of, as a copy of it may be
    missed; when none could be read and a dependency is missing, that is raised.
    """
    listed = list(results)
    for r in listed:
        if not isinstance(r, VideoResult):
            raise TypeError(
                f"group_duplicate_videos expects VideoResults, got {type(r).__name__}: "
                "illustration.group_duplicates groups images"
            )
    # A hit listed twice needs no pictures to be one film: it is read once
    copies: dict = {}
    for r in listed:
        moment = r.moment and (r.moment.start, r.moment.end)
        copies.setdefault((r.provider, r.id, r.url, moment), []).append(r)
    results = [same_hit[0] for same_hit in copies.values()]
    repeats = list(copies.values())
    pairs = {
        (i, j)
        for j in range(len(results))
        for i in range(j)
        if _may_be_same(results[i], results[j])
    }
    asked = MIN_PICTURES
    if frames_of is None:
        from illustration.keyframes import WORKERS

        frames_of, workers, asked = timed_frames, workers or WORKERS, DFLT_FRAMES
    wanted = sorted({k for pair in pairs for k in pair})
    signatures = dict(
        zip(
            wanted,
            _read([results[k] for k in wanted], frames_of, workers or 1, asked=asked),
        )
    )

    def starts_with(i: int, j: int) -> bool:
        """Whether film ``j`` is in film ``i``, from its start."""
        found = _find(
            signatures[j],
            signatures[i],
            max_distance=max_distance,
            min_coverage=min_coverage,
        )
        return (
            found is not None
            and (
                abs(found.offset)
                <= max(
                    LENGTH_SLACK_S, _spacing(signatures[i][0]) / 2
                )  # a storyboard and seeks read one film at times up to half a spacing apart
            )
        )

    @functools.cache
    def same(i: int, j: int) -> bool:
        return (i, j) in pairs and starts_with(i, j) and starts_with(j, i)

    groups: list[list[int]] = []
    for j in range(len(results)):
        home = next((g for g in groups if all(same(i, j) for i in g)), None)
        if home is None:
            groups.append([j])
        else:
            home.append(j)
    return [
        DuplicateGroup(
            tuple(
                sorted((r for i in g for r in repeats[i]), key=quality, reverse=True)
            ),
            "film",
        )
        for g in groups
    ]


def _read(
    results: Sequence[VideoResult], frames_of, workers: int, *, asked: int
) -> list[Any]:
    """The signature of each film, its times counted from its start; an empty one when it cannot be read."""
    failures: list[Exception] = []
    short: list[VideoResult] = []  # a host that stops half way gives what it gave

    def read(result: VideoResult):
        frames: list[Frame] = []
        try:
            frames = list(frames_of(result))
        except (TypeError, AttributeError, NameError):  # a bug, not an outage
            raise
        except (
            Exception
        ) as error:  # it costs this film its group, not the others theirs
            failures.append(error)
        else:
            if len(frames) < asked:
                short.append(result)
        times, bits = _signature(frames)
        return times - (result.moment.start if result.moment else 0.0), bits

    if workers == 1:
        signatures = [read(r) for r in results]
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            contexts = [copy_context() for _ in results]
            signatures = list(
                pool.map(lambda context, r: context.run(read, r), contexts, results)
            )
    missing = [error for error in failures if isinstance(error, ImportError)]
    if missing and len(failures) == len(results):
        raise missing[0]
    if failures or short:
        why = [*missing, *failures, f"{asked} frames were asked of each"][0]
        warnings.warn(
            f"{len(failures) + len(short)} of {len(results)} films could not be read, or gave "
            f"too few frames, so a copy of one may be missed: {why}",
            stacklevel=3,
        )
    return signatures


def dedupe_videos(
    results: Sequence[VideoResult],
    *,
    strategy: str | Callable[[DuplicateGroup], list[Any]] = DFLT_STRATEGY,
    **grouping: Any,
) -> list[VideoResult]:
    """``results`` with copies of a film collapsed, order kept: :func:`illustration.dedupe` for video.

    ``strategy`` is one of :data:`illustration.duplicates.DUPLICATE_STRATEGIES` (``"best"`` keeps the
    largest picture) or a callable; the rest goes to :func:`group_duplicate_videos`.
    """
    if isinstance(strategy, str):
        if strategy not in DUPLICATE_STRATEGIES:
            raise ValueError(
                f"unknown duplicate strategy {strategy!r}; known: {sorted(DUPLICATE_STRATEGIES)}"
            )
        strategy = DUPLICATE_STRATEGIES[strategy]
    groups = group_duplicate_videos(results, **grouping)
    return [result for group in groups for result in strategy(group)]
