"""Cut a video into shots: the first step of moment retrieval (#84, part of #37).

Long footage is not one picture. To say *where* in a reel something is, the
reel is first cut into shots (spans between hard cuts), each shot is scored, and
the best span is chosen. This module is the first step: shots in, as
:class:`~illustration.schema.TimeSpan` objects that cover the clip with no gap.

Two ways in, one result.

- **Frames in** (:func:`frame_shots`): a pure detector over ``(t, image)`` pairs,
  with no dependency beyond numpy and Pillow. It works on frames the package
  already samples (:mod:`illustration.frames`: storyboards, or frames cut from a
  file), so it needs no video file and is testable offline. It compares colour
  histograms of consecutive frames, and calls a cut where the distance is both
  large (``threshold``) and large against its recent neighbours (``ratio``, so a
  camera whip or a flicker that raises every distance is not a cut).
  The resolution is the sampling interval: a cut is placed at the first frame of
  the new shot, so sample about as often as the shortest shot you care about.
- **A file in** (:func:`scenedetect_shots`): PySceneDetect's ``ContentDetector``
  on the file, exact to the frame (the ``[shots]`` extra, imported lazily).

**What a wrong answer costs** (:data:`ERROR_COSTS`, data): a *missed* cut joins two shots
into one span, and the best-span choice downstream can then return footage from the wrong
scene; a *false* cut only splits a shot in two, which moment retrieval (#86) re-joins when
neighbouring shots score alike. So a missed cut costs more, and the defaults lean towards
cutting too much (a low ``threshold`` and ``ratio``). The numbers are starting points, not
benchmarked: a corpus with marked cuts would set them by expected cost.

:func:`detect_shots` picks by the kind of ``source`` (a path: the file route;
anything else: frames), and takes ``detector=`` to swap in another (TransNetV2,
a hosted service): a callable ``source -> list[TimeSpan]``.

>>> import numpy as np
>>> dark, light = np.zeros((8, 8, 3), np.uint8), np.full((8, 8, 3), 200, np.uint8)
>>> frames = [(0.0, dark), (1.0, dark), (2.0, light), (3.0, light)]
>>> [(s.start, s.end) for s in detect_shots(frames, duration=4.0, min_len_s=0.5)]
[(0.0, 2.0), (2.0, 4.0)]
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Sequence
from typing import Any

from illustration.schema import TimeSpan

__all__ = [
    "DFLT_CONTENT_THRESHOLD",
    "DFLT_MIN_SHOT_S",
    "DFLT_RATIO",
    "DFLT_THRESHOLD",
    "DFLT_WINDOW",
    "ERROR_COSTS",
    "ShotDependencyError",
    "detect_shots",
    "frame_shots",
    "histogram_distance",
    "scenedetect_shots",
    "spans_from_cuts",
]

#: What each kind of wrong answer costs, relative (see the module docstring). A missed cut
#: merges two shots; a false cut splits one, and is undone by neighbours that score alike.
ERROR_COSTS: dict[str, float] = {"missed_cut": 3.0, "false_cut": 1.0}
#: A cut needs a histogram distance (0 = same, 1 = disjoint) of at least this.
DFLT_THRESHOLD: float = 0.3
#: ... and at least this many times the mean of the last ``window`` distances that were not cuts.
DFLT_RATIO: float = 2.5
DFLT_WINDOW: int = 5
#: Cuts closer than this (seconds) are one cut: the stronger one stays.
DFLT_MIN_SHOT_S: float = 0.5
#: Histogram bins per colour channel.
DFLT_BINS: int = 16
#: PySceneDetect's ``ContentDetector`` threshold (its own scale, 0-255 of colour change; its default).
DFLT_CONTENT_THRESHOLD: float = 27.0

Frame = tuple[float, Any]  # (seconds, a PIL image or an array)


class ShotDependencyError(ImportError):
    """The optional extra the chosen detector needs is not installed."""


def _as_array(image: Any):
    """``image`` as an ``(h, w, 3)`` uint8 array: PIL or numpy; grey is replicated, alpha dropped,
    floats up to 1 are scaled by 255, 16-bit is shifted down."""
    import numpy as np

    if hasattr(image, "convert"):  # a PIL image
        image = image.convert("RGB")
    array = np.asarray(image)
    if array.ndim == 3 and array.shape[-1] == 1:
        array = array[..., 0]
    if array.ndim == 2:
        array = np.repeat(array[..., None], 3, axis=-1)
    if array.ndim != 3 or array.shape[-1] not in (3, 4) or array.size == 0:
        raise ValueError(
            f"a frame must be a non-empty (h, w) or (h, w, 3|4) image, got shape {array.shape}"
        )
    array = array[..., :3]
    if array.dtype == np.uint8:
        return array
    if array.dtype == np.uint16:
        return (array >> 8).astype(np.uint8)
    if array.dtype.kind == "f":
        scale = 255.0 if float(np.nanmax(array)) <= 1.0 else 1.0
        return np.clip(np.nan_to_num(array) * scale, 0, 255).astype(np.uint8)
    if array.dtype.kind in "iub":
        return np.clip(array, 0, 255).astype(np.uint8)
    raise ValueError(f"unsupported frame dtype {array.dtype}")


def _histogram(image: Any, bins: int):
    import numpy as np

    array = _as_array(image)
    parts = []
    for channel in range(array.shape[-1]):
        counts, _ = np.histogram(array[..., channel], bins=bins, range=(0, 256))
        parts.append(counts / max(1, counts.sum()))
    return np.concatenate(parts) / len(parts)


def histogram_distance(a: Any, b: Any, *, bins: int = DFLT_BINS) -> float:
    """How different two frames' colour histograms are: 0 identical, 1 disjoint.

    Half the L1 distance between the per-channel normalised histograms, so the
    scale does not depend on the frame size or the number of channels.

    >>> import numpy as np
    >>> black, white = np.zeros((4, 4, 3), np.uint8), np.full((4, 4, 3), 255, np.uint8)
    >>> histogram_distance(black, black), histogram_distance(black, white)
    (0.0, 1.0)
    """
    return _distance(_histogram(a, bins), _histogram(b, bins))


def _distance(x: Any, y: Any) -> float:
    """Half the L1 distance of two histograms made by :func:`_histogram` (each sums to 1): in [0, 1]."""
    return float(0.5 * abs(x - y).sum())


def spans_from_cuts(
    cuts: Sequence[float], *, start: float = 0.0, end: float
) -> list[TimeSpan]:
    """Gap-free spans from ``start`` to ``end`` split at ``cuts`` (cuts outside, or at the ends, are dropped).

    >>> [(s.start, s.end) for s in spans_from_cuts([2.0, 5.0], end=8.0)]
    [(0.0, 2.0), (2.0, 5.0), (5.0, 8.0)]
    >>> [(s.start, s.end) for s in spans_from_cuts([0.0, 9.0], end=8.0)]
    [(0.0, 8.0)]
    """
    inner = sorted({float(c) for c in cuts if start < c < end})
    edges = [float(start), *inner, float(end)]
    return [TimeSpan(start=a, end=b) for a, b in zip(edges, edges[1:])]


def _keep_stronger(cuts: list[tuple[float, float]], *, min_len_s: float) -> list[float]:
    """Cuts ``(t, score)`` in time order; of the cuts within ``min_len_s`` of the first of a run, the strongest."""
    groups: list[list[tuple[float, float]]] = []
    for t, score in cuts:
        if groups and t - groups[-1][0][0] < min_len_s:
            groups[-1].append((t, score))
        else:
            groups.append([(t, score)])
    return [max(group, key=lambda cut: cut[1])[0] for group in groups]


def frame_shots(
    frames: Iterable[Frame],
    *,
    duration: float | None = None,
    threshold: float = DFLT_THRESHOLD,
    ratio: float = DFLT_RATIO,
    window: int = DFLT_WINDOW,
    min_len_s: float = DFLT_MIN_SHOT_S,
    bins: int = DFLT_BINS,
) -> list[TimeSpan]:
    """Shots of a clip from frames sampled over it, by histogram distance.

    ``frames``: ``(t, image)`` pairs in time order. ``duration``: the clip's
    length, the end of the last shot (default: the last frame's time). A cut is
    placed at the first frame of the new shot. See the module docstring for
    ``threshold`` and ``ratio``; ``min_len_s`` merges cuts closer than it.

    A single frame, or none, is one shot (or no shot). A cut closer than ``min_len_s`` to the
    start or the end of the clip is dropped: that is the shortest shot kept. Frames are sorted by time.

    >>> import numpy as np
    >>> a, b = np.zeros((8, 8, 3), np.uint8), np.full((8, 8, 3), 255, np.uint8)
    >>> [(s.start, s.end) for s in frame_shots([(0, a), (1, a), (2, b), (3, b)], duration=4)]
    [(0.0, 2.0), (2.0, 4.0)]
    >>> frame_shots([])
    []
    """
    sampled = _pairs(frames)
    if not sampled:
        return []
    histograms = [_histogram(image, bins) for _, image in sampled]
    cuts: list[tuple[float, float]] = []
    quiet: list[
        float
    ] = []  # distances that were not cuts: what "normal change" looks like here
    for i in range(1, len(sampled)):
        d = _distance(histograms[i], histograms[i - 1])
        recent = quiet[-window:]
        local = sum(recent) / len(recent) if recent else 0.0
        if d >= threshold and (not recent or d >= ratio * local):
            cuts.append((float(sampled[i][0]), d))
        else:
            quiet.append(d)
    start = float(sampled[0][0])
    end = float(duration) if duration is not None else float(sampled[-1][0])
    if end < start:
        raise ValueError(f"duration {duration} is before the first frame at {start}")
    kept = [
        t
        for t in _keep_stronger(cuts, min_len_s=min_len_s)
        if start + min_len_s <= t <= end - min_len_s
    ]
    return spans_from_cuts(kept, start=start, end=end)


def _pairs(frames: Iterable[Frame]) -> list[Frame]:
    """``frames`` as ``(t, image)`` pairs in time order; anything else is refused by name."""
    out = []
    for item in frames:
        if not (
            isinstance(item, tuple)
            and len(item) == 2
            and isinstance(item[0], (int, float))
        ):
            raise TypeError(
                "frame detection takes (seconds, image) pairs; "
                f"got {type(item).__name__}. For a video file pass one path, not a list"
            )
        out.append(item)
    return sorted(out, key=lambda pair: pair[0])


def scenedetect_shots(
    path: "str | os.PathLike[str]",
    *,
    content_threshold: float = DFLT_CONTENT_THRESHOLD,
    min_len_s: float = DFLT_MIN_SHOT_S,
) -> list[TimeSpan]:
    """Shots of a video file by PySceneDetect's ``ContentDetector`` (the ``[shots]`` extra, 0.7+).

    Exact to the frame. ``content_threshold`` is PySceneDetect's own scale (0-255 of colour
    change), not :func:`frame_shots`'s ``threshold`` fraction. A clip with no cut is one shot.
    """
    try:
        from scenedetect import ContentDetector, detect
    except ImportError as exc:
        raise ShotDependencyError(
            "shot detection from a file needs PySceneDetect 0.7+: pip install 'illustration[shots]'"
        ) from exc
    scenes = detect(
        str(path),
        ContentDetector(threshold=content_threshold, min_scene_len=float(min_len_s)),
        start_in_scene=True,
    )
    return [TimeSpan(start=a.seconds, end=b.seconds) for a, b in scenes]


def _checked(spans: Sequence[Any]) -> list[TimeSpan]:
    """A detector's answer as :class:`TimeSpan` objects (``(start, end)`` pairs are converted), refused unless they touch."""
    out = [
        s if isinstance(s, TimeSpan) else TimeSpan(start=s[0], end=s[1]) for s in spans
    ]
    for a, b in zip(out, out[1:]):
        if abs(b.start - a.end) > 1e-6:
            raise ValueError(
                f"shots must follow each other with no gap or overlap; "
                f"[{a.start}, {a.end}] is followed by [{b.start}, {b.end}]"
            )
    return out


def detect_shots(
    source: Any,
    *,
    detector: Callable[..., Sequence[TimeSpan]] | None = None,
    **options: Any,
) -> list[TimeSpan]:
    """The shots of ``source``, as ordered spans that touch.

    ``source``: one file path (PySceneDetect) or ``(t, image)`` frames (the pure
    detector); ``options`` go to that detector (their names differ: ``threshold`` for
    frames, ``content_threshold`` for a file). ``detector=``: any callable
    ``(source, **options) -> spans`` replaces both (TransNetV2, a hosted service); its
    answer (``TimeSpan`` objects or ``(start, end)`` pairs) is checked to touch. The built-in
    routes also start at the clip's start and end at its end.
    """
    if detector is not None:
        return _checked(detector(source, **options))
    if isinstance(source, (str, os.PathLike)):
        return _checked(scenedetect_shots(source, **options))
    return _checked(frame_shots(source, **options))
